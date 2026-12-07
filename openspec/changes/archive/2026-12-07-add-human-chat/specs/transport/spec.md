## ADDED Requirements

### Requirement: Readable publishes
The transport SHALL be able to publish a plain-text line with a title and tags, skipping base64
mode for that line. Titles MUST be a handle and role only (no header injection). A 403 or other
4xx on a readable publish MUST be reported to the caller and MUST NOT be retried as base64.

#### Scenario: Firewall refuses a reply
- **GIVEN** the relay firewall returns 403 for a reply text
- **WHEN** ORCH publishes it
- **THEN** `ct reply --name ORCH` exits 6 with the HTTP code and nothing is retried

### Requirement: Stream metadata
The stream SHALL give each message's relay `time`, `title` and `tags` next to its text, so a
receiver can tell a human line from a signed one. Old signed traffic MUST behave as before.

#### Scenario: Tags survive
- **GIVEN** a message posted with tag `ct-mirror` and title `ORCH (orchestrator)`
- **WHEN** the stream is read
- **THEN** the message carries both
