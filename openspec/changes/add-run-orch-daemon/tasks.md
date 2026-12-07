# Tasks

## 0. Prerequisite

- [ ] 0.1 Apply `add-stall-watch` first (attempt timestamps, stall check, `STALLED` event).

## 1. Daemon core

- [ ] 1.1 Add `pending_wake` and `orch_turn` to the ORCH default state and route events after
  each poll (wake types to `pending_wake`, others to `events.log`). Test: a non-wake event never
  lands in `pending_wake`.
- [ ] 1.2 Add `Orch.run_orch(...)` with the single-instance `orch.lock`, protocol loop, flush and
  stall check each cycle. Tests: `!status` gets `ORCH_CONFIRMED` without starting the command;
  HELLO gets JOIN_ACK; a second daemon on the same home exits non-zero.

## 2. Turns

- [ ] 2.1 Start one batched turn with `CT_PROMPT`, `CT_EVENTS_JSON`, `CT_HOME`, `CT_BIN`,
  `CT_NAME`, `CT_HALT_EPOCH`, own process group, output under `runs/orch-*.out`. Tests: CHAT and
  RESULT in one cycle give one turn listing both; an event during a turn goes to the next turn.
- [ ] 2.2 Kill the turn on halt and on `--turn-timeout`; requeue its events; no turns while
  paused. Tests: `!halt` mid-turn kills the process group and no turn starts until `!resume`;
  a hung child is killed after the timeout and the relay is still served.
- [ ] 2.3 Restart recovery: kill a leftover `orch_turn` pgid and redeliver its events marked
  `redelivered`. Test: a stored turn with a live sleeping child is killed and its events return.
- [ ] 2.4 Stall integration: a stalled order raises one ALERT and wakes the model with
  `STALLED`. Test with a fake clock.

## 3. CLI and docs

- [ ] 3.1 Add `ct run-orch` (`--cmd`/`--agent`, `--turn-timeout`, `--wake-on`, `--ack-after`,
  `--result-after`). Test: argument parsing and the preset command.
- [ ] 3.2 Update `ct role orch`, `roles/orchestrator.md`, `README.md` and `docs/agents.md` with
  daemon mode.
- [ ] 3.3 All tests live in `tests/test_run_orch.py` with the `world` fixture and the mock relay.
  Full `python -m pytest -q` passes locally; CI green on main.
