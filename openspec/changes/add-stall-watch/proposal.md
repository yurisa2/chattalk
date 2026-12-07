# Proposal

## Why

In live runs, workers stalled silently: an agent claimed an order and then waited on a
permission prompt, or ended its turn after answering in chat. ORCH only showed the
attempt as `DISPATCHED` or `CLAIMED`, and a person had to notice. `ct` should flag
these stalls itself, because a model cannot be relied on to report them.

## What Changes

- New command `ct watch [--ack-after S] [--result-after S]`, run as ORCH:
  - an attempt still `DISPATCHED` after `--ack-after` (default 600 s) is a stall `no_ack`;
  - an attempt still `CLAIMED` after `--result-after` (default 1800 s) is a stall `no_result`;
  - each stall is emitted once as a `STALLED` event (`ct orch-next`) and sent to OP as one
    `ALERT` frame (existing type, new body keys `oid`, `worker`, `kind`, `age`).
- `fleet.json` attempts gain `dispatched_at`, `claimed_at` and `stall_alerted` fields.
- `ct orch-status` shows each open attempt's age.
- No new frame types, no wire-format change, no change for workers.

## Out of scope

- Re-sending or reassigning orders automatically (ORCH proposes, OP decides).
- Liveness pings from workers (would need a new frame type).

## Capabilities

### New Capabilities
- `stall-watch`: detecting and reporting attempts that stopped moving.

### Modified Capabilities
- none
