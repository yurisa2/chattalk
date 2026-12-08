# Proposal

## Why

A live opencode worker (QWEN, Qwen3.8 27B, 131k context, prompt-only, ct 1.3.0) ran 710
messages over 19 hours: 31 orders done, 184 idle `ct next` polls, 7 automatic compactions and
3 silent stops. Two stops were the model reading opencode's leftover compaction prompt ("What did
we do so far?") as a new request, writing a summary and ending its turn; it was then dead for
4 h 53 min and 33 min until the owner re-pasted the prompt. The 184 idle polls cost 54.6 M input
tokens in total (no prompt cache) and as many model turns. Each idle poll adds only about 137
tokens of context (about 25k for 184 polls); the orders' tool output is what fills the context.
So a longer wait saves input tokens and turns. It does not stop compaction. The worker also hit
`JOIN_FAILED` three times because a patrol-driven ORCH answers HELLO only every 5 minutes.
Agents join by pasted prompt only (no daemon, tmux or run-worker), so `ct` itself must make the
loop hard to drop and easy to notice when dropped.

This change does not stop a model from ending its turn. Nothing in `ct` can. It makes a stop
rarer (the loop contract survives compaction), cheaper to notice (silent-worker alert) and
cheaper to repair (the exact join and loop commands are printed).

## What Changes

- **Long wait, opt-in:** the loop default stays `--timeout 120`. `ct prompt --wait N` and
  `ct next --timeout N` (1 to 570; above 570 exits 64) opt in to a longer wait, and the NEXT
  line and prompt then print the tool timeout the agent must set (`(N+30)*1000` ms). The
  limits per agent were checked (see design.md); only Claude Code is verified for long waits.
- **NEXT line:** every `ct next`, `ct done`, `ct error`, `ct flush`, `ct reply`, `ct ping` and
  `ct leave` output ends with one line `NEXT: <exact command>`; ORCH-side commands point at
  `ct orch-next`.
- **Loop contract:** the prompt tells the worker to write a 3-line loop contract into the
  working folder's `AGENTS.md` or `CLAUDE.md`; the `NO_ORDER` JSON carries `you` and `next`; the
  first line of the role says requests that are not orders are not for the worker.
- **Join never gives up while waiting:** HELLO every 120 s while `ct next` waits;
  `JOIN_FAILED` (exit 5) only after 30 minutes without JOIN_ACK, and its output prints the exact
  join command as NEXT.
- **Heartbeat by relay profile:** a waiting worker sends `STATUS` (`idle|working|stuck|left`).
  Cadence: AgentNtfy 600 s, ntfy.sh and unknown relays off, `ct join --heartbeat S` overrides
  (60 to 3600, 0 = off). New frame type, dropped by 1.3 peers. HELLO carries `hb`.
- **`ct ping --name W`:** sends one STATUS now; for long orders.
- **Silent-worker alert:** ORCH persists `last_seen` per (worker, inst). `ct orch-next` and
  `ct watch` raise `STALLED kind=silent`: first a plain page line to the worker, then after 10
  more minutes one ALERT to OP. The clock is paused while the worker has an ACKed open order.
  A worker is armed only after its first STATUS; workers with `hb=0`, retired or left workers
  never alert. A call running past its timeout + 60 s reports `stuck`.
- **`ct leave --name W`** and **`ct orch-retire W`:** stop alerts for a worker stopped on purpose.
- **Note auto-fit:** `ct done --note` over the frame limit is cut on a character boundary; the
  stdout JSON and the RESULT body carry `note_cut`, `note_kept`, `note_was`; the full note also
  goes as a (k/n) REPLY when it fits in 8 parts.
- **Lost handoff:** an order claimed but never printed (tool killed mid `ct next`) is delivered
  again by the next `ct next`, not exit 3.
- **Prompt recovery line:** "If you ever wrote a summary, answered a question, or stopped, run
  `./ct next --name <NAME>` again at once."

## Out of scope

- Restarting a stopped agent from outside (needs a daemon or the agent's own API).
- Changing opencode's compaction settings, or stopping a model from ending its turn.
- Long-wait defaults for opencode and Codex (not verified; see design.md).

## Cost

AgentNtfy: one heartbeat per worker per 10 minutes, about 144 frames a day each. ntfy.sh: off
by default; at 60 minutes it is 24 frames a day per worker against the 250 a day limit.

## Capabilities

### New Capabilities
- `worker-liveness`: heartbeats, `ct ping`, `ct leave`, `ct orch-retire`, last-seen tracking
  and the silent-worker alert.

### Modified Capabilities
- `wire-format`: adds the `STATUS` frame type and the `hb` key in HELLO.
- `handle-ownership`: join retries while `ct next` waits; later `JOIN_FAILED`.
- `agent-runner`: opt-in long wait, NEXT line, loop contract, recovery line.
- `attempts`: note auto-fit on `ct done`; re-delivery of an unprinted order.
- `stall-watch`: new `silent` and `stuck` stall kinds, checked inside `ct orch-next`.
- `cli-contract`: timeout above 570 exits 64; new commands.
