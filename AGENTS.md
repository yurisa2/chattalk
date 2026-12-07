# Agent guide

- Read `CONTRIBUTING.md` and `openspec/config.yaml` before changing anything.
- Plan non-trivial work as an OpenSpec change (`openspec/changes/<name>/`), then implement
  it task by task. Small fixes may skip the proposal but still need a test.
- `bin/ct` stays one file: Python 3.9+ stdlib and `curl` only.
- Run `python -m pytest -q` before every push. Never commit tokens, keys or `.bearer`.
