# wire-format Specification

## Purpose

Defines the CT1 line every party sends and how a receiver proves and decodes it.

## Requirements

### Requirement: Frame layout
A frame SHALL be one line `CT1|<ts>|<id>|<from>|<to>|<type>|<body>|<mac>` with exactly eight
`|`-separated fields. `<type>` MUST be one of HELLO, JOIN_ACK, SUPERSEDE, ORDER, ACK, RESULT,
ERROR, CANCEL, CONTROL, CHAT, REPLY, ALERT, LEASE, STATUS. `<to>` MAY be `*` for a broadcast. A
receiver that does not know a type MUST drop the frame without other effect. HELLO MAY carry a
new body key `hb`; a receiver that does not know it MUST ignore it.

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

#### Scenario: HELLO with hb
- **WHEN** a v1.4 worker sends HELLO with `hb=600` to a v1.3 ORCH
- **THEN** the v1.3 ORCH joins the worker as usual

### Requirement: MAC before decode
`<mac>` SHALL be the first 16 lowercase hex characters of HMAC-SHA256 over the raw UTF-8 bytes
of fields 1-7 joined by `|`. The receiver MUST verify it with `hmac.compare_digest` before
any percent-decoding or body parsing.

#### Scenario: Bad MAC and bad escape
- **GIVEN** a frame whose body has a malformed `%` escape and whose MAC is wrong
- **WHEN** it is parsed
- **THEN** it is rejected as `bad_mac`, not `malformed_percent`

### Requirement: Body encoding
The body SHALL be `key=value` pairs joined by `;`. In values, `%`, `|`, `;`, `=`, CR and LF
MUST be percent-encoded and nothing else is. Duplicate keys and malformed `%` escapes MUST be
rejected.

#### Scenario: Duplicate key
- **WHEN** a correctly signed frame carries `a=1;a=2`
- **THEN** it is rejected as `duplicate_key`

### Requirement: Size limits and multipart
An encoded line SHALL be at most 1,500 bytes, or 3,500 bytes for CHAT, REPLY and ALERT.
Longer CHAT/REPLY/ALERT text SHALL be split into 2 to 8 parts that share `gid=<6hex>` and carry
`part=<k>/<n>`. A receiver MUST buffer parts until all arrive and drop an incomplete set after
60 seconds, reporting `multipart_incomplete`.

#### Scenario: Out-of-order parts
- **GIVEN** a 9,000-character CHAT split into parts
- **WHEN** the parts arrive in reverse order
- **THEN** the receiver rebuilds the exact text once the last part arrives

#### Scenario: Expiry
- **GIVEN** one part of a set arrived at t
- **WHEN** no other part arrives by t+60 s
- **THEN** the buffer is dropped and `multipart_incomplete` is reported
