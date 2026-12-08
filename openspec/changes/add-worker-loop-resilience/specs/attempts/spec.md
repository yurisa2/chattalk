## ADDED Requirements

### Requirement: Note auto-fit
When `ct done` gets a `--note` that would make the RESULT frame exceed its size limit, it SHALL
cut the note to fit, end it with `…(cut)`, publish, and print one stderr line with the original
and kept length. `ct done` MUST NOT fail with `FRAME_TOO_LARGE` because of the note alone.

#### Scenario: Long note
- **WHEN** a worker runs `ct done --verdict OK --note "<3000 characters>"`
- **THEN** the RESULT is published with a cut note ending in `…(cut)` and exit 0
