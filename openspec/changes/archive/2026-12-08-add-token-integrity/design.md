# Design

## Context

Incident 2026-12-08 15:01Z: BIGPICKLE's model retyped the 222-character `ct1_` token in its
`ct join` tool call; characters 192 onward changed. Server, key, poll and b64 decoded the same;
the topic differed, so `home_for` put it in fleet `f9b6844a94c5` instead of `6fcdc80d799d`, and
HELLO went to an empty topic until a re-paste at 15:24Z. Workers paste prompts into the model
chat (owner rule), so long random strings will be retyped by weak or long-context models.

## Decisions

1. **Check at the end.** SHA-256 of the body, first 5 bytes, base32 lowercase = 8 characters.
   A random one-character change is caught with probability 1 - 2^-40. Base32 avoids `-`/`_`
   that models confuse.
2. **New prefix `ct2_`.** Readers tell checked from unchecked tokens without guessing.
   `ct1_` stays valid forever inside 1.x, with a warning on join.
3. **Token file / env.** The model still copies the token once into the save command, but the
   check catches a bad copy at join time, and later joins read the file.
4. **Fleet id.** Already computed for the runtime folder (`fleet_id(server, topic)`); this change
   only prints it. ORCH's `orch-status` prints its own so the two can be compared.
5. **JOIN_FAILED hint.** A worker tracks `orch_seen` (any valid ORCH frame on its topic, incl.
   LEASE). If it never saw one, the failure most likely is a wrong token or no ORCH.

## Risks

- A token damaged in the check part only is refused even though the body is fine: correct
  outcome (copy again).
- Old 1.4 clients reading a `ct2_` token fail with "bad token": the fleet must update `ct`
  before the owner mints `ct2_` tokens; docs and `ct mint --format ct1` cover the transition.
