# Tasks

## 1. Worker side

- [x] 1.1 Order reprint in `ct next` while an order is active (`kind=active_order`). Tests:
  reprint until done; done then next waits normally.
- [x] 1.2 One-name-per-directory guard in `ct join` and worker commands. Tests: fleet folder
  refused; another handle's state refused; default path unchanged.
- [x] 1.3 Prompt: owner-voice first line, no AGENTS.md/CLAUDE.md or file steps, always `--token`.
  Tests: text checks; old loop-contract lines gone.

## 2. ORCH healing in `orch-next`

- [x] 2.1 Re-send unACKed orders after 10 min, max 3, same id. Tests with fake clock; worker runs once.
- [x] 2.2 LOST after retention window by relay profile; re-issue to same worker or pool; LOST
  takes over dependents. Tests.
- [x] 2.3 Silent-worker handoff: cancel by oid, re-issue to pool. Tests: 11 orders moved; held
  orders keep dependencies; an ACKed long order does not trigger it.

## 3. Pool

- [x] 3.1 `orch-order --to ANY` (`pool=1`, no target instance); 1.6 workers accept. Tests.
- [x] 3.2 First-ACK-wins claim with a 15 s relay read; ORCH records the winner and CANCELs others;
  re-issue to a named worker after 30 min unclaimed. Tests incl. two claimers.

## 4. True agent state

- [x] 4.1 ORCH state follows orders: ACK sets working; CLAIMED shows working in orch-status,
  STALLED and refill; idle only after a STATUS newer than the last RESULT/ERROR; late old STATUS
  ignored. Tests for each scenario.
- [x] 4.2 Worker sends STATUS working with the oid right after its ACK. Test: relay order ACK then STATUS.

## 5. Fleet roster

- [x] 5.1 Roster in `orch-next` and `orch-status`, text and JSON (`roster`), retired excluded.
  Tests: silent for a day still listed; worker with zero orders; all workers live.
- [x] 5.2 `--silent-after MIN` (default 60) marks SILENT; handoff uses it. Tests: 61 min is
  SILENT, exactly 60 is not, flag 10.
- [x] 5.3 Retired worker: STATUS ignored, open orders listed dead, cancelled and re-issued to the
  pool, not counted as live load. Tests: retired worker posting STATUS.
- [x] 5.4 `actions` lines in `orch-next` text and JSON. Tests: SILENT and DEAD lines; none when
  nothing to do.

## 6. Docs and release

- [x] 6.1 README, docs/agents.md, roles, `ct role`; release 1.6.0.
- [x] 6.2 Full pytest passes; `openspec validate --all` passes; CI green on main.
- [x] 6.3 Archive the change (sync delta specs) after release.
