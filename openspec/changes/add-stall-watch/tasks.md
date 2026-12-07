# Tasks

## 1. Timestamps

- [ ] 1.1 Record `dispatched_at` and `claimed_at` on attempts in ORCH; backfill missing ones on
  first `watch`. Test: early ACK during `DISPATCHING` still sets both, and states never regress.

## 2. Watch command

- [ ] 2.1 Add `ct watch [--ack-after S] [--result-after S]`: detect `no_ack` and `no_result`,
  skip held, terminal and paused, emit `STALLED` events and one ALERT per attempt and kind.
  Tests: each scenario in `specs/stall-watch/spec.md`, using the mock relay and a fake clock.
- [ ] 2.2 Show attempt age in `ct orch-status`. Test: age appears for open attempts only.

## 3. Docs and release

- [ ] 3.1 Document `ct watch` in `README.md`, `roles/orchestrator.md` and the built-in
  `ct role orch` text.
- [ ] 3.2 Full pytest passes locally; CI green on main.
