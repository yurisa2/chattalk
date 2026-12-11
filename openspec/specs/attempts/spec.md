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
When an order is created with `--retry-of X` and X is not terminal, ORCH SHALL mark X
`TERMINAL` with outcome `CANCELLED` and reason `retried`, and queue a signed `CANCEL` with
`oid=X` to X's worker. Dependents of X then follow the retry.

#### Scenario: FIX_FIRST blocks
- **GIVEN** B waits on A
- **WHEN** A returns verdict `FIX_FIRST`
- **THEN** B becomes `BLOCKED_DEPENDENCY` and is never sent

#### Scenario: Hidden cycle through retry
- **GIVEN** B waits on A
- **WHEN** ORCH creates R with `--retry-of A --after B`
- **THEN** it is rejected with `DEPENDENCY_CYCLE`

#### Scenario: Retry stops a claimed original
- **GIVEN** worker W1 has claimed X and is running it
- **WHEN** ORCH creates R with `--retry-of X`
- **THEN** X becomes `CANCELLED`, W1 receives `CANCEL oid=X` and drops X, and W1 claims R

#### Scenario: Retry of a terminal original
- **GIVEN** X ended with an ERROR
- **WHEN** ORCH creates R with `--retry-of X`
- **THEN** no `CANCEL` is sent and X keeps its outcome

### Requirement: RESULT events carry the note
The `RESULT` event ORCH emits (`ct orch-next`, `run-orch` CT_EVENTS_JSON) SHALL include the
worker's `note`, and `ct orch-status` SHALL show `note` and `reason` for each attempt that has one.

#### Scenario: Note survives to ORCH
- **GIVEN** a worker finishes with `ct done --verdict OK --link L --note N`
- **WHEN** ORCH reads the RESULT event
- **THEN** the event has `note` = `N`, and `ct orch-status` shows `note` = `N` for that order

### Requirement: Note auto-fit
When `ct done` gets a `--note` that would make the RESULT frame exceed its size limit, it SHALL
cut the note on a character boundary, end it with `…(cut)`, publish, and exit 0. The stdout
JSON and the RESULT body SHALL carry `note_cut` (true), `note_kept` and `note_was` (character
counts). `ct done` MUST NOT fail with `FRAME_TOO_LARGE` because of the note alone.

#### Scenario: Long note
- **WHEN** a worker runs `ct done --verdict OK --note "<3000 characters>"`
- **THEN** the RESULT note ends in `…(cut)`, `note_was` is 3000 and exit is 0

#### Scenario: Multi-byte note
- **WHEN** the note holds 2000 characters of 3-byte text
- **THEN** the cut keeps whole characters and the frame is valid UTF-8

### Requirement: Full note as parts
When a cut happened and the full note fits in 8 parts, `ct done` SHALL also send it to ORCH as a
REPLY in (k/n) parts that name the oid. Otherwise only the cut note SHALL be sent.

#### Scenario: Note fits in parts
- **WHEN** a 3000-character note is cut
- **THEN** ORCH receives the RESULT and a REPLY with 2 or more parts that joins to the full note

### Requirement: Unprinted order is delivered again
`handoff` SHALL record `print_started` before it writes the order to stdout. When `ct next` finds
`LAUNCHING` with `print_started` false, it SHALL print the order again and exit 0. With
`print_started` true and no `HANDED_OFF`, it SHALL exit 3 with
`NEXT: ./ct next --name <NAME> --resume-active`.

#### Scenario: Tool killed after claim
- **GIVEN** a `ct next` killed after the claim and before any output
- **WHEN** the worker runs `ct next` again
- **THEN** the same order is printed and exit is 0, not 3

#### Scenario: Killed during print
- **GIVEN** a kill after `print_started` was set
- **WHEN** the worker runs `ct next` again
- **THEN** exit is 3 and the last line is the `--resume-active` command

### Requirement: LOST outcome
`LOST` SHALL be a terminal outcome for an attempt that was never acknowledged within the relay
retention window. A LOST attempt counts as not done for dependencies, and its re-issued attempt
takes over its dependents, as `--retry-of` does.

#### Scenario: Dependent follows the re-issue
- **GIVEN** B waits on A and A becomes LOST and is re-issued as A2
- **WHEN** A2 returns verdict OK
- **THEN** B is released
