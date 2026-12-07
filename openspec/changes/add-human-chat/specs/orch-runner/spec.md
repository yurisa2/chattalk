## ADDED Requirements

### Requirement: Human wake
`HUMAN` SHALL be in the default `wake_on` list of `ct run-orch`, and the turn prompt SHALL tell
the model to answer with `ct orch-reply --human`. A patrol-driven ORCH SHALL get `HUMAN` events
from `ct orch-next` like other events.

#### Scenario: Question to a daemon ORCH
- **GIVEN** `ct run-orch` is running with no turn in progress
- **WHEN** a person posts "who is running what"
- **THEN** one model turn starts with the `HUMAN` event in `CT_EVENTS_JSON`
