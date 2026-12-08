## ADDED Requirements

### Requirement: Worker heartbeat
A worker waiting inside `ct next` SHALL publish a `STATUS` frame to ORCH with `state`
(`idle` or `working`), `oid` when an order is active, `inst` and `gen`, at most once every 10
minutes and at least once every 10 minutes of waiting. A worker MUST NOT send STATUS while not
joined.

#### Scenario: Idle worker
- **GIVEN** a joined worker calling `ct next --timeout 540` with no orders for 25 minutes
- **WHEN** the calls run back to back
- **THEN** the relay has 2 or 3 STATUS frames from it with `state=idle`

### Requirement: Last seen
ORCH SHALL record, per joined worker, the time of the last valid frame of any type from that
worker's current instance. `ct orch-status` SHALL show it as `last_seen` and its age in seconds.

#### Scenario: Status shows last seen
- **GIVEN** QWEN's last frame arrived 300 s ago
- **WHEN** ORCH runs `ct orch-status`
- **THEN** QWEN shows `last_seen_age` near 300

### Requirement: Silent-worker alert
When a joined worker's last frame is older than 25 minutes, ORCH SHALL raise one `STALLED` event
with `kind=silent` and the worker name, send one ALERT to OP and post one plain line on the relay
page naming the worker and how long it has been silent. The alert MUST be sent once per silent
period and reset when the worker sends any frame. Superseded workers MUST NOT alert.

#### Scenario: Agent stopped its loop
- **GIVEN** QWEN stopped calling `ct next` at 07:56
- **WHEN** ORCH cycles at 08:22
- **THEN** OP and the page get one line like "QWEN has been silent for 26 min"

#### Scenario: Agent comes back
- **GIVEN** a silent alert was sent for QWEN
- **WHEN** QWEN sends a STATUS frame and later goes silent again
- **THEN** a second alert is sent for the new silent period
