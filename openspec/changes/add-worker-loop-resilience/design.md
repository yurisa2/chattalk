# Design

## Context

Evidence: opencode session export of QWEN (Qwen3.8 27B, 131k context, ct 1.3.0), 2026-12-07
18:44 to 2026-12-08 14:03: 710 messages, 31 orders, 184 idle polls of `ct next --timeout 120`,
7 auto-compactions (4 hit the output length limit), 3 `finish=stop`. Both silent stops were
build turns whose reasoning treated opencode's compaction prompt "What did we do so far?" as the
newest request. Input tokens: 54.6 M. Agents join only by pasted prompt (owner rule), and the
patrol-driven ORCH reads the relay every 5 minutes.

## Decisions

1. **Fewer turns, not a daemon.** Context grows per tool call, so the cheapest fix is fewer idle
   calls. 540 s keeps one call under the common 600 s tool cap (Claude Code, opencode bash).
   `ct next` already blocks in-process and polls the relay inside the wait.
2. **NEXT line as the newest text.** After compaction the model reads the summary plus the last
   tool output. Ending every output with the exact next command gives the model the loop again
   without depending on the summary. JSON stays first, so existing parsers keep working.
3. **Join inside the wait.** `maybe_hello` keeps a 60 s cadence after the first 4 tries while
   `ct next` is waiting; `JOIN_FAILED` only after 30 min (`join_started_at` in
   `worker_state.json`).
4. **STATUS frame.** New type to ORCH: `state=idle|working;oid=..;inst;gen;lease`. Sent from
   `ct next` when `now - last_status_at >= 600`. Old ORCHs drop it (unknown type rule).
5. **Last seen and silent alert.** ORCH updates `workers[name].last_seen` on any valid frame from
   the current instance (HELLO, ACK, RESULT, ERROR, STATUS, REPLY). The existing stall check gets
   `kind=silent` at 25 min (more than two missed heartbeats), report-once per silent period, and
   posts a plain `ct-mirror` line so the owner sees it on the page.
6. **Note fit.** In `finish`, build the frame, and on `FrameTooLarge` shrink the note by bytes
   and append `…(cut)` until it fits; other fields are never cut.
7. **Prompt line.** One sentence added to `ROLE_WORKER` and to the `ct prompt` template, built
   from the same constants as the rest of the role text.

## Risks

- A 540 s call delays the reply to `!halt` by the worker only if the worker is mid-call; CANCEL
  is still read inside the wait, so no change there.
- Agents with a shorter tool timeout must pass `--timeout`; the role text says so.
- Heartbeats add about 144 frames per worker per day.
