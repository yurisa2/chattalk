## ADDED Requirements

### Requirement: Silent stall kind
The stall check SHALL also report `kind=silent` for joined workers with no frame for 25 minutes,
as specified in `worker-liveness`, with the same report-once rule as other kinds.

#### Scenario: Watch reports a silent worker
- **GIVEN** CODEX sent nothing for 30 minutes
- **WHEN** `ct watch` runs
- **THEN** it reports one `STALLED kind=silent worker=CODEX`
