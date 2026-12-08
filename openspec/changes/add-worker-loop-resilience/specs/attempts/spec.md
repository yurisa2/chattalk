## ADDED Requirements

### Requirement: Note auto-fit
When `ct done` gets a `--note` that would make the RESULT frame exceed its size limit, it SHALL
cut the note on a character boundary, end it with `…(cut)`, publish, and exit 0. The stdout
JSON and the RESULT body SHALL carry `note_cut` (true), `note_kept` and `note_was` (character
counts). `ct done` MUST NOT fail with `FRAME_TOO_LARGE` because of the note alone.

#### Scenario: Long note
- **WHEN** a worker runs `ct done --verdict OK --note "<3000 characters>"`
- **THEN** the RESULT note ends in `…(cut)`, `note_was` is 3000 and exit is 0

#### Scenario: Multi-byte note
- **WHEN** the note holds 2000 characters of 3-byte text
- **THEN** the cut keeps whole characters and the frame is valid UTF-8

### Requirement: Full note as parts
When a cut happened and the full note fits in 8 parts, `ct done` SHALL also send it to ORCH as a
REPLY in (k/n) parts that name the oid. Otherwise only the cut note SHALL be sent.

#### Scenario: Note fits in parts
- **WHEN** a 3000-character note is cut
- **THEN** ORCH receives the RESULT and a REPLY with 2 or more parts that joins to the full note

### Requirement: Unprinted order is delivered again
`handoff` SHALL record `print_started` before it writes the order to stdout. When `ct next` finds
`LAUNCHING` with `print_started` false, it SHALL print the order again and exit 0. With
`print_started` true and no `HANDED_OFF`, it SHALL exit 3 with
`NEXT: ./ct next --name <NAME> --resume-active`.

#### Scenario: Tool killed after claim
- **GIVEN** a `ct next` killed after the claim and before any output
- **WHEN** the worker runs `ct next` again
- **THEN** the same order is printed and exit is 0, not 3

#### Scenario: Killed during print
- **GIVEN** a kill after `print_started` was set
- **WHEN** the worker runs `ct next` again
- **THEN** exit is 3 and the last line is the `--resume-active` command
