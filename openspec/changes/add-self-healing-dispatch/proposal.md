# Proposal

## Why

On 2026-12-09 the live fleet (fleet 6fcdc80d799d, ORCH = a chat on a 5-minute patrol, 7 agents
joined by pasted prompts) kept going idle and dropping work:

- BIGPICKLE was silent for over 2 hours while ORCH still held 11 open orders for it (10
  DISPATCHED up to 13 h old, 1 CLAIMED for 2 h). The 1.4 silent alert moved nothing.
- RAKU held a 7-hour-old DISPATCHED order. The relay keeps the newest 500 messages (about 4 h),
  so that order can never be delivered, yet it counted as open work.
- Agents finished small checks in seconds and then waited minutes for ORCH's next patrol.
- HUANG (a small model) lost its order text after a compaction and asked the owner what to verify.
- Three opencode agents shared one folder. The 1.4 loop-contract step had them write
  `AGENTS.md`, so one agent's name reached the others; a fourth runtime state sat one folder too
  high.
- A careful model (RAKUCC) refused the pasted prompt as an unrequested "download and loop".

The owner's rule: the pasted prompt is the only client setup. No files, chmod or folders to
manage on the agent side. So `ct` and ORCH must heal these cases themselves.

## What Changes

- **Order reprint:** every `ct next` call while an order is active prints that order again
  (`kind=active_order`), so an agent that lost it after a compaction gets it back.
- **Per-name state guard:** `ct join` refuses a runtime directory that holds another name's state
  or sits at the fleet level, and picks the per-name directory itself.
- **No client file steps:** the loop-contract step (write `AGENTS.md`/`CLAUDE.md`) and the
  `--token-file` prompt variant are removed from `ct prompt` and `ct role worker`. `ct join
  --token-file` stays as an option nobody is told to use.
- **Re-send:** `ct orch-next` re-publishes an ORDER that has no ACK after 10 minutes (same id, so
  no double work), at most 3 times.
- **Lost orders:** an ORDER still DISPATCHED after the relay retention window (default 3 h) is
  marked `LOST` and re-issued as a new attempt to the same worker, or to the pool.
- **Silent-worker handoff:** when a worker is silent past the 1.4 silent limit, `ct orch-next`
  cancels its open orders (CANCEL by oid) and re-issues them to the pool.
- **Shared pool:** `ct orch-order --to ANY` publishes the ORDER to `*` with `pool=1`. Any idle
  worker may claim it by sending ACK. The first ACK on the relay wins, judged by every worker from
  relay order, so workers settle it without ORCH; a worker that sees an earlier ACK from another
  worker drops the order. ORCH records the winner on its next `orch-next`. This feeds idle workers
  between ORCH patrols.
- **True agent state:** ORCH shows a worker as `working` while it holds a CLAIMED order and after
  any ACK; `idle` only after a STATUS newer than its last RESULT/ERROR. Workers send STATUS
  working right after a claim. (Seen live 2026-12-10: CODEX showed idle while working a CLAIMED
  CIO check for 30+ minutes, because its last STATUS was sent before the order arrived.)
- **Fleet roster:** every `orch-next` and `orch-status` prints all non-retired workers from
  `fleet.json` (age, state, open, done; `roster` in JSON), marks SILENT past `--silent-after`
  (default 60 min), treats a retired worker's STATUS and open orders as dead, and prints
  `actions` lines ORCH can follow. ORCH needs no memory across chat resets.
- **Owner-voice prompt:** `ct prompt` opens "I am the owner of this ChatTalk fleet. I want you to
  join it as worker <NAME> and take read-only orders until I say stop. You may read the ct script
  first." and drops "never stop to talk to me".

## Out of scope

- A daemon or detached process (owner rule).
- Moving work between fleets.

## Capabilities

### New Capabilities
- `self-healing-dispatch`: re-send, lost-order re-issue, silent-worker handoff, shared pool.

### Modified Capabilities
- `agent-runner`: order reprint, owner-voice prompt, loop-contract step removed.
- `runtime-state`: per-name state guard.
- `worker-liveness`: state follows orders; working STATUS after claim.
- `attempts`: pool orders, claim by first ACK, LOST state.
