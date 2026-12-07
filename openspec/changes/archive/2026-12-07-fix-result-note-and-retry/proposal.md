## Why

The drain fleet found two bugs. A worker's `ct done --note N` stores the note on the attempt, but
the RESULT event that ORCH reads (`ct orch-next`, `run-orch` CT_EVENTS_JSON) drops it. And
`--retry-of X` leaves X running when X is still DISPATCHED or CLAIMED, so the retry waits behind it.

## What changes

- The RESULT event carries `note`. `ct orch-status` shows `note` and `reason` per attempt.
- `create_order` with `retry_of` marks a non-terminal original `TERMINAL` / `CANCELLED` (reason
  `retried`) and queues a signed `CANCEL` with `oid=<X>` to X's worker. Workers already handle it.

CT1 frames: no new frame. `CANCEL` gains no new key (it already accepts `oid`). Event JSON gains
the `note` key. Files and CLI flags: unchanged.

## Out of scope

Cancelling dependents, changing `unblock_on`, or new CLI flags.
