# Tasks

## 1. Wire

- [x] 1.1 Add `LEASE` to the frame types; unknown types are dropped quietly. Tests: LEASE
  round-trips; a parser without LEASE drops it without error.

## 2. ORCH side

- [x] 2.1 `orch_inst`, claim wait, claim, renew every ttl/3 in `run-orch`; `--lease-ttl`.
  Tests (mock relay, fake clock): first ORCH claims lease 1 after one ttl; renewals go out.
- [x] 2.2 Standby and tie-break. Tests: a second ORCH on the same topic stands by and does
  not answer HELLO or `!status`; equal-epoch claims resolve to the lower instance id.
- [x] 2.3 `lease` key on every ORCH frame; one-shot ORCH commands refuse with `LEASE_HELD`.
  Tests: frames carry `lease`; `orch-order` fails while another lease is live.
- [x] 2.4 Takeover after expiry with one ALERT to OP. Test: stop holder, advance clock, standby
  claims lease 2 and alerts once.

## 3. Worker and OP side

- [x] 3.1 Track `lease_seen`; ignore lower-lease ORCH frames; lease 0 accepted only while
  nothing higher was seen; re-HELLO on a higher lease. Tests: stale ORDER ignored; old-ORCH
  JOIN_ACK accepted; worker re-joins after takeover and gets work from the new ORCH.

## 4. Docs and release

- [x] 4.1 Document the lease, `--lease-ttl`, cost on ntfy.sh, and "standby" in README,
  `docs/agents.md`, `roles/orchestrator.md` and `ct role orch`.
- [x] 4.2 Full pytest passes locally; `openspec validate --all` passes; CI green on main.
