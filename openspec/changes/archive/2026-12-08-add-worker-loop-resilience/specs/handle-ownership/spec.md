## MODIFIED Requirements

### Requirement: Joining
`OP` and `ORCH` MUST NOT send HELLO. A worker handle SHALL match `[A-Z][A-Z0-9_]{1,15}`. A
joining worker SHALL create `inst=<13-digit epoch ms>-<4hex>`, enter `JOINING` with
`gen=null`, and send HELLO (same `inst`, `hb`, fresh `ts`) after 0, 15, 30 and 60 s, then every
120 s while `ct next` waits, until a matching `JOIN_ACK(inst, gen, halt_epoch)` arrives.
`JOIN_FAILED` SHALL come only after 30 minutes with no JOIN_ACK, ending with `NEXT: <join command>`.

#### Scenario: Lost JOIN_ACK
- **GIVEN** ORCH accepted a HELLO but its JOIN_ACK was lost
- **WHEN** the worker retries HELLO with the same `inst`
- **THEN** ORCH resends JOIN_ACK with the same `gen`

#### Scenario: ORCH on a 5-minute patrol
- **GIVEN** an ORCH that reads the relay only every 5 minutes
- **WHEN** a new worker runs `ct next` right after joining
- **THEN** it is joined within one patrol and `ct next` never exits 5

#### Scenario: Join failed
- **GIVEN** no JOIN_ACK for 30 minutes
- **WHEN** `ct next` exits 5
- **THEN** the last line is `NEXT: ./ct join --name <NAME> --token <TOKEN>`
