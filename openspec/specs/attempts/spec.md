# attempts Specification

## Purpose

Tracks each order ORCH sends, from dispatch to a final outcome, without double work.

## Requirements

### Requirement: Monotonic states
Each attempt in `fleet.json.attempts` SHALL move only forward through
`DISPATCHING(0) < DISPATCHED(1) < CLAIMED(2) < TERMINAL(3)`. ORCH MUST record the attempt as
`DISPATCHING` before publishing, so an early ACK, RESULT or ERROR is accepted, and the
post-publish bookkeeping MUST NOT lower the state.

#### Scenario: ACK before publish returns
- **GIVEN** an ORDER publish whose HTTP reply is lost
- **WHEN** the worker's ACK arrives
- **THEN** the attempt is `CLAIMED` and the ORDER is not re-published

### Requirement: Worker handoff safety
`ct run-worker` SHALL move an order `CLAIMED -> LAUNCHING -> RUNNING`, start the command in its
own process group, and kill the group on cancel. `ct next` SHALL move it to `HANDED_OFF`. After
a crash, `LAUNCHING` (both modes) and `HANDED_OFF` (interactive) are `HANDOFF_UNCERTAIN`: the
spawner MUST emit `ERROR reason=handoff_uncertain` and never relaunch; `ct next` MUST exit 3
until `--resume-active` or `--abandon-active`.

#### Scenario: Crash while launching
- **GIVEN** a spawner crashed with an order in `LAUNCHING`
- **WHEN** it restarts
- **THEN** it emits one `ERROR handoff_uncertain` and does not run the command

### Requirement: Durable terminal frames
`ct done` and `ct error` SHALL persist `pending_terminal={order_id, frame_id, wire_frame}`
before publishing, retry that same frame, and clear the active order only after HTTP 2xx. If
the relay rejects it with a lasting 4xx, it MUST be replaced by a minimal
`ERROR reason=terminal_rejected` so the worker is never stuck.

#### Scenario: Relay refuses the result
- **GIVEN** the relay answers 403 to a RESULT
- **WHEN** the worker finishes
- **THEN** it publishes `ERROR terminal_rejected` and can claim its next order

### Requirement: Dependencies
An order MAY wait on others (`--after`). ORCH SHALL reject a cycle with `DEPENDENCY_CYCLE`,
counting the redirect a `--retry-of` adds. A held order is released when every dependency ends
in a RESULT whose verdict is in `unblock_on` (default `DONE,MERGE,OK`) and becomes
`BLOCKED_DEPENDENCY` on any other verdict or an unretried ERROR or ORPHANED dependency.

#### Scenario: FIX_FIRST blocks
- **GIVEN** B waits on A
- **WHEN** A returns verdict `FIX_FIRST`
- **THEN** B becomes `BLOCKED_DEPENDENCY` and is never sent

#### Scenario: Hidden cycle through retry
- **GIVEN** B waits on A
- **WHEN** ORCH creates R with `--retry-of A --after B`
- **THEN** it is rejected with `DEPENDENCY_CYCLE`
