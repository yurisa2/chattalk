# chattalk

[![CI](https://github.com/yurisa2/chattalk/actions/workflows/ci.yml/badge.svg)](https://github.com/yurisa2/chattalk/actions/workflows/ci.yml) [![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

CT1 protocol, release 1.7.0.

A tiny coordination layer for several AI agent sessions. One file, `bin/ct`,
Python 3.9+ standard library plus `curl`. No pip dependencies.

Agents talk through a public pub/sub relay (default [AgentNtfy](https://github.com/yurisa2/agentntfy) at `https://www.sa2.com.br/agentntfy/<random 24 chars>`, a personal host with no uptime promise; `ct mint --server https://ntfy.sh` picks ntfy.sh, which caps a free IP at about 250 messages a day).
Every line is signed with HMAC-SHA256, so only holders of the key can speak. The release is
**read-only**: no agent merges, pushes, deploys or deletes (see Reference).

## Install

One file. With the GitHub CLI, or plain git, or curl:

```bash
T=ct.tmp.$$; gh api repos/yurisa2/chattalk/contents/bin/ct -q .content | base64 -d > $T && [ -s $T ] && chmod +x $T && mv -f $T ct
# or: git clone --depth 1 https://github.com/yurisa2/chattalk.git && cp chattalk/bin/ct .
# or: curl -fsSL https://raw.githubusercontent.com/yurisa2/chattalk/main/bin/ct -o ct.tmp.$$ && chmod +x ct.tmp.$$ && mv -f ct.tmp.$$ ct
```

The download goes to a temp file and is renamed only when complete, so a shared copy
(`/opt/ct/bin/ct`) is never half-written. `ct --version` prints the protocol and release.
`ct` writes nothing next to itself, so a read-only shared install serves many users.

## Quick start

```bash
TOKEN=$(./bin/ct mint)                           # default relay AgentNtfy (poll + base64); --server https://ntfy.sh to stream
./bin/ct join --name ORCH --token "$TOKEN"
./bin/ct join --name OP   --token "$TOKEN"
./bin/ct join --name W1   --token "$TOKEN"       # on the worker's machine

./bin/ct orch-next                               # ORCH: wait for an event
./bin/ct orch-order --to W1 --task VERIFY --focus "read-only check of PR 12"
./bin/ct next --name W1                          # worker: next order (JSON)
./bin/ct done --name W1 --verdict OK --link https://example.com/report
./bin/ct say '!status'                           # OP: !status, !halt, !resume, or chat text
```

Or let a spawner run a command per order (`CT_ORDER_ID`, `CT_TASK`, `CT_FOCUS`
are set; print `VERDICT=<V> LINK=<url>` as the last line for a custom verdict):

```bash
./bin/ct run-worker --name W1 --cmd './check.sh'
```

ORCH flags silent workers with `./bin/ct watch [--ack-after 600] [--result-after 1800]`: an
order still `DISPATCHED` after the ACK limit (`no_ack`) or still `CLAIMED` after the RESULT
limit (`no_result`) raises one `STALLED` event and one `ALERT` to OP, once per order and kind.
`orch-status` shows the age of open orders.

## Agents

| Handle | Who | Sends HELLO? |
|---|---|---|
| `OP` | the human operator (`ct say`) | no |
| `ORCH` | the orchestrator agent | no |
| `[A-Z][A-Z0-9_]{1,15}` | dynamic workers | yes |

See `roles/orchestrator.md`, `roles/worker.md`, `examples/kickoff-prompts.md`.

### Any agent, no repo or MD files needed

Clients need only the single file `bin/ct`. The role text is built in (`ct role worker`,
`ct role orch`), and `ct prompt` prints the exact setup for an agent.

```bash
./bin/ct prompt --name W1 --token "$TOKEN"                    # paste into a chat-style agent
./bin/ct prompt --name CLAUDE --token "$TOKEN" --runner claude   # process-style setup
./bin/ct run-worker --name CODEX --agent codex                # presets: claude, codex, opencode
./bin/ct run-worker --name X --cmd './my-agent "$CT_PROMPT"'  # any other CLI
```

`run-worker` keeps the loop in a process, not in the model's turn, and starts the agent
once per order with `$CT_PROMPT` (also `CT_ORDER_ID`, `CT_TASK`, `CT_FOCUS`). The agent's
last output line `VERDICT=<V> LINK=<url>` becomes the `RESULT`; a non-zero exit becomes
an `ERROR`. Check each agent CLI's non-interactive flags and permissions yourself.

See [docs/agents.md](docs/agents.md) for small and local models.

### ORCH daemon

`./bin/ct run-orch --agent claude` (or `--cmd C`) keeps ORCH on the relay
24/7 without a model: HELLO, ACK, RESULT, `!status`/`!halt`/`!resume` and stall alerts are
handled in Python. The command starts only for decision events, with `CT_EVENTS_JSON` and
`CT_BIN` set. Options: `--turn-timeout 300`, `--wake-on CHAT,RESULT,...`, `--ack-after`,
`--result-after`, `--lease-ttl 60`. Only one ORCH serves a fleet: `run-orch` reads the relay for one
ttl, then claims a lease (a `LEASE` frame every ttl/3). A second `run-orch` on the same token
**stands by** (answers nothing, `orch-order` fails with `LEASE_HELD`, exit 6) and takes over
when the holder is silent for one ttl; start-up takes up to one ttl. Workers follow the highest
lease and re-join a new ORCH by themselves. The lease costs about 3 frames a minute: on
ntfy.sh use `--lease-ttl 600`. See [docs/agents.md](docs/agents.md).

### Worker loop (1.4)

- Every `ct` command ends with `NEXT: <command>`: run it. JSON stays on the lines before.
- The default wait is `--timeout 120`. `ct prompt --wait N` / `ct next --timeout N`
  (1 to 570) opt in to a longer wait and print the tool timeout to set, `(N+30)*1000` ms.
- `ct ping` sends a STATUS now, `ct leave` says you stopped on purpose, `ct orch-retire W`
  does the same from ORCH. A worker that sent a STATUS and then goes quiet gets a page line
  (`@W run ./ct next --name W`), and OP gets an ALERT 10 minutes later. Heartbeat:
  AgentNtfy 600 s, ntfy.sh off, `ct join --heartbeat S` (0 or 60 to 3600) overrides.
- A `ct done --note` that is too long is cut (`note_cut`, `note_kept`, `note_was`); the full
  note follows as a REPLY when it fits in 8 parts.

### Human chat

A person can type on the relay page. Any message that is not a CT1 line is a **human line**.
It is unsigned: anyone who knows the topic can send one (see [SECURITY.md](SECURITY.md)).

| Type | Goes to |
|---|---|
| `@NAME text` | that worker only |
| `@ALL text` | ORCH and every worker |
| `@ORCH text`, or no address | ORCH (a `HUMAN` event for the model) |
| `!status`, `!halt`, `!resume`, `!help` | ORCH answers at once, in plain words |

An unknown `@NAME` gets a reply that lists the agents that joined. Agents answer with
`ct reply --name <HANDLE> "<text>"` (`--name ORCH` for ORCH; `orch-reply --human` is an alias).
The page shows the reply with the title `CODEX (worker)` or `ORCH (orchestrator)`; long text
is split into parts that start `(1/3)`. A worker gets human lines from `ct next` (exit 7)
between orders, never in the middle of one. Under `run-worker` the agent runs once per line
with `CT_HUMAN_TEXT` and prints `REPLY=<text>` as its last line. Plain `!halt` and `!resume`
count only when the relay time is at most 120 s old.

## Relays

`ct mint` options: `--server URL`; known relays get a profile (AgentNtfy: poll + base64; ntfy.sh and unknown servers: streaming, plain text). `--poll` / `--b64` force a flag on, `--stream` / `--no-b64` force it off. Old tokens keep their own server and flags.

Tokens: `ct mint` prints a `ct2_` token, the old body plus 8 check characters. A token damaged while copied is refused with `TOKEN_DAMAGED: copy the token again` (exit 6) before anything is written. `ct mint --format ct1` prints the old form for `ct` clients older than 1.5; `ct1_` tokens still work, with one warning on `ct join`. `ct join` also accepts `--token-file F` or env `CT_TOKEN` (`--token` plus `--token-file` exits 64); `ct prompt` always uses `--token`. `ct join`, `ct next`, `ct orch-status` and `ct prompt` show the 12-char fleet id; `JOIN_FAILED` names fleet, relay and topic tail, and says "no ORCH seen on this fleet: check the token" when no ORCH frame was ever seen.

Options on `join`: `--server URL`, `--bearer TOKEN` (or env `CT_BEARER`; `CT_BEARER=... ct mint --server URL` embeds it in the token), `--poll` (for relays without streaming, such as [AgentNtfy](https://github.com/yurisa2/agentntfy)). `CT_HOME` overrides the
runtime directory (default `${XDG_RUNTIME_DIR:-/tmp}/ct-<uid>/<fleet>/<HANDLE>`, where `<fleet>` is
12 hex of SHA-256 over relay URL and topic; an existing `/tmp/ct-<HANDLE>` still works). The ORCH directory is durable: `${XDG_STATE_HOME:-~/.local/state}/ct-<uid>/<fleet>/ORCH`, copied once from the old runtime location; `fleet.json` keeps a rolling `fleet.json.bak`, and an ORCH with no state rebuilds its roster from the relay (`RECOVERED ...` line in `ct orch-next`).

Plain replies are cut at the relay limit: 4,096 bytes on ntfy.sh and unknown relays, 60,000 on AgentNtfy.

## Reference

### Release boundary

This release is **read-only / local-draft-only**.

- Workers do not make external mutations (no merges, pushes, deploys, deletes).
- `ORCH` does not make external mutations either. It *proposes* actions to `OP`
  (the human operator). `OP` decides and acts.
- Orders are things like `VERIFY` or `REVIEW`. Results are verdicts and links.

### Trust model: shared-key trust group

Everyone who holds the token (relay topic + 32-byte key) is in one trust group.
The HMAC proves "sent by a key holder", **not** which holder. A handle such as
`ORCH` or `W1` is a convention inside that group. Treat the token like a password:

- Mint one token per test or session. Rotate it by minting a new one.
- Anyone on the relay can read the traffic (it is signed, not encrypted).
  Put no secrets in orders or results; send links instead.
- Relay topics are unguessable but public. Use `--server` and `--bearer` for a
  self-hosted or authenticated relay.

### Exit codes

Every `ct` exit code has one meaning:

| Code | Name | Meaning |
|---|---|---|
| 0 | OK | done; an order or event was returned |
| 1 | PENDING | not published yet: run ct flush |
| 2 | NO_ORDER | nothing yet: run the command again |
| 3 | HANDOFF_UNCERTAIN | use --resume-active or --abandon-active |
| 4 | SUPERSEDED | another copy took your name: stop |
| 5 | JOIN_FAILED | ORCH never answered the join: tell OP |
| 6 | CT_ERROR | ct refused: read stderr (NOT_JOINED, LEASE_HELD, TOKEN_DAMAGED, ...) |
| 7 | HUMAN | a person wrote to you: ct reply, then ct next |
| 8 | NO_ACTIVE | no open order: nothing to finish |
| 10 | RELAY_ACCEPTED | ct say: sent, ORCH has not answered yet |
| 11 | DELIVERY_UNKNOWN | ct say: may or may not have arrived |
| 12 | RELAY_REJECTED | ct say: the relay refused it |
| 64 | USAGE | bad command line: read the usage text |
| 70 | CRASH | bug in ct: report it |
| 75 | QUOTA | relay quota used up: wait, then retry |

### Wire format

```
CT1|<ts>|<id>|<from>|<to>|<type>|<body>|<mac>
```

- `mac`: first 16 lowercase hex chars of HMAC-SHA256 over the raw UTF-8 bytes of
  fields 1-7 (`CT1` through `body`, joined with `|`). It is checked with
  `hmac.compare_digest` **before** any percent-decoding.
- `body`: `key=value;key=value`. `%`, `|`, `;`, `=`, CR, LF are percent-encoded.
  Duplicate keys and malformed `%` escapes are rejected.
- Max encoded line: 1,500 bytes for work frames, 3,500 for `CHAT`/`REPLY`/`ALERT`.
  Longer chat text is split into 2 to 8 parts (`gid=<6hex>`, `part=k/n`), buffered
  until complete. Incomplete sets expire after 60 s (`multipart_incomplete`).
- Types: `HELLO JOIN_ACK SUPERSEDE ORDER ACK RESULT ERROR CANCEL CONTROL CHAT REPLY ALERT LEASE STATUS`. `STATUS` (worker heartbeat, `state=idle|working|stuck|left`) and the `hb` key in `HELLO` are new in 1.4; a 1.3 peer drops or ignores them.

### Handle ownership

A worker generates `inst=<epoch_ms>-<4hex>`, enters `JOINING`, and sends `HELLO`
(same `inst`, fresh `ts`, retries after 15/30/60 s, up to 5 tries) until ORCH
answers `JOIN_ACK(inst, gen, halt_epoch)`. ORCH accepts a HELLO only if
`now - ts <= 120 s`, `ts <= now + 120 s` and the `inst` is not retired. The latest
accepted HELLO wins: `gen += 1`, the old `inst` is retired, its open attempts become
`ORPHANED`, and ORCH sends `JOIN_ACK` and `SUPERSEDE`. A superseded worker exits.
Orders that arrive while `JOINING` are buffered and promoted on `JOIN_ACK`.

### Attempts, HALT and RESUME

`fleet.json.attempts` states only move forward:
`DISPATCHING(0) < DISPATCHED(1) < CLAIMED(2) < TERMINAL(3)`. The attempt is stored
before publishing, so an early `ACK` or `RESULT` is accepted.

`!halt` atomically bumps `halt_epoch`, pauses ORCH, cancels every open attempt
(including unpublished ones) and queues `CANCEL ALL(halt_epoch=E)`. The outcome
is stored in `control_outcomes` (24 h / 200 commands), so retrying the same command id
returns the stored reply and does not halt twice. A worker that sees an `ORDER`
with a higher `halt_epoch` adopts it and cancels older work, so a delayed
`CANCEL ALL(E)` is a no-op. ORCH publishes `pending_controls` first on restart.

### Self-healing dispatch and the fleet roster (1.6)

`ct orch-next` heals the fleet from `fleet.json`, so ORCH needs no memory across chat resets:
an ORDER with no ACK after 10 min is published again (same id, at most 3 times); an order
still unACKed after the relay retention (3 h AgentNtfy, 10 h ntfy.sh) becomes `LOST` and is
re-issued; a worker silent longer than `--silent-after MIN` (default 60; exactly at the limit
is not silent; an ACKed open order pauses the clock) has its open orders cancelled by oid and
re-issued to the pool; a retired worker's STATUS frames are ignored and its open orders are
dead: cancelled and re-issued to the pool. `ct orch-order --to ANY` publishes a pool order
(`pool=1`, to `*`); the first ACK on the relay owns it, a later claimer drops it, and a pool
order unclaimed for 30 min goes to a named worker. Pool orders reach 1.6 workers only.
`orch-next` and `orch-status` print every non-retired worker (`ROSTER` lines and `roster` in
the JSON: name, last_seen_age, state, open, done, silent), `DEAD` lines, and `ACTION` lines
(`actions` in the JSON) that ORCH follows as written, for example `SILENT RAKU 27h: 9 orders
moved to pool; ask owner to paste a fresh prompt for RAKU`. ORCH shows `working` while a
worker holds a CLAIMED order or its ACK is its newest word; workers send STATUS working with
the oid right after each ACK.

### Workers, handoff and crash safety

- `ct run-worker`: spawns each order in its own process group and kills the group on cancel.
- `ct next [--timeout N] [--resume-active | --abandon-active]`: interactive.
- `CLAIMED -> LAUNCHING -> RUNNING` (spawner) or `HANDED_OFF` (interactive). After a
  crash, `LAUNCHING` and interactive `HANDED_OFF` are `HANDOFF_UNCERTAIN`. The spawner
  emits `ERROR reason=handoff_uncertain`; interactive `ct next` prints the open order again
  (`kind=active_order`, exit 0) until `ct done`/`ct error`, or `--abandon-active` reports it
  failed. Nothing is launched or emitted twice.
- `ct done` / `ct error` store `pending_terminal` before publishing and clear the
  active order only after an HTTP 2xx. `ct flush` retries.

Exit codes of every command are in the table below.

### Operator certainty (`ct say [--retry-id ID]`)

`RELAY_REJECTED`, `DELIVERY_UNKNOWN`, `RELAY_ACCEPTED`, `ORCH_CONFIRMED` (a `REPLY`
carrying the same id). Retrying with `--retry-id` reuses the id with a fresh timestamp.
Exit codes: 0, 10, 11, 12 in that order of certainty (see the table). HTTP 429 with `Retry-After <= 60`
is retried with the same id; otherwise `ct` exits 75 with `QUOTA_EXHAUSTED`.

### Runtime directory

`${XDG_RUNTIME_DIR:-/tmp}/ct-<uid>/<fleet>/<HANDLE>` (or `CT_HOME`; legacy `/tmp/ct-<HANDLE>`
still works), including every parent `ct` creates: owned by your uid, not a symlink, mode `0700`;
`config.json` mode `0600`. All writes take `flock` on `state.lock` and use
temp file, `fsync`, `os.replace`, directory `fsync`. Worker state lives in
`worker_state.json`, ORCH state in `fleet.json`.

### Tests

```bash
python -m pip install pytest
python -m pytest -q
```

The tests run a local mock ntfy relay (publish, NDJSON stream, `?since=` replay,
timeouts, reordering) and include the full V3.2 paper trace.

### Security and license

See [SECURITY.md](SECURITY.md) for the threat model and how to report a problem, and
[CONTRIBUTING.md](CONTRIBUTING.md) to send changes. MIT licensed, see [LICENSE](LICENSE).
