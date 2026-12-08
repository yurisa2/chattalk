import argparse
import json
import os
import re
import subprocess
import sys

CT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                  "bin", "ct")
ROOT = os.path.dirname(os.path.dirname(CT))


def run_cli(args, env=None):
    e = dict(os.environ)
    e.update(env or {})
    return subprocess.run([sys.executable, CT] + args, env=e,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                          universal_newlines=True, timeout=60)


def read(*parts):
    with open(os.path.join(ROOT, *parts), encoding="utf-8") as f:
        return f.read()


# ---- exit codes -----------------------------------------------------------------
def test_exit_code_table_is_unique_and_complete(ct):
    codes = [c for c, _, _ in ct.EXIT_CODES]
    names = [n for _, n, _ in ct.EXIT_CODES]
    assert len(set(codes)) == len(codes) and len(set(names)) == len(names)
    assert codes == [0, 1, 2, 3, 4, 5, 6, 7, 8, 10, 11, 12, 64, 70, 75]


def test_usage_errors_exit_64_not_2(tmp_path):
    for args in (["mint", "--poll", "--stream"], ["nosuchcommand"], [],
                 ["next"], ["orch-reply", "text"]):
        r = run_cli(args, {"CT_HOME": str(tmp_path / "none")})
        assert r.returncode == 64, (args, r.returncode, r.stderr)
    assert run_cli(["--help"]).returncode == 0
    assert run_cli(["--version"]).returncode == 0


def test_commands_before_join_say_not_joined(tmp_path):
    env = {"CT_HOME": str(tmp_path / "never-joined")}
    for args in (["next", "--name", "W1", "--timeout", "0"],
                 ["done", "--name", "W1"], ["error", "--name", "W1"],
                 ["flush", "--name", "W1"], ["say", "--wait", "0", "hi"],
                 ["orch-status"], ["orch-next", "--timeout", "0"],
                 ["reply", "--name", "W1", "hi"], ["reply", "--name", "ORCH", "hi"]):
        r = run_cli(args, env)
        assert r.returncode == 6, (args, r.stderr)
        assert r.stderr.startswith("NOT_JOINED:") and "ct join" in r.stderr
        assert "Traceback" not in r.stderr


def join(relay, tmp_path, *names):
    tok = run_cli(["mint", "--server", relay.url]).stdout.strip()
    homes = {}
    for n in names:
        homes[n] = {"CT_HOME": str(tmp_path / n)}
        assert run_cli(["join", "--name", n, "--token", tok], homes[n]).returncode == 0
    return homes


def test_done_without_an_open_order_exits_8(relay, tmp_path):
    h = join(relay, tmp_path, "W1")
    r = run_cli(["done", "--name", "W1"], h["W1"])
    assert r.returncode == 8 and r.stderr.startswith("NO_ACTIVE")
    assert run_cli(["error", "--name", "W1"], h["W1"]).returncode == 8


def test_pending_publish_exits_1(ct, relay, tmp_path):
    h = join(relay, tmp_path, "W1", "ORCH")
    w = ct.Worker("W1", h["W1"]["CT_HOME"])
    with w.store.txn() as st:                 # an order the worker is working on
        st["active"] = {"order": {"oid": "A", "task": "T", "focus": "",
                                  "halt_epoch": 0}, "h": "HANDED_OFF"}
        st["state"] = "ACTIVE"
        st["gen"] = 1
    relay.faults.append({"kind": "500", "match": "|RESULT|"})
    r = run_cli(["done", "--name", "W1"], h["W1"])
    assert r.returncode == 1 and json.loads(r.stdout.splitlines()[0])["pending"] is True


def test_a_bug_exits_70_with_one_line(tmp_path):
    home = tmp_path / "W1"
    r = run_cli(["mint"])
    tok = r.stdout.strip()
    assert run_cli(["join", "--name", "W1", "--token", tok],
                   {"CT_HOME": str(home)}).returncode == 0
    (home / "worker_state.json").write_text("{not json")
    r = run_cli(["next", "--name", "W1", "--timeout", "0"], {"CT_HOME": str(home)})
    assert r.returncode == 70 and r.stderr.startswith("CRASH: ")
    assert "Traceback" not in r.stderr and len(r.stderr.splitlines()) == 1


def test_quota_still_exits_75(ct):
    assert ct.EXIT["QUOTA"] == 75 and ct.EXIT["CRASH"] == 70


def test_exit_7_for_a_human_line_through_the_cli(relay, tmp_path):
    h = join(relay, tmp_path, "W1")
    relay.post_human("@W1 hello there")
    r = run_cli(["next", "--name", "W1", "--timeout", "3"], h["W1"])
    assert r.returncode == 7, r.stderr
    d = json.loads(r.stdout.splitlines()[0])
    assert d["kind"] == "human" and d["text"] == "hello there"


# ---- reply command ----------------------------------------------------------------
def test_reply_has_one_shape_for_worker_and_orch(relay, tmp_path):
    h = join(relay, tmp_path, "CODEX", "ORCH")
    assert run_cli(["reply", "--name", "CODEX", "all", "good"], h["CODEX"]).returncode == 0
    assert run_cli(["reply", "--name", "ORCH", "ok"], h["ORCH"]).returncode == 0
    assert run_cli(["orch-reply", "--human", "alias", "works"], h["ORCH"]).returncode == 0
    assert relay.plain() == [
        ("all good", "CODEX (worker)", ["ct-mirror"]),
        ("ok", "ORCH (orchestrator)", ["ct-mirror"]),
        ("alias works", "ORCH (orchestrator)", ["ct-mirror"])]


def test_reply_403_exits_6_with_the_http_code(relay, tmp_path):
    h = join(relay, tmp_path, "ORCH")
    relay.faults.append({"kind": "403"})
    r = run_cli(["reply", "--name", "ORCH", "x"], h["ORCH"])
    assert r.returncode == 6 and "403" in r.stderr
    assert len(relay.post_headers) == 1


def test_reply_for_standby_orch_is_refused(relay, tmp_path, ct):
    h = join(relay, tmp_path, "ORCH")
    o = ct.Orch("ORCH", h["ORCH"]["CT_HOME"])
    with o.store.txn() as st:
        st["lease_role"] = "standby"
    r = run_cli(["reply", "--name", "ORCH", "x"], h["ORCH"])
    assert r.returncode == 6 and "LEASE_HELD" in r.stderr


# ---- banner and help --------------------------------------------------------------
def test_banner_shows_the_release_not_v1_0(ct):
    out = run_cli(["--help"]).stdout
    assert "release %s" % ct.RELEASE in out and "v1.0" not in out
    assert ct.RELEASE == "1.3.0"
    assert "v1.0" not in read("bin", "ct").split('"""')[1]


def all_parsers(p, path=("ct",)):
    for a in p._actions:
        if isinstance(a, argparse._SubParsersAction):
            helps = dict((c.dest, c.help) for c in a._choices_actions)
            for name, sp in a.choices.items():
                assert helps.get(name), "subcommand %s has no help" % name
                yield from all_parsers(sp, path + (name,))
    yield path, p


def test_every_subcommand_and_flag_has_help(ct):
    n = 0
    for path, p in all_parsers(ct.build_parser()):
        for a in p._actions:
            if isinstance(a, (argparse._HelpAction, argparse._SubParsersAction)):
                continue
            n += 1
            assert a.help, "%s: %s has no help" % (" ".join(path), a.dest)
    assert n > 40


# ---- agent text -------------------------------------------------------------------
def test_worker_role_lists_every_exit_code_and_the_result_format(ct):
    for code, name, _ in ct.EXIT_CODES:
        assert re.search(r"^  %d %s:" % (code, name), ct.ROLE_WORKER, re.M)
    assert "ct reply --name <NAME>" in ct.ROLE_WORKER
    assert ct.RESULT_FORMAT in ct.ROLE_WORKER
    assert ct.RESULT_FORMAT in ct.order_prompt("W1", {"task": "T", "focus": "f",
                                                      "oid": "o1"})


def test_orch_role_is_short_lines_and_lists_every_event(ct):
    for ev, _ in ct.EVENTS:
        assert ev in ct.ROLE_ORCH
    assert {"STALLED", "multipart_incomplete", "HUMAN"} <= set(e for e, _ in ct.EVENTS)
    assert "ct reply --name ORCH" in ct.ROLE_ORCH
    assert max(len(x) for x in ct.ROLE_ORCH.splitlines()) <= 100
    assert len(ct.ROLE_ORCH.splitlines()) > 20


def test_every_event_orch_emits_is_in_the_event_list(ct):
    src = read("bin", "ct")
    emitted = set(re.findall(r'self\.emit\(st, "(\w+)"', src))
    assert emitted <= set(e for e, _ in ct.EVENTS)


def test_role_commands_print_the_constants(ct):
    assert run_cli(["role", "worker"]).stdout == ct.ROLE_WORKER + "\n"
    assert run_cli(["role", "orch"]).stdout == ct.ROLE_ORCH + "\n"


def test_prompt_tells_the_agent_about_exit_7(ct):
    out = run_cli(["prompt", "--name", "CODEX", "--token", "T"]).stdout
    assert "exits 7" in out and "./ct reply --name CODEX" in out
    assert ct.RESULT_FORMAT in out


# ---- docs ---------------------------------------------------------------------------
def test_docs_say_release_not_v1_0(ct):
    for f in ("README.md", "SECURITY.md"):
        txt = read(f)
        assert "v1.0" not in txt, f
        assert "CT1 protocol, release %s" % ct.RELEASE in txt, f


def test_readme_section_order():
    heads = re.findall(r"^## (.+)$", read("README.md"), re.M)
    order = ["Install", "Quick start", "Agents", "Relays", "Reference"]
    pos = [heads.index(h) for h in order]
    assert pos == sorted(pos)


def test_kickoff_examples_need_no_checkout():
    txt = read("examples", "kickoff-prompts.md")
    assert "roles/" not in txt and "checked out" not in txt
    assert "./ct role worker" in txt and "./ct role orch" in txt


def test_role_files_list_every_exit_code_and_event(ct):
    w = read("roles", "worker.md")
    for code, name, _ in ct.EXIT_CODES:
        assert "| %d | %s |" % (code, name) in w
    o = read("roles", "orchestrator.md")
    for ev, _ in ct.EVENTS:
        assert "`%s`" % ev in o


def test_security_gives_the_per_user_runtime_path():
    txt = read("SECURITY.md")
    assert "/tmp/ct-<HANDLE>" not in txt and "ct-<uid>/<fleet>/<HANDLE>" in txt
    assert "human line" in txt.lower()
