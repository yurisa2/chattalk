# Tasks

## 1. Spec

- [x] 1.1 Proposal, design (findings for a, b, c), spec deltas; `openspec validate --all` passes.

## 2. State safety

- [ ] 2.1 Durable ORCH directory with one-time copy migration and fallback. Tests: path under
  `XDG_STATE_HOME`, migration copies and leaves old, no durable base falls back, workers unchanged.
- [ ] 2.2 `fleet.json.bak` rolling backup, corrupt file moved aside, backup load, empty fallback
  with `needs_rebuild`. Tests: corrupt with good backup, corrupt without backup, backup refreshed
  at most once a minute, no JSON crash from the CLI.

## 3. Rebuild

- [ ] 3.1 `Orch.rebuild()` and `ensure_state()` wired into `orch-next`, `orch-order`, `orch-status`,
  `watch`, `run-orch`. Tests: empty state, new host, higher worker gen, retired insts, `left`,
  halt epoch and pause, lease; a test that fails when the call is removed.
- [ ] 3.2 Open orders from ORDER frames; stub for an unexplained `working` oid; replay applies
  ACK/RESULT/ERROR with `redelivered`; healing resends and LOSTs. Tests incl. window expired.
- [ ] 3.3 Gen follows the worker (`touch`). Test.
- [ ] 3.4 RECOVERED line, printed once. Tests for empty, backup, moved.

## 4. Worker side

- [ ] 4.1 `orch=` key on ORCH frames; worker re-HELLO on a different `orch` or `rehello=1`.
- [ ] 4.2 No cutoff: slow retry every 300 s. ORCH answers unknown workers with `rehello=1`, once per
  10 minutes. Tests: 20 tries without stop, unknown STATUS gets one JOIN_ACK, 1.6-style worker
  ignores it.

## 5. Release

- [ ] 5.1 Release 1.7.0 (`RELEASE`, banner test); docs/agents.md note; full pytest in CI; archive the
  change; `openspec list` empty.
