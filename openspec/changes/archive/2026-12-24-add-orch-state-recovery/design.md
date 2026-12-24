# Design

## Context: what happens today (measured on bin/ct 1.6.0 at 05621d9)

Method: `tests/mock_relay.py`, one ORCH, worker W1 joined (inst, gen 1), one order sent, test clock
advanced 300 s (so old HELLOs are past the 120 s `HELLO_SKEW`), then the ORCH state changed.

**(a) `fleet.json` deleted.** `Store.read` returns `default_state()` (cursor None, no workers). The
poll replays the whole relay (`since=all`), but every worker frame is dropped: `on_hello` rejects
the stale HELLO, and `touch`, `on_status`, `on_ack` and `on_terminal` need an entry in
`st["workers"]`. Result: `workers={}`, `attempts=0`, `orch-order` fails with `UNKNOWN_WORKER`,
and W1's STATUS changes nothing. The open order is gone from ORCH's view (W1 may still run it and
its RESULT is dropped). W1 stays ACTIVE with `rehello_at=None`: a worker re-sends HELLO only when
it sees a higher lease (`handle`, the `raised` branch), and an interactive ORCH (`orch-next`, no
lease role) sends none.

**(b) `fleet.json` corrupt.** `Store.read` catches only `FileNotFoundError`; `json.loads` raises
`JSONDecodeError`. Every ORCH command ends `CRASH: JSONDecodeError ...`, exit 70 (checked with
`ct orch-status`). `atomic_write` makes a half-written file unlikely, but a full disk, a manual
edit or a restored backup can still cause it. ORCH is down until a person deletes the file, which
is case (a).

**(c) Second ORCH chat on a new host, token only.** `ct join --name ORCH --token T` writes
`config.json` and an empty `fleet.json`. That is case (a) with `cursor=None`. The relay keeps the
frames (3 h on AgentNtfy), but nothing reads them into a roster. Workers do not notice a new ORCH
unless it runs `run-orch` and its lease epoch is higher.

**Workers.** `maybe_hello` re-sends HELLO only while `rehello_at` is set; `HELLO_BACKOFF = (15, 30,
60, 60, 60)` allows 5 tries (about 4 minutes), then sets `rehello_at=None` and the worker stays
silent for good. So an ORCH that is down for more than 4 minutes after a lease change is never
joined again by that worker without a manual `ct join`. `runtime_base()` is `XDG_RUNTIME_DIR`
(`/run/user/<uid>`, tmpfs), so a reboot and a host change both lose the state.

## Decisions

1. **Rebuild reads, it does not move the cursor.** `rebuild()` streams `since=all`, builds the
   roster and open attempts, and leaves `cursor=None`. The normal `poll` then replays the same
   frames through the existing handlers (`on_ack`, `on_terminal`, `on_status`), so all state
   transitions stay in one place. `seen_ids` dedups. Cost: the relay is read twice, once.
2. **Roster comes from the newest inst, gen from the highest evidence.** ORCH's own JOIN_ACK is the
   best source (it was ORCH's number). STATUS/ACK/RESULT/ERROR carry `gen` too. If only HELLO
   exists, the gen is the highest older gen plus 1 (what `on_hello` would give).
3. **Worker gen wins over ORCH gen.** `touch` raises a worker's gen when its frame carries a higher
   one for the same inst. Without this an order with a stale `target_gen` is dropped by the worker
   (`accept_order`). This also repairs a rebuild that had no JOIN_ACK.
4. **`needs_rebuild` flag, rebuild only from the CLI.** `default_state()` sets it; the CLI paths
   `orch-next`, `orch-order`, `orch-status`, `watch` and `run-orch` call `ensure_state()`, which runs
   `rebuild()` once. Unit tests that build an `Orch` by hand do not trigger it. Old `fleet.json`
   files lack the key and are not rebuilt.
5. **Backup is a copy of the previous good file, at most once a minute.** `txn` writes on every
   frame (cursor), so a backup per write would double the fsyncs. A backup up to 60 s old is fine:
   its cursor is older, the relay replay covers the gap, and a rebuild with merge semantics fills
   workers that joined in that minute. A broken main file is renamed, never deleted.
6. **Merge, never replace.** Rebuild adds workers and attempts that are unknown; a known worker is
   only changed by the `touch`/gen rules. So running it after a backup restore is safe.
7. **A new ORCH-instance key instead of a new frame type.** CT1 1.x allows new body keys, but a new
   `type` is rejected by 1.5/1.6 parsers (`bad_type`). `orch=<inst>` on ORCH frames (via
   `lease_body`) and `rehello=1` on `JOIN_ACK` let 1.7 workers re-join; older workers ignore both
   (`on_join_ack` needs `gen`, and a JOIN_ACK in ACTIVE state without `rehello_at` returns early).
   They need no re-join anyway, because the rebuild keeps their inst and gen.
8. **Slow steady HELLO.** After the 5 backoff steps the worker keeps `rehello_at` and retries every
   300 s (`REHELLO_SLOW`). Cost: one small frame per 5 min per worker while no ORCH answers; the
   outbox keeps only the newest HELLO.
9. **ORCH asks unknown workers to re-join.** On a STATUS, ACK, RESULT or ERROR from an unknown
   (name, inst), ORCH queues one `JOIN_ACK rehello=1` per 10 minutes. This covers a worker whose
   frames fell out of the relay window before the rebuild. It adds frames only for strangers.
10. **Durable dir for ORCH only.** `${XDG_STATE_HOME:-~/.local/state}/ct-<uid>/<fleet>/ORCH`.
    Workers keep the old place: their re-join and the rebuild already cover a lost worker state
    with one pasted prompt, and moving them risks the one-name guard. Migration copies
    `config.json` and `fleet.json`, never moves; the old directory stays. `ensure_home` creates
    every missing parent 0700.
11. **Pause is recovered conservatively.** `paused` is true when the newest `CANCEL scope=ALL` is
    newer than the newest signed `REPLY` "resumed ..." or ORCH mirror line "Resumed.". A wrongly
    paused fleet needs one `!resume`; a wrongly running one would dispatch against a halt.
12. **Limits (comments in code):** `--after` held orders, `retired` marks, `events` and `notes`
    live only in `fleet.json` and its backup. Orders older than the relay window with no worker
    report are unknown. Rebuild trusts any frame signed with the fleet key (same trust as today).

## Risks

- `orch` in every ORCH frame adds about 20 bytes; the 1500-byte `WORK_MAX` leaves room (a test
  checks a max-size focus still fits).
- A ntfy.sh (streaming) relay holds `since=all` open: rebuild limits the read to 5 s.
- Rebuilt RESULT events may repeat results the old ORCH already told the owner. They carry
  `redelivered=true`.
