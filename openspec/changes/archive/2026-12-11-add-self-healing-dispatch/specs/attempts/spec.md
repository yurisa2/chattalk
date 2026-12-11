## ADDED Requirements

### Requirement: LOST outcome
`LOST` SHALL be a terminal outcome for an attempt that was never acknowledged within the relay
retention window. A LOST attempt counts as not done for dependencies, and its re-issued attempt
takes over its dependents, as `--retry-of` does.

#### Scenario: Dependent follows the re-issue
- **GIVEN** B waits on A and A becomes LOST and is re-issued as A2
- **WHEN** A2 returns verdict OK
- **THEN** B is released
