import base64
import json
import os
import shutil
import signal
import subprocess
import sys
import time

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CT = os.path.join(ROOT, "bin", "ct")
INST = "1700000000000-aaaa"


def run_cli(args, env, cwd=None, ct_path=CT):
    e = dict(os.environ)
    e.update(env)
    return subprocess.run([sys.executable, ct_path] + args, env=e, cwd=cwd,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                          universal_newlines=True, timeout=60)


def setup(world, ct):
    orch = world.node(ct.Orch, "ORCH")
    op = world.node(ct.Op, "OP")
    world.feed(orch, world.hello("W1", INST))
    return orch, op


def result(world, ct, orch, oid, verdict="OK"):
    a = orch.store.read()["attempts"][oid]
    world.feed(orch, ct.make_frame(world.key, "W1", "ORCH", "ACK",
                                   {"oid": oid, "inst": INST, "gen": a["gen"]}))
    world.feed(orch, ct.make_frame(world.key, "W1", "ORCH", "RESULT",
                                   {"oid": oid, "inst": INST, "verdict": verdict}))


def wait_exit(orch):
    orch.proc.wait(timeout=10)


def alive(pgid):
    try:
        os.killpg(pgid, 0)
        return True
    except ProcessLookupError:
        return False


@pytest.fixture
def reaper():
    procs = []
    yield procs
    for p in procs:
        try:
            os.killpg(p.pid, signal.SIGKILL)
        except (ProcessLookupError, PermissionError):
            pass
        try:
            p.wait(timeout=5)
        except Exception:
            pass


def stop(orch):
    """Kill and reap a turn a test left running."""
    p = getattr(orch, "proc", None)
    if p is not None:
        try:
            os.killpg(p.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        p.wait(timeout=5)
        orch.proc = None


# ---- 1. daemon core -----------------------------------------------------------
def test_events_route_to_wake_or_log(world, ct):
    orch, _ = setup(world, ct)
    with orch.store.txn() as st:
        orch.emit(st, "stale_control", id="x")
        orch.emit(st, "RESULT", oid="A")
    orch.route_events()
    st = orch.store.read()
    assert "RESULT" in [e["event"] for e in st["pending_wake"]]
    assert all(e["event"] != "stale_control" for e in st["pending_wake"])
    assert st["events"] == []
    log = open(os.path.join(orch.home, "events.log")).read()
    assert "stale_control" in log and "RESULT" not in log


def test_status_is_answered_without_starting_the_model(world, ct, tmp_path):
    orch, op = setup(world, ct)
    with orch.store.txn() as st:
        st["events"] = []
    marker = tmp_path / "ran"
    r = op.say("!status", wait=0)
    orch.run_orch("touch %s" % marker, max_loops=2, lease_ttl=0)
    op.poll(1)
    assert op.store.read()["says"][r["id"]]["state"] == "ORCH_CONFIRMED"
    assert not marker.exists()
    assert orch.store.read()["orch_turn"] is None


def test_hello_gets_join_ack_while_no_turn_runs(world, ct):
    orch = world.node(ct.Orch, "ORCH")
    w = world.node(ct.Worker, "W1")
    w.tick()
    orch.run_orch("true", wake_on=("RESULT",), max_loops=2, lease_ttl=0)
    assert world.relay.count("JOIN_ACK") == 1
    assert orch.store.read()["orch_turn"] is None


def test_second_daemon_on_same_home_exits_nonzero(world, ct):
    orch, _ = setup(world, ct)
    other = ct.Orch("ORCH", orch.home, orch.t)
    with orch.single_instance():
        with pytest.raises(ct.CtError):
            other.run_orch("true", max_loops=1, lease_ttl=0)
        r = run_cli(["run-orch", "--cmd", "true"], {"CT_HOME": orch.home})
        assert r.returncode == 6 and "already runs" in r.stderr


# ---- 2. turns -----------------------------------------------------------------
def test_one_turn_lists_every_pending_event_with_env(world, ct, tmp_path):
    orch, op = setup(world, ct)
    orch.create_order("W1", "VERIFY", "a", oid="A")
    op.say("hello", wait=0)
    result(world, ct, orch, "A")
    orch.poll(1)                                     # CHAT arrives
    seen = tmp_path / "seen"
    orch.orch_cycle("env > %s" % seen)
    wait_exit(orch)
    turn = orch.store.read()
    kinds = sorted(e["event"] for e in json.loads(
        [x for x in seen.read_text().splitlines()
         if x.startswith("CT_EVENTS_JSON=")][0].split("=", 1)[1]))
    assert kinds == ["CHAT", "RESULT", "WORKER_JOINED"]
    env = dict(x.split("=", 1) for x in seen.read_text().splitlines()
               if x.startswith("CT_") and "=" in x)
    assert env["CT_HOME"] == orch.home and env["CT_NAME"] == "ORCH"
    assert env["CT_HALT_EPOCH"] == "0" and os.path.isabs(env["CT_BIN"])
    assert "DAEMON MODE" in seen.read_text() and "CT_PROMPT=" in seen.read_text()
    outs = os.listdir(os.path.join(orch.home, "runs"))
    assert len(outs) == 1 and outs[0].startswith("orch-") and outs[0].endswith(".out")
    assert turn["pending_wake"] == []


def test_event_during_turn_waits_for_next_turn(world, ct, tmp_path):
    orch, _ = setup(world, ct)
    orch.create_order("W1", "VERIFY", "a", oid="A")
    orch.orch_cycle("sleep 30")
    first = orch.store.read()["orch_turn"]
    assert first and first["pgid"] and alive(first["pgid"])
    try:
        world.feed(orch, world.hello("W2", "1700000000001-bbbb"))   # relay still served
        orch.flush()
        assert world.relay.count("JOIN_ACK", "W2") == 1
        result(world, ct, orch, "A")
        orch.orch_cycle("sleep 30")
        st = orch.store.read()
        assert st["orch_turn"]["pgid"] == first["pgid"]             # no second turn
        assert [e["event"] for e in st["pending_wake"]].count("RESULT") == 1
        os.killpg(first["pgid"], signal.SIGKILL)
        wait_exit(orch)
        orch.orch_cycle("sleep 30")                                  # reaps, then starts
        orch.orch_cycle("sleep 30")
        nxt = orch.store.read()["orch_turn"]
        assert nxt["pgid"] != first["pgid"]
        assert "RESULT" in [e["event"] for e in nxt["events"]]
    finally:
        stop(orch)


def test_halt_kills_turn_and_no_turn_until_resume(world, ct, tmp_path):
    orch, op = setup(world, ct)
    op.say("hello", wait=0)
    orch.poll(1)
    orch.orch_cycle("sleep 30")
    pgid = orch.store.read()["orch_turn"]["pgid"]
    assert alive(pgid)
    try:
        h = op.say("!halt", wait=0)
        orch.poll(1)
        orch.orch_cycle("sleep 30")
        st = orch.store.read()
        assert not alive(pgid) and st["orch_turn"] is None and st["paused"]
        assert "CHAT" in [e["event"] for e in st["pending_wake"]]    # kept
        op.poll(1)
        assert op.store.read()["says"][h["id"]]["state"] == "ORCH_CONFIRMED"
        orch.orch_cycle("sleep 30")
        assert orch.store.read()["orch_turn"] is None               # paused
        op.say("!resume", wait=0)
        orch.poll(1)
        orch.orch_cycle("sleep 30")
        st = orch.store.read()
        assert st["orch_turn"] and "CHAT" in [e["event"] for e in st["orch_turn"]["events"]]
    finally:
        stop(orch)


def test_hung_turn_is_killed_after_timeout_and_relay_still_served(world, ct, clock):
    orch, _ = setup(world, ct)
    orch.orch_cycle("sleep 60", turn_timeout=300)
    pgid = orch.store.read()["orch_turn"]["pgid"]
    try:
        clock.advance(200)
        orch.orch_cycle("sleep 60", turn_timeout=300)
        assert orch.store.read()["orch_turn"]["pgid"] == pgid       # not yet
        clock.advance(200)
        orch.orch_cycle("sleep 60", turn_timeout=300)
        assert not alive(pgid)
        log = open(os.path.join(orch.home, "events.log")).read()
        assert '"reason": "timeout"' in log
        world.feed(orch, world.hello("W2", "1700000000001-bbbb", ts=int(clock.t)))
        orch.flush()
        assert world.relay.count("JOIN_ACK", "W2") == 1
    finally:
        stop(orch)


def test_restart_kills_leftover_turn_and_redelivers(world, ct, tmp_path, reaper):
    orch, _ = setup(world, ct)
    child = subprocess.Popen(["sleep", "60"], start_new_session=True)
    reaper.append(child)
    with orch.store.txn() as st:
        st["events"] = []
        st["orch_turn"] = {"pgid": child.pid, "epoch": 0, "started": 1, "out": "x",
                           "events": [{"event": "RESULT", "oid": "A", "ts": 1}]}
    seen = tmp_path / "seen"
    orch.run_orch("printf '%%s' \"$CT_EVENTS_JSON\" > %s" % seen, max_loops=1, lease_ttl=0)
    assert child.wait(timeout=5) == -signal.SIGKILL
    wait_exit(orch)
    evs = json.loads(seen.read_text())
    assert [(e["event"], e.get("redelivered")) for e in evs] == [("RESULT", True)]


def test_stalled_order_alerts_once_and_wakes_model(world, ct, clock, tmp_path):
    orch, _ = setup(world, ct)
    with orch.store.txn() as st:
        st["events"] = []
    orch.create_order("W1", "VERIFY", "a", oid="A")
    clock.advance(700)
    seen = tmp_path / "seen"
    orch.orch_cycle("printf '%%s' \"$CT_EVENTS_JSON\" > %s" % seen)
    wait_exit(orch)
    assert world.relay.count("ALERT") == 1
    assert [e["event"] for e in json.loads(seen.read_text())] == ["STALLED"]
    orch.orch_cycle("true")
    assert world.relay.count("ALERT") == 1


# ---- 3. multi-user ------------------------------------------------------------
def test_runtime_dir_per_uid_and_per_fleet(world, ct, tmp_path, monkeypatch):
    monkeypatch.delenv("CT_HOME", raising=False)
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path / "xdg"))
    fleet = ct.fleet_id(world.cfg["server"], world.cfg["topic"])
    monkeypatch.setattr(ct.os, "getuid", lambda: 1000)
    a = ct.home_for("W1", fleet)
    monkeypatch.setattr(ct.os, "getuid", lambda: 1001)
    b = ct.home_for("W1", fleet)
    assert a != b and a.endswith("/ct-1000/%s/W1" % fleet)
    other = ct.fleet_id(world.cfg["server"], "othertopic")
    assert len(fleet) == 12 and other != fleet


def test_join_two_fleets_one_user(relay, tmp_path):
    env = {"XDG_RUNTIME_DIR": str(tmp_path / "xdg")}
    env.pop("CT_HOME", None)
    base = dict(os.environ)
    base.pop("CT_HOME", None)
    homes = []
    for _ in range(2):
        tok = run_cli(["mint", "--server", relay.url], env).stdout.strip()
        r = run_cli(["join", "--name", "ORCH", "--token", tok],
                    dict(env, CT_HOME=""))
        assert r.returncode == 0, r.stderr
        homes.append(json.loads(r.stdout)["home"])
    assert homes[0] != homes[1]
    for h in homes:
        for d in (h, os.path.dirname(h), os.path.dirname(os.path.dirname(h))):
            assert os.stat(d).st_mode & 0o777 == 0o700
        assert h.startswith(os.environ["XDG_STATE_HOME"] + "/ct-%d/" % os.getuid())
    r = run_cli(["orch-status"], dict(env, CT_HOME=""))
    assert r.returncode == 6 and "several fleets" in r.stderr


def test_single_fleet_found_without_ct_home(relay, tmp_path):
    env = {"XDG_RUNTIME_DIR": str(tmp_path / "xdg"), "CT_HOME": ""}
    tok = run_cli(["mint", "--server", relay.url], env).stdout.strip()
    assert run_cli(["join", "--name", "ORCH", "--token", tok], env).returncode == 0
    r = run_cli(["orch-status"], env)
    assert r.returncode == 0, r.stderr


def test_legacy_directory_is_used_when_no_new_one(ct, tmp_path, monkeypatch):
    name = "LG%s" % os.urandom(3).hex().upper()
    legacy = "/tmp/ct-%s" % name
    monkeypatch.delenv("CT_HOME", raising=False)
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path / "xdg"))
    try:
        ct.ensure_home(legacy)
        assert ct.home_for(name) == legacy
        new = ct.home_for(name, "abcdef012345")
        ct.ensure_home(os.path.dirname(os.path.dirname(new)))
        ct.ensure_home(os.path.dirname(new))
        ct.ensure_home(new)
        assert ct.home_for(name) == new                # new style wins
    finally:
        shutil.rmtree(legacy, ignore_errors=True)


def test_bearer_header_lives_in_runtime_dir(ct, tmp_path):
    home = tmp_path / "h"
    ct.ensure_home(str(home))
    ct.Transport("http://x", "t", "secret", str(home))
    assert os.path.exists(str(home / "bearer.hdr"))
    with pytest.raises(ct.CtError):
        ct.Transport("http://x", "t", "secret")


def test_readonly_install_writes_nothing_next_to_ct(relay, tmp_path):
    ro = tmp_path / "opt"
    ro.mkdir()
    ctp = str(ro / "ct")
    shutil.copy(CT, ctp)
    os.chmod(ctp, 0o555)
    os.chmod(str(ro), 0o555)
    env = {"XDG_RUNTIME_DIR": str(tmp_path / "xdg"), "CT_HOME": "",
           "CT_BEARER": "sekret"}
    try:
        tok = run_cli(["mint", "--server", relay.url], env, ct_path=ctp).stdout.strip()
        for name in ("OP", "ORCH"):
            r = run_cli(["join", "--name", name, "--token", tok], env, ct_path=ctp)
            assert r.returncode == 0, r.stderr
        for args in (["say", "--wait", "0", "hello"], ["--version"], ["orch-status"],
                     ["role", "orch"], ["watch"]):
            r = run_cli(args, env, ct_path=ctp, cwd=str(tmp_path))
            assert r.returncode in (0, 10), (args, r.stderr)
        assert sorted(os.listdir(str(ro))) == ["ct"]
        assert sorted(os.listdir(str(tmp_path))) == ["opt", "xdg"]
        found = [f for _, _, fs in os.walk(str(tmp_path / "xdg")) for f in fs]
        assert "bearer.hdr" in found
    finally:
        os.chmod(str(ro), 0o755)


def test_version_prints_protocol_and_release(ct):
    r = run_cli(["--version"], {})
    assert r.returncode == 0 and "CT1" in r.stdout and ct.RELEASE in r.stdout


def test_ct_bin_is_absolute_and_reaches_worker_children(world, ct, tmp_path):
    assert os.path.isabs(ct.CT_BIN) and os.path.exists(ct.CT_BIN)
    orch = world.node(ct.Orch, "ORCH")
    w = world.join_worker(orch)
    orch.create_order("W1", "VERIFY", "x")
    world.cycle(w)
    w.run_worker('echo "$CT_BIN" > %s/bin; echo VERDICT=OK' % tmp_path, max_loops=1)
    w.proc.wait(timeout=10)
    assert (tmp_path / "bin").read_text().strip() == ct.CT_BIN


def fake_gh(tmp_path, payload):
    d = tmp_path / "fakebin"
    d.mkdir()
    (d / "payload").write_text(payload)
    g = d / "gh"
    g.write_text("#!/bin/sh\ncat %s/payload\n" % d)
    g.chmod(0o755)
    return str(d)


def test_install_line_renames_only_a_complete_download(ct, tmp_path):
    assert "mv -f" in ct.FETCH_CT and "ct.tmp." in ct.FETCH_CT
    assert "mv -f" in run_cli(["prompt", "--name", "X1", "--token", "T"], {}).stdout
    good = tmp_path / "good"
    good.mkdir()
    b64 = base64.b64encode(open(CT, "rb").read()).decode()
    env = dict(os.environ, PATH=fake_gh(good, b64) + ":" + os.environ["PATH"])
    subprocess.run(["/bin/sh", "-c", ct.FETCH_CT], cwd=str(good), env=env, check=True)
    assert open(str(good / "ct"), "rb").read() == open(CT, "rb").read()
    assert os.access(str(good / "ct"), os.X_OK)
    assert [f for f in os.listdir(str(good)) if f != "fakebin"] == ["ct"]
    bad = tmp_path / "bad"
    bad.mkdir()
    env = dict(os.environ, PATH=fake_gh(bad, "") + ":" + os.environ["PATH"])
    p = subprocess.run(["/bin/sh", "-c", ct.FETCH_CT], cwd=str(bad), env=env)
    assert p.returncode != 0 and "ct" not in os.listdir(str(bad))


# ---- 4. CLI -------------------------------------------------------------------
def test_run_orch_arguments_and_preset(world, ct, monkeypatch):
    orch = world.node(ct.Orch, "ORCH")
    monkeypatch.setenv("CT_HOME", orch.home)
    got = []
    monkeypatch.setattr(ct.Orch, "run_orch", lambda self, *a, **k: got.append(a) or 0)
    assert ct.main(["run-orch", "--agent", "claude"]) == 0
    assert got[-1] == (ct.AGENTS["claude"], ct.WAKE_ON, 300, 600, 1800)
    assert ct.main(["run-orch", "--cmd", "x", "--wake-on", "RESULT,ERROR",
                    "--turn-timeout", "9", "--ack-after", "5",
                    "--result-after", "7"]) == 0
    assert got[-1] == ("x", ("RESULT", "ERROR"), 9, 5, 7)
    with pytest.raises(SystemExit):
        ct.main(["run-orch"])
    with pytest.raises(SystemExit):
        ct.main(["run-orch", "--cmd", "x", "--agent", "claude"])
    assert ct.main(["run-orch", "--cmd", "x", "--wake-on", ","]) == 6


def test_role_text_describes_daemon_mode(ct):
    r = run_cli(["role", "orch"], {}).stdout
    assert "run-orch" in r and "CT_EVENTS_JSON" in r and "LEASE_HELD" in r
