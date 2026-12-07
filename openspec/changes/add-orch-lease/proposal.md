# Proposal

## Why

Workers prove who owns a handle with HELLO, but ORCH does not. Anyone in the trust group can
run an ORCH, and the shared key makes all of them look the same. With several users on one
shared `ct`, two ORCHs on one fleet is now a real risk: both answer HELLO with their own
`gen`, both dispatch, and each keeps its own `halt_epoch`, so `!halt` stops only one of them.

## What Changes

- **New frame type `LEASE`** (wire addition, protocol stays CT1): ORCH -> `*`, body
  `orch=<orch_inst>;lease=<epoch>;ttl=<s>`. The active ORCH renews it every `ttl/3`
  (default ttl 60 s).
- **ORCH instance id** `orch_inst=<13-digit ms>-<4hex>`, made when an ORCH runtime starts.
- **Claim and standby:** before serving, an ORCH reads the relay for one `ttl`. A fresh LEASE
  from another `orch_inst` makes it a standby that answers nothing and dispatches nothing. With
  no fresh LEASE it claims `lease = last_seen + 1`. A tie at one epoch is won by the lower
  `orch_inst`; the loser stands by.
- **Fencing:** every frame ORCH sends carries `lease=<epoch>` (new body key). Workers and OP
  store the highest lease seen and ignore ORCH frames with a lower one.
- **Takeover:** a standby claims when the lease expires. Workers that see a higher lease
  re-join with a fresh HELLO (same `inst`) so the new ORCH knows them. Open attempts of the old
  ORCH are not transferred; the new ORCH sends OP one ALERT that it took over.
- `ct run-orch` holds the lease; `ct orch-next`, `orch-order`, `orch-reply` refuse with
  `LEASE_HELD` while another ORCH's lease is live.
- `fleet.json` gains `orch_inst`, `lease`, `lease_seen`; `worker_state.json` and
  `op_state.json` gain `lease_seen`.
- New flag `ct run-orch --lease-ttl S` (default 60).

## Compatibility

- Old workers drop `LEASE` (unknown type) and ignore the new `lease` key, so one ORCH with
  old workers still works; they just get no fencing.
- An old ORCH sends no lease. New workers treat lease 0 as "unknown" and accept it until they
  first see a lease above 0.

## Out of scope

- Moving attempts, dependencies or `control_outcomes` from the old ORCH to the new one.
- A lease for workers (HELLO/SUPERSEDE already covers them).

## Cost

About 3 LEASE frames a minute at the default ttl (about 4,300 a day). Fine on AgentNtfy; on
ntfy.sh it uses the free daily quota in about an hour, so docs say to raise `--lease-ttl` there.

## Capabilities

### New Capabilities
- `orch-lease`: one active ORCH per fleet, standby, takeover and fencing.

### Modified Capabilities
- `wire-format`: adds the `LEASE` frame type.
