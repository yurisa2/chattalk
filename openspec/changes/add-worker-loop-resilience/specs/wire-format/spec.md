## MODIFIED Requirements

### Requirement: Frame layout
A frame SHALL be one line `CT1|<ts>|<id>|<from>|<to>|<type>|<body>|<mac>` with exactly eight
`|`-separated fields. `<type>` MUST be one of HELLO, JOIN_ACK, SUPERSEDE, ORDER, ACK, RESULT,
ERROR, CANCEL, CONTROL, CHAT, REPLY, ALERT, LEASE, STATUS. `<to>` MAY be `*` for a broadcast. A
receiver that does not know a type MUST drop the frame without other effect.

#### Scenario: Wrong field count
- **GIVEN** a line with nine `|`-separated fields
- **WHEN** it is parsed
- **THEN** it is rejected as `bad_shape`

#### Scenario: LEASE frame
- **WHEN** ORCH publishes `LEASE` to `*` with `orch`, `lease` and `ttl`
- **THEN** a v1.2 receiver parses it and a v1.1 receiver drops it

#### Scenario: STATUS frame
- **WHEN** a worker publishes `STATUS` to ORCH
- **THEN** a v1.4 ORCH records it and a v1.3 ORCH drops it
