# Contributing

- `bin/ct` stays a single file: Python 3.9+ standard library plus `curl`. No pip
  dependencies at runtime.
- Tests use `pytest` and a local mock relay (`tests/mock_relay.py`); no network.

```bash
python -m pip install pytest
python -m pytest -q
```

- Every behavior change needs a test. A bug fix needs a test that fails without it.
- Keep the wire format (`CT1|...`) backward compatible inside v1.x.
- Never commit tokens, keys or a `.bearer` file.

## Planning with OpenSpec

Work is planned in [OpenSpec](https://github.com/Fission-AI/OpenSpec) before code.

- `openspec/specs/` holds how `ct` behaves today, one folder per capability.
- `openspec/changes/<name>/` holds one planned change: `proposal.md` (why),
  `specs/` (behavior delta), `design.md` (how), `tasks.md` (steps).
- Flow: propose -> review -> apply (tick tasks, commit per task group) -> archive
  (merges the delta into `openspec/specs/`).

```bash
npx -y @fission-ai/openspec@2.3.0 list            # open changes and task counts
npx -y @fission-ai/openspec@2.3.0 validate --all  # also runs in CI
```

Agents get the workflow as skills in `.agents/skills/` (also linked for Claude Code and
Kiro): `/openspec-propose`, `/openspec-apply-change`, `/openspec-archive-change`.
