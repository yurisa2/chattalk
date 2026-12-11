# Design

## Context

Live fleet 6fcdc80d799d on 2026-12-09 18:00Z (read from ORCH `fleet.json`, read-only): BIGPICKLE
last seen 7,662 s ago with 11 open orders (oldest 48,038 s); RAKU one DISPATCHED order at
25,397 s; relay keeps 500 messages, oldest 14,062 s old. Three opencode sessions (QWEN Qwen3.8
27B, BIGPICKLE, HUANG Nemotron 30B) shared `/home/ec2-user/slavebot`; its `AGENTS.md` named
HUANG; a BIGPICKLE state sat at `/tmp/ct-1000/6fcdc80d799d/worker_state.json`. ORCH is a chat on a
5-minute patrol; agents join by pasted prompt only. Owner rule: no client file steps.

## Decisions

1. **Healing runs inside `orch-next`.** It is the one ORCH command the patrol always runs, so
   re-send, LOST and silent handoff need no daemon. Each pass is bounded (at most 20 actions).
2. **Re-send keeps the id.** Workers already dedupe by order id, so a re-send never runs twice.
3. **Retention by relay profile.** AgentNtfy: 3 h (500 messages kept, about 4 h at current
   traffic, with margin). ntfy.sh: 10 h (12 h cache, margin). Unknown relays: 3 h.
4. **Pool claim by relay order.** All parties read one topic in one order, so "first ACK on the
   relay" is the same answer for everyone. The claimer waits up to 15 s inside its own `ct next`
   for the relay to show who was first. ORCH confirms on its next pass and CANCELs losers that did
   not drop (old clients).
5. **Pool orders have no target instance.** They are accepted by any ACTIVE worker whose
   `halt_epoch` is not above the order's. 1.5 workers ignore `*` orders without a matching
   `target_inst`, so pool work only reaches 1.6 workers; ORCH re-issues a pool order to a named
   worker if nobody claims it in 30 minutes.
6. **Reprint, not new wait.** While `active` is set, `ct next` returns it at once. Agents that
   lost the text get it back; agents that still have it see the same oid and carry on.
7. **State guard.** The fleet folder is the parent of per-name folders; `ct` detects it by the
   presence of other handle subdirectories or a `worker_state.json` with another `name`.
8. **Prompt.** Owner-voice first line; no file steps; read-the-script allowed. Removes the
   1.4 loop contract file step and the 1.5 `--token-file` prompt.

9. **Shown state.** `fleet.json.workers[w].state` keeps the raw last STATUS; `orch-status`
   computes `shown_state` = working if any CLAIMED attempt or an ACK newer than the last
   RESULT/ERROR, else the last STATUS if newer than that RESULT/ERROR, else idle. STATUS frames
   carry `ts`, so a late old one is ignored.

## Risks

- A pool order can run twice when an old (1.5) worker ignores the drop rule: ORCH CANCELs it on
  its next pass; read-only work makes a double run harmless.
- Silent handoff can cancel work of an agent that was only slow; the handoff threshold is 60 minutes (`--silent-after`)
  with the clock paused during an ACKed order (1.4 rule), so long orders are safe.
