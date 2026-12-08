## ADDED Requirements

### Requirement: JOIN_FAILED names the fleet
The `JOIN_FAILED` output (exit 5) SHALL name the fleet id, relay URL and the last 4 characters
of the topic. If the worker never saw any frame from ORCH on that topic, it SHALL add "no ORCH
seen on this fleet: check the token" and give the join command as NEXT.

#### Scenario: Wrong topic
- **GIVEN** a worker joined with a token whose topic no ORCH uses
- **WHEN** `ct next` ends with JOIN_FAILED
- **THEN** the output names its fleet id and says no ORCH was seen on it
