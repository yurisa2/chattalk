## ADDED Requirements

### Requirement: Silent and stuck stall kinds
The stall check SHALL also report `kind=silent` and `kind=stuck` as specified in
`worker-liveness`, once per (worker, inst) silent period, and SHALL run inside `ct orch-next`
as well as `ct watch`.

#### Scenario: Watch reports a silent worker
- **GIVEN** CODEX, armed with hb 600, sent nothing for 30 minutes
- **WHEN** `ct watch` runs
- **THEN** it reports one `STALLED kind=silent worker=CODEX`

#### Scenario: Patrol ORCH gets it
- **GIVEN** a patrol ORCH that only runs `ct orch-next --timeout 60`
- **WHEN** a worker has been silent past its threshold
- **THEN** `ct orch-next` returns a `STALLED` event for it without `ct watch`

#### Scenario: Long order
- **GIVEN** QWEN ACKed an order 40 minutes ago and sent no other frame
- **WHEN** the check runs
- **THEN** no `silent` is reported for QWEN
