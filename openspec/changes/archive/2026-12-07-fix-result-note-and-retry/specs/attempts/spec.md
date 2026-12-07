## MODIFIED Requirements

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

## ADDED Requirements

### Requirement: RESULT events carry the note
The `RESULT` event ORCH emits (`ct orch-next`, `run-orch` CT_EVENTS_JSON) SHALL include the
worker's `note`, and `ct orch-status` SHALL show `note` and `reason` for each attempt that has one.

#### Scenario: Note survives to ORCH
- **GIVEN** a worker finishes with `ct done --verdict OK --link L --note N`
- **WHEN** ORCH reads the RESULT event
- **THEN** the event has `note` = `N`, and `ct orch-status` shows `note` = `N` for that order
