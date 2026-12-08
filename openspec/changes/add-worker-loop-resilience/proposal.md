# Proposal

## Why

A live opencode worker (QWEN, Qwen3.8 27B, 131k context, prompt-only, ct 1.3.0) ran 710
messages over 19 hours: 31 orders done, 184 idle `ct next` polls, 7 automatic compactions and
3 silent stops. Two stops were the model reading opencode's leftover compaction prompt ("What did
we do so far?") as a new request, writing a summary and ending its turn; it was then dead for
4 h 53 min and 33 min until the owner re-pasted the prompt. Each idle poll was a full model turn
(54.6 M input tokens in total), and that idle polling is what filled the context. It also hit
`JOIN_FAILED` three times because a patrol-driven ORCH answers HELLO only every 5 minutes.
Agents join by pasted prompt only (no daemon, tmux or run-worker), so `ct` itself must make the
loop hard to drop and easy to notice when dropped.

## What Changes

- **Long wait:** `ct next` default `--timeout` becomes 540 s (under common agent tool limits of
  600 s), so an idle worker spends about 4.5 times fewer model turns.
- **NEXT line:** every `ct next`, `ct done`, `ct error`, `ct flush` and `ct reply` output ends with
  one line `NEXT: ./ct next --name <NAME>` (or the exact recovery command), so after a compaction
  the newest text the model sees is the loop instruction.
- **Join never gives up while waiting:** while `ct next` waits, it keeps resending HELLO every
  60 s after the first backoff; `JOIN_FAILED` (exit 5) is only returned after 30 minutes without
  JOIN_ACK.
- **Heartbeat:** a worker waiting in `ct next` publishes one `STATUS` frame
  (`state=idle|working;oid=..;inst;gen`) at most every 10 minutes. New frame type, dropped by 1.3
  peers.
- **Silent-worker alert:** ORCH records each worker's last frame time. `ct watch` and `run-orch`
  raise one `STALLED kind=silent` (ALERT to OP and a plain line on the page) when a joined worker
  sends nothing for 25 minutes; `ct orch-status` shows `last_seen` per worker.
- **Note auto-fit:** `ct done --note` that would exceed the frame limit is cut to fit and ends
  with `…(cut)`, instead of failing with `FRAME_TOO_LARGE`.
- **Prompt recovery line:** `ct prompt` and `ct role worker` add "If you ever wrote a summary,
  answered a question, or stopped, run `./ct next --name <NAME>` again at once."

## Out of scope

- Restarting a stopped agent from outside (needs a daemon or the agent's own API).
- Changing opencode's compaction settings.

## Cost

One heartbeat per worker per 10 minutes, about 144 frames a day each. Fine on AgentNtfy; docs
note it for ntfy.sh.

## Capabilities

### New Capabilities
- `worker-liveness`: heartbeats, last-seen tracking and the silent-worker alert.

### Modified Capabilities
- `wire-format`: adds the `STATUS` frame type.
- `handle-ownership`: join retries while `ct next` waits; later `JOIN_FAILED`.
- `agent-runner`: NEXT line, longer default wait, recovery line in prompts.
- `attempts`: note auto-fit on `ct done`.
- `stall-watch`: new `silent` stall kind.
