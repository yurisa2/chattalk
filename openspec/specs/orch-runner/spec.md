# orch-runner Specification

## Purpose

TBD - created by archiving change add-run-orch-daemon. Update Purpose after archive.

## Requirements

### Requirement: Protocol without a model
`ct run-orch` SHALL poll the relay continuously and handle all protocol traffic in-process:
HELLO, ACK, RESULT, ERROR, CONTROL and dependency release, publishing pending controls first.
These MUST NOT start a model turn. Only one `run-orch` SHALL run per runtime directory; a second
one MUST exit non-zero.

#### Scenario: Status without waking the model
- **GIVEN** `ct run-orch` is running with a model command
- **WHEN** OP sends `!status`
- **THEN** OP gets `ORCH_CONFIRMED` and the model command is not started

#### Scenario: Worker joins
- **WHEN** a worker sends HELLO
- **THEN** it receives JOIN_ACK while no model turn is running

### Requirement: Stall check every cycle
`ct run-orch` SHALL run the stall check from `stall-watch` on every cycle with its
`--ack-after` and `--result-after` limits, so stall alerts reach OP without a model.

#### Scenario: Stalled worker
- **GIVEN** an order dispatched longer ago than `--ack-after` with no ACK
- **WHEN** the daemon cycles
- **THEN** OP receives one ALERT for it and a `STALLED` event is queued for the model

### Requirement: Event-driven turns
The daemon SHALL start the configured command only when at least one event whose type is in
`wake_on` is pending (default `CHAT`, `RESULT`, `ERROR`, `ORPHANED`, `BLOCKED_DEPENDENCY`,
`WORKER_JOINED`, `STALLED`). All pending wake events SHALL be passed to one turn in
`CT_EVENTS_JSON` with `CT_PROMPT`, `CT_HOME`, `CT_BIN`, `CT_NAME` and `CT_HALT_EPOCH` set. At most
one turn runs at a time; events that arrive during a turn wait for the next one. Other events are
logged and never start a turn.

#### Scenario: Result wakes the model
- **GIVEN** no turn is running
- **WHEN** a worker's RESULT and a CHAT from OP arrive in the same cycle
- **THEN** one turn starts and `CT_EVENTS_JSON` lists both events

#### Scenario: Busy model
- **GIVEN** a turn is running
- **WHEN** another RESULT arrives
- **THEN** the relay is still served and the RESULT is delivered in the next turn

### Requirement: Turn control
Each turn SHALL run in its own process group with output in
`$CT_HOME/runs/orch-<ts>-<rand>.out`. When `halt_epoch` rises during a turn, the daemon MUST kill
that process group at once and MUST NOT start turns while paused. A turn running longer than
`--turn-timeout` (default 300 s) MUST be killed. Events of a killed turn are kept for the next
turn after resume.

#### Scenario: Halt mid-turn
- **GIVEN** a turn is running
- **WHEN** OP sends `!halt`
- **THEN** the turn's process group is killed, OP gets `ORCH_CONFIRMED`, and no turn starts until `!resume`

#### Scenario: Hung turn
- **GIVEN** a turn that never exits
- **WHEN** `--turn-timeout` passes
- **THEN** its process group is killed and the daemon keeps serving the relay

### Requirement: Restart safety
The running turn and pending wake events SHALL be stored in `fleet.json`. After a daemon
restart, a turn left from the old run MUST be killed if its process group is still alive, and its
events MUST be delivered again in the next turn with `redelivered: true`.

#### Scenario: Daemon crash during a turn
- **GIVEN** the daemon died while a turn was running
- **WHEN** it restarts
- **THEN** the old process group is killed and the next turn gets the same events marked `redelivered`

### Requirement: Human wake
`HUMAN` SHALL be in the default `wake_on` list of `ct run-orch`, and the turn prompt SHALL tell
the model to answer with `ct reply --name ORCH`. A patrol-driven ORCH SHALL get `HUMAN` events
from `ct orch-next` like other events.

#### Scenario: Question to a daemon ORCH
- **GIVEN** `ct run-orch` is running with no turn in progress
- **WHEN** a person posts "who is running what"
- **THEN** one model turn starts with the `HUMAN` event in `CT_EVENTS_JSON`
