import os
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CT = os.path.join(ROOT, "bin", "ct")


def test_run_worker_passes_prompt_to_any_agent_command(world, ct, tmp_path):
    orch = world.node(ct.Orch, "ORCH")
    w = world.join_worker(orch)
    oid = orch.create_order("W1", "VERIFY", "count the files")
    world.cycle(w)
    # any CLI works: it reads $CT_PROMPT and prints a VERDICT line last
    fake = tmp_path / "agent.sh"
    fake.write_text('#!/bin/sh\necho "$CT_PROMPT" > %s/seen\n'
                    'echo working\necho "VERDICT=MERGE LINK=http://x/1"\n' % tmp_path)
    fake.chmod(0o755)
    w.run_worker(str(fake), max_loops=1)
    for _ in range(50):
        w.check_child()
        if w.proc is None:
            break
        time.sleep(0.1)
    seen = (tmp_path / "seen").read_text()
    assert "Task: VERIFY" in seen and "count the files" in seen and oid in seen
    assert world.relay.count("RESULT", "verdict=MERGE") == 1


def test_presets_cover_known_agents(ct):
    assert set(ct.AGENTS) >= {"claude", "codex", "opencode"}
    for cmd in ct.AGENTS.values():
        assert "$CT_PROMPT" in cmd


def run(*args):
    return subprocess.run([sys.executable, CT] + list(args), stdout=subprocess.PIPE,
                          universal_newlines=True, timeout=30).stdout


def test_role_and_prompt_need_no_md_files():
    assert "ct done" in run("role", "worker")
    assert "ct orch-order" in run("role", "orch")
    p = run("prompt", "--name", "X1", "--token", "T", "--runner", "myagent --flag")
    assert "run-worker --name X1 --cmd 'myagent --flag'" in p
    p = run("prompt", "--name", "X1", "--token", "T")
    assert "./ct join --name X1 --token T" in p and "ct done" in p
