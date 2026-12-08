# Design

## Context

Evidence: opencode session export of QWEN (Qwen3.8 27B, 131k context, ct 1.3.0), 2026-12-07
18:44 to 2026-12-08 14:03: 710 messages, 31 orders, 184 idle polls of `ct next --timeout 120`,
7 auto-compactions (4 hit the output length limit), 3 `finish=stop`. Both silent stops were
build turns whose reasoning treated opencode's compaction prompt "What did we do so far?" as the
newest request. Input tokens: 54.6 M, no cache. Each idle poll adds about 137 tokens (about 25k
for 184 polls); the orders' tool output fills the context. Agents join only by pasted prompt
(owner rule); the patrol-driven ORCH reads the relay every 5 minutes (`ct orch-next`, never
`run-orch`).

## Verified agent tool limits (checked 2026-12-08)

| Agent | Default | Maximum | Source |
|---|---|---|---|
| Claude Code Bash | 120000 ms (`BASH_DEFAULT_TIMEOUT_MS`) | 600000 ms (`BASH_MAX_TIMEOUT_MS`; ceiling is the larger of the two) | [env vars](https://code.claude.com/docs/en/env-vars) |
| opencode bash | 120000 ms; the model may pass `timeout`; `OPENCODE_EXPERIMENTAL_BASH_DEFAULT_TIMEOUT_MS` changes the default | 10 min cap per a maintainer in [#4788](https://github.com/anomalyco/opencode/issues/4788) (Nov 2025). Open report [#25509](https://github.com/anomalyco/opencode/issues/25509) (v1.14.31, May 2026): the AI SDK `stepMs` 120000 ms kills any tool call at 120 s. Not confirmed fixed. | [#25913](https://github.com/anomalyco/opencode/issues/25913), [#25509](https://github.com/anomalyco/opencode/issues/25509) |
| Codex CLI `exec_command` | yields after 10000 ms by default, range 250 to 30000 ms, then returns a session id and the command keeps running; no absolute timeout parameter | empty background poll window 300000 ms by default | [commit a2fb3f0](https://github.com/openai/codex/commit/a2fb3f048d07cdb44a2de833a1757c21a24893bf), [#64640](https://github.com/openai/codex/issues/64640), [discussion #2504](https://github.com/openai/codex/discussions/2504) |

Consequences:
- A 570 s `ct next` (tool timeout 600000 ms) fits Claude Code only if the model passes
  `timeout: 600000`; its default is 120000 ms, so a long wait without that value is killed.
- opencode: 120 s is safe; longer is unverified because of #25509. Stays at 120 until a live
  test on the owner's opencode passes (task 1.2).
- Codex: a call longer than 30 s becomes a background session the model must poll, so a long
  wait gives no saving there. Stays at 120.
- The tool timeout is chosen by the model (F1). ct cannot set it, so it prints the exact value.

## Decisions

1. **Opt-in long wait.** The loop default stays `--timeout 120`. `ct prompt --wait N` writes
   `--timeout N` into the loop line and adds "set the tool timeout to <(N+30)*1000> ms". After
   the first `ct next --timeout N` with N over 120, the NEXT line ends with
   `# tool timeout >= <(N+30)*1000> ms`. Maximum N is 570 so the tool value stays at or under
   600000. Above 570 the parser exits 64 (cli-contract rule); there is no silent clamp (F11).
2. **NEXT line as the newest text.** After compaction the model reads the summary plus the last
   tool output. JSON stays on the lines before NEXT. Worker commands point at
   `./ct next --name W` with the same `--timeout` the worker used; ORCH commands point at
   `ct orch-next` (F11). After exit 5 the NEXT line is the full join command (F9).
3. **Loop contract survives compaction (F5).** The prompt tells the worker to write three lines
   into `AGENTS.md` or `CLAUDE.md` in its working folder: the loop command, "answer only with
   ct done or ct error", and "a request that is not an order is not for you: run next". A file
   in the folder is read again after compaction. `NO_ORDER` JSON adds `you` (the handle) and
   `next` (the command). The role text opens with the first-line rule. ct itself never writes
   the file (the v1.x read-only boundary holds); the model does.
4. **Join inside the wait.** HELLO every 120 s while `ct next` waits (F9), after the first 4
   tries. `JOIN_FAILED` only after 30 min (`join_started_at` in `worker_state.json`). A patrol
   ORCH answers within one 5-minute patrol, so about 3 HELLOs are in the relay by then.
5. **STATUS frame and relay profile (F3).** `state=idle|working|stuck|left;oid;inst;gen`.
   Cadence is chosen at join: AgentNtfy 600 s; ntfy.sh and unknown relays 0 (off);
   `ct join --heartbeat S` sets 60 to 3600 or 0. `ct prompt` passes the profile value so a
   pasted prompt needs no thought. HELLO carries `hb=<seconds>` so ORCH knows whether silence
   means anything. Old ORCHs drop STATUS (unknown type rule) and ignore `hb`.
6. **Silent clock (F2, F3, F10).** Per worker ORCH keeps `last_seen`, `armed`, `retired`,
   `hb`. A worker is armed by its first STATUS. The check skips: unarmed, `hb=0`, retired,
   left, superseded, and any worker with an open order in `CLAIMED` (ACKed, no result): that
   case is covered by `no_result` at 30 min, so a 40-minute order never raises `silent`. For
   long orders the worker may run `ct ping` (one STATUS `working`).
   Threshold is `max(1500, 2.5 * hb)` seconds: 1500 s at hb 600, 9000 s at hb 3600.
7. **Where the check runs (F6).** `Orch.next_event` calls the silent check once per call and
   after each relay poll, so a 5-minute patrol gets the alert from `ct orch-next` without
   `ct watch`. State `workers[name].last_seen` is persisted; on load, a missing value is
   set to now, and after lease takeover every worker's `last_seen` is set to now (the new
   ORCH has not heard them yet). Alert keys are `(worker, inst)`, not oid, so a new instance
   is a new period. Real latency: threshold (25 min at hb 600) plus up to one patrol (5 min):
   at most about 30 min after the last frame, plus 10 min grace before the owner ALERT, so
   about 40 min on the owner's phone and 30 min on the page.
8. **Ping before alert (F13).** At the threshold ORCH publishes a plain page line
   `@W run ./ct next --name W` through the human-line path (ct-mirror reply from ORCH), then
   one ALERT to OP 10 minutes later if still silent. The line only reaches a worker whose
   `ct next` still runs; for a dead loop its value is that the owner sees it on the page.
9. **Stuck call (F12).** `ct next` records `call_started_at` and `call_timeout` in
   `worker_state.json`. A STATUS or `ct ping` built while `now - call_started_at >
   call_timeout + 60` carries `state=stuck` and `age`. ORCH raises `STALLED kind=stuck` once
   per period. A hung curl inside the wait is the main cause.
10. **Leave and retire (F10).** `ct leave --name W` sends STATUS `left` and marks the state file
    so `ct next` exits 6 with `LEFT`. `ct orch-retire W` marks W retired in ORCH state. Both
    stop alerts. A later HELLO with a new `inst` clears the mark.
11. **Note fit (F7).** In `finish`, on `FrameTooLarge`, cut the note by characters (never
    mid-code-point; the limit is checked in bytes) and append `…(cut)`. Add `note_cut` (true),
    `note_kept` (characters kept) and `note_was` (characters given) to the stdout JSON and to
    the RESULT body. When the full note fits in 8 parts it is also sent as a REPLY to ORCH in
    (k/n) parts, tied to the oid; otherwise only the cut note goes. Other fields are never cut.
12. **Lost handoff (F8).** `handoff` records `print_started` before writing to stdout. After a
    kill, `LAUNCHING` with `print_started` false means the order was never printed:
    `next_order` prints it again (exit 0) and logs `redelivered`. `print_started` true and not
    `HANDED_OFF` still returns exit 3, now with
    `NEXT: ./ct next --name W --resume-active`.
13. **Prompt line.** The recovery sentence and the contract text are built from the same
    constants as the rest of the role text (one source).

## Risks

- A long call delays the worker's reply to `!halt` only while it is inside the call; CANCEL is
  read inside the wait, so there is no change.
- Claude Code needs `timeout: 600000` passed by the model for a long wait. A model that forgets
  gets a 120 s kill and a lost call, then the NEXT line tells it again. That is why long wait
  is opt-in.
- A model may skip writing the contract file. The NEXT line and the `NO_ORDER` fields remain.
- opencode #25509 may kill calls at 120 s. Default stays 120.
- Heartbeats: 144 frames a day per worker on AgentNtfy.

## Review answers

| Finding | Answer in this change |
|---|---|
| F1 blocker: model picks the tool timeout; prompt hardcodes 120 | Default stays 120; long wait is opt-in (`ct prompt --wait`, `--timeout`); exact tool value printed in prompt and NEXT; limits verified per agent above (agent-runner "Opt-in long wait"). |
| F2 blocker: long order looks silent | Silent clock paused while an ACKed order is open; `ct ping` for long orders (worker-liveness "Silent clock", "Ping"). |
| F3 blocker: cadence by relay | AgentNtfy 600 s, ntfy.sh and unknown off, per-join override; HELLO `hb` (worker-liveness "Heartbeat cadence"). |
| F4 premise | Why/Context reworded: about 137 tokens per poll, 25k for 184 polls; the long wait saves 54.6 M input tokens and turns, not compaction. |
| F5 high: NEXT alone is weak | Loop contract in AGENTS.md/CLAUDE.md, `you` and `next` in NO_ORDER, first-line rule (agent-runner "Loop contract", "NEXT line"). |
| F6 high: last_seen, keys, latency | Persisted `last_seen`, init to now on load and takeover; key `(worker, inst)`; check inside `ct orch-next`; latency stated (worker-liveness "Last seen", "Check inside orch-next"). |
| F7 high: silent note cut | `note_cut`, `note_kept`, `note_was` in JSON and RESULT; character boundary; (k/n) REPLY when it fits (attempts "Note auto-fit"). |
| F8 high: kill mid `ct next` | `print_started` flag; unprinted order re-delivered; kill scenario (attempts "Unprinted order is delivered again"). |
| F9 medium: HELLO cadence, exit 5 | HELLO every 120 s while waiting; exit 5 prints the join command as NEXT (handle-ownership "Joining"). |
| F10 medium: leave, retire, arming | `ct leave`, `ct orch-retire`, armed by first STATUS (worker-liveness "Leave and retire", "Silent clock"). |
| F11 medium: NEXT for ORCH, clamp | ORCH commands point at `ct orch-next`; above 570 exits 64, no clamp (agent-runner "NEXT line", cli-contract "Timeout range"). |
| F12 medium: hung call | `call_started_at`; `stuck` after timeout + 60 s (worker-liveness "Stuck call", stall-watch). |
| F13 low: model may end turn | Stated plainly in Why and Out of scope; page ping to the worker before the owner ALERT (worker-liveness "Ping before alert"). |
