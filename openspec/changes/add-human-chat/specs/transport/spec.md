## ADDED Requirements

### Requirement: Readable publishes
The transport SHALL be able to publish a plain-text line with a title and tags, skipping base64
mode for that line. Titles MUST be a handle only (no header injection). A 403 or other 4xx on a
readable publish MUST be reported to the caller and MUST NOT be retried as base64.

#### Scenario: Firewall refuses a reply
- **GIVEN** the relay firewall returns 403 for a reply text
- **WHEN** ORCH publishes it
- **THEN** `ct orch-reply --human` exits non-zero with the HTTP code and nothing is retried
