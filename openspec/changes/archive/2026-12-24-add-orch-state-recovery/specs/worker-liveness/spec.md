## ADDED Requirements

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
