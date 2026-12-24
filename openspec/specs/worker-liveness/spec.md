# worker-liveness Specification

## Purpose

Tell ORCH whether a worker is alive: STATUS heartbeats, ping, leave, retire, and an alert when a worker that was heard goes quiet or hangs.

## Requirements

### Requirement: Heartbeat cadence
A joined worker waiting in `ct next` SHALL publish `STATUS` (`state` idle, working, stuck or
left; `oid` when active; `inst`; `gen`) every `hb` seconds. `hb` SHALL default to 600 for the
AgentNtfy relay and 0 (off) for ntfy.sh and unknown relays. `ct join --heartbeat S` SHALL set 0
or 60 to 3600, and HELLO SHALL carry it. A worker MUST NOT send STATUS while not joined.

#### Scenario: AgentNtfy idle worker
- **GIVEN** a joined worker on AgentNtfy idle for 25 minutes
- **WHEN** it loops on `ct next`
- **THEN** the relay holds 2 or 3 STATUS frames with `state=idle`

#### Scenario: ntfy.sh worker
- **GIVEN** a worker joined on ntfy.sh with no `--heartbeat`
- **WHEN** it waits for an hour
- **THEN** it sends no STATUS frame

### Requirement: Ping
`ct ping --name W` SHALL send one STATUS now with the current state, and its output SHALL end
with a NEXT line. A worker on a long order MAY run it.

#### Scenario: Long order ping
- **GIVEN** W has an open order for 20 minutes
- **WHEN** it runs `ct ping --name W`
- **THEN** one STATUS `working` with the oid is published

### Requirement: Last seen
ORCH SHALL keep per worker `last_seen` in persisted state, set by any valid frame of the
current instance. A missing value on load and every value after lease takeover SHALL be set to
now. `ct orch-status` SHALL show `last_seen` and its age.

#### Scenario: Takeover
- **GIVEN** a new ORCH takes the lease while QWEN was last heard 50 minutes ago
- **WHEN** it runs its first check
- **THEN** QWEN's age counts from the takeover, so no alert fires at once

### Requirement: Silent clock
ORCH SHALL raise `silent` for a worker only when it is armed by a first STATUS, has `hb` over 0,
is not retired, left or superseded, has no ACKed open order, and has sent no frame for
`max(1500, 2.5*hb)` seconds. Alert state SHALL be keyed by (worker, inst).

#### Scenario: Never armed
- **GIVEN** a worker that joined and sent no STATUS
- **WHEN** an hour passes
- **THEN** no `silent` is raised

#### Scenario: New instance
- **GIVEN** a silent alert for QWEN inst A, then QWEN rejoins as inst B and goes silent
- **WHEN** the threshold passes
- **THEN** a second alert is raised for inst B

### Requirement: Ping before alert
At the silent threshold ORCH SHALL post one plain page line `@<NAME> run ./ct next --name
<NAME>`. If the worker is still silent 10 minutes later, ORCH SHALL send one ALERT to OP and
emit one `STALLED kind=silent`. Any frame from the worker SHALL reset the period.

#### Scenario: Agent stopped its loop
- **GIVEN** QWEN (hb 600) last sent a frame at 07:56
- **WHEN** ORCH runs `ct orch-next` at 08:22 and again at 08:33
- **THEN** the page gets the @QWEN line at 08:22 and OP gets one ALERT at 08:33

#### Scenario: Agent comes back
- **GIVEN** the page line was posted for QWEN
- **WHEN** QWEN sends a STATUS before the grace ends
- **THEN** no ALERT is sent

### Requirement: Stuck call
`ct next` SHALL store `call_started_at` and `call_timeout`. A STATUS built when the call has run
longer than its timeout plus 60 seconds SHALL carry `state=stuck`, and ORCH SHALL emit one
`STALLED kind=stuck` per period.

#### Scenario: Hung curl
- **GIVEN** a `ct next --timeout 120` still running after 200 seconds
- **WHEN** `ct ping --name W` runs from another shell
- **THEN** the STATUS says `stuck` and ORCH emits `STALLED kind=stuck`

### Requirement: Leave and retire
`ct leave --name W` SHALL send STATUS `left`. `ct orch-retire W` SHALL mark W retired in ORCH
state. Neither SHALL alert later. A HELLO from a new instance MUST clear the mark.

#### Scenario: Stopped on purpose
- **GIVEN** `ct leave --name W` ran and one hour passed
- **WHEN** ORCH runs its check
- **THEN** no `silent` is raised for W

### Requirement: State follows orders
ORCH SHALL derive each worker's shown state from its orders as well as its STATUS: an ACK sets the
worker to `working`; while the worker holds a CLAIMED order, `ct orch-status` and the `STALLED`
and refill logic MUST show `working`, whatever its last STATUS said. The worker SHALL show `idle`
only after a STATUS newer than its last RESULT or ERROR, with no CLAIMED order open.

#### Scenario: Long order after an idle heartbeat
- **GIVEN** CODEX sent STATUS idle, then ACKed order of0dcabd0 and works on it for 30 minutes
- **WHEN** ORCH runs `ct orch-status`
- **THEN** CODEX shows `working` with oid of0dcabd0, not `idle`

#### Scenario: Idle after finishing
- **GIVEN** CODEX sent RESULT for its only order
- **WHEN** it later sends STATUS idle from `ct next`
- **THEN** ORCH shows CODEX as `idle`

#### Scenario: Old idle heartbeat arrives late
- **GIVEN** CODEX's STATUS idle has a `ts` older than its latest ACK
- **WHEN** ORCH reads it
- **THEN** CODEX stays `working`

### Requirement: Working heartbeat after claim
A worker SHALL send one STATUS `state=working` with the oid right after it ACKs an order, so
`last_seen` and the shown state change at claim time, not at the next `ct next` call.

#### Scenario: Claim updates the channel
- **WHEN** QWEN claims an order inside `ct next`
- **THEN** the relay has its ACK followed by a STATUS working for that oid

### Requirement: Re-join a different ORCH
ORCH frames SHALL carry `orch=<ORCH instance id>`. A joined worker SHALL remember the last one it
saw, and when a valid ORCH frame shows a different one, or a `JOIN_ACK` for its inst carries
`rehello=1`, it SHALL send HELLO with its current inst and keep its worker state.

#### Scenario: ORCH replaced
- **GIVEN** W1 joined while ORCH instance A served
- **WHEN** ORCH instance B sends any frame to W1 or `*`
- **THEN** W1 sends one HELLO with the same inst, and B answers JOIN_ACK with the same gen

### Requirement: Re-HELLO without cutoff
A worker that is re-joining SHALL repeat HELLO after 15, 30, 60, 60 and 60 seconds, then every 300
seconds, until a JOIN_ACK for its inst arrives. It MUST NOT stop after a fixed number of tries.

#### Scenario: ORCH down for an hour
- **GIVEN** W1 started to re-join and no ORCH answers for an hour
- **WHEN** a new ORCH starts
- **THEN** W1's next HELLO, at most 5 minutes later, is answered and W1 is live again

### Requirement: Unknown worker is asked to re-join
When ORCH reads a STATUS, ACK, RESULT or ERROR from a worker it does not know (no entry, or a
different current inst that is not retired), it SHALL send that worker one `JOIN_ACK` with
`inst=<its inst>` and `rehello=1`, at most once per 10 minutes per (worker, inst). Workers older
than 1.7 ignore it.

#### Scenario: State lost, rebuild missed a worker
- **GIVEN** ORCH has no entry for W2 and W2 sends STATUS
- **WHEN** ORCH reads it
- **THEN** W2 receives `JOIN_ACK rehello=1`, replies HELLO and gets a gen

### Requirement: Gen follows the worker
A STATUS, ACK, RESULT or ERROR whose inst matches a known worker and whose `gen` is higher than
ORCH's SHALL raise ORCH's gen for that worker.

#### Scenario: Worker ahead of a rebuilt roster
- **GIVEN** a rebuilt ORCH holds W1 at gen 1 and W1 reports gen 3
- **WHEN** ORCH reads the frame
- **THEN** orders to W1 carry `target_gen=3`
