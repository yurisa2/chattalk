# halt-resume Specification

## Purpose

Gives OP a durable stop switch and an exact view of whether a command landed.

## Requirements

### Requirement: HALT
On `!halt` ORCH SHALL, in one write: `halt_epoch += 1`, `paused = true`, cancel every
non-terminal attempt (including unpublished ones), queue `CANCEL ALL(halt_epoch=E)`, and store
the reply in `control_outcomes` (kept 24 h, at most 200). While paused, new orders MUST be
refused. On restart ORCH MUST publish `pending_controls` first.

#### Scenario: Crash after HALT
- **GIVEN** ORCH committed a HALT and crashed before publishing
- **WHEN** it restarts
- **THEN** it publishes CANCEL ALL and the stored REPLY before anything else, still paused

### Requirement: Idempotent control retry
For a CONTROL whose id is in `control_outcomes`, ORCH SHALL resend the stored REPLY and MUST NOT
apply it again. This check runs before `seen_ids` and freshness.

#### Scenario: Retried halt
- **GIVEN** `!halt` with id H99 was applied
- **WHEN** OP runs `ct say --retry-id H99 '!halt'` 500 s later
- **THEN** OP gets the same REPLY and `halt_epoch` does not change

### Requirement: Epoch cutoff at the worker
A worker that receives a valid ORDER with `halt_epoch = E` above its own SHALL set its epoch to
E, cancel all older work, and queue the order. A later `CANCEL ALL(E)` is then a no-op. Orders
below the worker's epoch MUST be ignored.

#### Scenario: New order beats delayed cancel
- **GIVEN** the worker is at epoch 0 with old orders queued
- **WHEN** an epoch-1 ORDER arrives before `CANCEL ALL(1)`
- **THEN** old orders are dropped, the new one stays, and the late CANCEL changes nothing

### Requirement: Operator certainty
`ct say` SHALL report one of `RELAY_REJECTED`, `DELIVERY_UNKNOWN`, `RELAY_ACCEPTED`,
`ORCH_CONFIRMED` (a REPLY with the same id), exiting 12, 11, 10 or 0. `RELAY_ACCEPTED` and
`ORCH_CONFIRMED` MUST NOT be downgraded by a later retry.

#### Scenario: Unknown then confirmed
- **GIVEN** a CONTROL publish timed out
- **WHEN** ORCH's correlated REPLY arrives
- **THEN** the state becomes `ORCH_CONFIRMED`
