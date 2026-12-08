import json
import os
import subprocess
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CT = os.path.join(ROOT, "bin", "ct")


def test_four_operator_states(world, ct):
    orch = world.node(ct.Orch, "ORCH")
    op = world.node(ct.Op, "OP")
    world.relay.faults.append({"kind": "500", "match": "|CONTROL|"})
    r = op.say("!status", retry_id="H1", wait=0)
    assert r["state"] == "RELAY_REJECTED"
    world.relay.faults.append({"kind": "drop_timeout", "match": "|CONTROL|"})
    r = op.say("!status", retry_id="H1", wait=0)
    assert r["state"] == "DELIVERY_UNKNOWN"
    r = op.say("!status", retry_id="H1", wait=0)          # same id, fresh ts
    assert r["state"] == "RELAY_ACCEPTED"
    world.cycle(orch)
    world.cycle(op)
    st = op.store.read()["says"]["H1"]
    assert st["state"] == "ORCH_CONFIRMED" and "paused=false" in st["reply"]
    assert world.relay.count("REPLY") == 1


def test_accepted_is_sticky_against_later_unknown(world, ct):
    op = world.node(ct.Op, "OP")
    assert op.say("hello there", retry_id="H5", wait=0)["state"] == "RELAY_ACCEPTED"
    world.relay.faults.append({"kind": "drop_timeout", "match": "|CHAT|"})
    assert op.say("hello there", retry_id="H5", wait=0)["state"] == "RELAY_ACCEPTED"


def test_unknown_resolves_to_confirmed_by_correlated_reply(world, ct):
    orch = world.node(ct.Orch, "ORCH")
    op = world.node(ct.Op, "OP")
    world.relay.faults.append({"kind": "timeout", "match": "|CONTROL|"})
    assert op.say("!status", retry_id="H7", wait=0)["state"] == "DELIVERY_UNKNOWN"
    world.cycle(orch)
    world.cycle(op)
    assert op.store.read()["says"]["H7"]["state"] == "ORCH_CONFIRMED"


def test_chat_roundtrip_with_multipart_reply(world, ct):
    orch = world.node(ct.Orch, "ORCH")
    op = world.node(ct.Op, "OP")
    op.say("please summarise", retry_id="H8", wait=0)
    world.cycle(orch)
    ev = orch.store.read()["events"]
    assert ev[0]["event"] == "CHAT" and ev[0]["re"] == "H8"
    big = "r" * 8000
    orch.reply("H8", big)
    assert world.relay.count("REPLY") >= 3
    world.cycle(op)
    s = op.store.read()["says"]["H8"]
    assert s["state"] == "ORCH_CONFIRMED" and s["reply"] == big


def test_429_short_retry_after_uses_same_id_then_succeeds(world, ct, sleeps):
    op = world.node(ct.Op, "OP")
    world.relay.faults.append({"kind": "429", "retry_after": 2, "match": "|CHAT|"})
    r = op.say("hi", retry_id="H3", wait=0)
    assert r["state"] == "RELAY_ACCEPTED" and sleeps == [2]
    ids = [x.split("|")[2] for x in world.relay.lines("CHAT")]
    assert ids == ["H3"]


def test_429_daily_exhaustion_raises_quota(world, ct):
    op = world.node(ct.Op, "OP")
    world.relay.faults.append({"kind": "429", "retry_after": 3600, "match": "|CHAT|"})
    with pytest.raises(ct.QuotaExhausted):
        op.say("hi", retry_id="H4", wait=0)
    assert op.store.read()["says"]["H4"]["state"] == "RELAY_REJECTED"
    world.relay.faults.append({"kind": "429", "match": "|CHAT|"})   # no header
    with pytest.raises(ct.QuotaExhausted):
        op.say("hi", retry_id="H6", wait=0)


def run_cli(args, env):
    e = dict(os.environ)
    e.update(env)
    return subprocess.run([sys.executable, CT] + args, env=e,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                          universal_newlines=True, timeout=60)


def test_cli_end_to_end_and_quota_exit_code(relay, tmp_path):
    tok = run_cli(["mint", "--server", relay.url], {}).stdout.strip()
    assert tok.startswith("ct2_")
    homes = {}
    for name in ("OP", "ORCH", "W1"):
        homes[name] = str(tmp_path / ("ct-" + name))
        r = run_cli(["join", "--name", name, "--token", tok], {"CT_HOME": homes[name]})
        assert r.returncode == 0, r.stderr
        assert os.stat(homes[name]).st_mode & 0o777 == 0o700
        assert os.stat(homes[name] + "/config.json").st_mode & 0o777 == 0o600
    assert os.path.exists(homes["W1"] + "/worker_state.json")
    assert os.path.exists(homes["ORCH"] + "/fleet.json")
    r = run_cli(["say", "--wait", "0", "!status"], {"CT_HOME": homes["OP"]})
    assert r.returncode == 10 and json.loads(r.stdout)["state"] == "RELAY_ACCEPTED"
    relay.faults.append({"kind": "429", "retry_after": 7200, "match": "|CHAT|"})
    r = run_cli(["say", "--wait", "0", "hello"], {"CT_HOME": homes["OP"]})
    assert r.returncode == 75 and "QUOTA_EXHAUSTED" in r.stderr


def test_runtime_dir_checks(ct, tmp_path):
    good = tmp_path / "good"
    ct.ensure_home(str(good))
    assert oct(os.stat(str(good)).st_mode & 0o777) == "0o700"
    loose = tmp_path / "loose"
    loose.mkdir()
    os.chmod(str(loose), 0o755)
    with pytest.raises(ct.CtError):
        ct.check_dir(str(loose))
    link = tmp_path / "link"
    os.symlink(str(good), str(link))
    with pytest.raises(ct.CtError):
        ct.check_dir(str(link))
    cfg = good / "config.json"
    cfg.write_text("{}")
    os.chmod(str(cfg), 0o644)
    with pytest.raises(ct.CtError):
        ct.check_file_private(str(cfg))
    os.chmod(str(cfg), 0o600)
    ct.check_file_private(str(cfg))


def test_default_home_and_override(ct, monkeypatch, tmp_path):
    monkeypatch.delenv("CT_HOME", raising=False)
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))
    assert ct.home_for("W1") == "/tmp/ct-W1"      # nothing joined: legacy path
    monkeypatch.setenv("CT_HOME", "/x/y")
    assert ct.home_for("W1") == "/x/y"


def test_state_writes_use_atomic_replace_with_fsyncs(ct, tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(ct.os, "fsync", lambda fd: calls.append("fsync"))
    real_replace = ct.os.replace
    monkeypatch.setattr(ct.os, "replace",
                        lambda a, b: calls.append("replace") or real_replace(a, b))
    ct.atomic_write(str(tmp_path / "f.json"), b"{}")
    assert calls == ["fsync", "replace", "fsync"]    # fd, replace, dir fd


def test_mint_token_shape(ct):
    d = ct.decode_token(ct.mint_token())
    assert d["server"] == ct.DEFAULT_SERVER and len(d["topic"]) == 24
    assert len(d["key"]) == 64


def test_b64_transport_roundtrip_hides_frame_text(world, ct):
    orch = world.node(ct.Orch, "ORCH")
    op = world.node(ct.Op, "OP")
    orch.t.b64 = op.t.b64 = True
    r = op.say("!status", retry_id="HB", wait=0)
    assert r["state"] == "RELAY_ACCEPTED"
    assert all(m[2].startswith("B64:") and "|" not in m[2] for m in world.relay.msgs)
    world.cycle(orch)
    world.cycle(op)
    assert op.store.read()["says"]["HB"]["state"] == "ORCH_CONFIRMED"


def test_token_carries_bearer_poll_b64(ct):
    d = ct.decode_token(ct.mint_token("https://x", bearer="s3", poll=True, b64=True))
    assert d["bearer"] == "s3" and d["poll"] is True and d["b64"] is True
    assert "bearer" not in ct.decode_token(ct.mint_token("https://x"))


def mint_cfg(ct, args):
    r = run_cli(["mint"] + args, {})
    assert r.returncode == 0, r.stderr
    return ct.decode_token(r.stdout.strip())


def test_mint_default_is_agentntfy_poll_b64(ct):
    d = mint_cfg(ct, [])
    assert d["server"] == "https://www.sa2.com.br/agentntfy"
    assert d["poll"] is True and d["b64"] is True


def test_mint_ntfy_sh_and_unknown_stream_plain(ct):
    for srv in ("https://ntfy.sh", "https://ntfy.sh/", "https://other.example"):
        d = mint_cfg(ct, ["--server", srv])
        assert "poll" not in d and "b64" not in d


def test_mint_overrides_beat_profile(ct):
    d = mint_cfg(ct, ["--no-b64"])
    assert d["poll"] is True and "b64" not in d
    d = mint_cfg(ct, ["--stream"])
    assert "poll" not in d and d["b64"] is True
    d = mint_cfg(ct, ["--server", "https://ntfy.sh", "--poll", "--b64"])
    assert d["poll"] is True and d["b64"] is True


def test_mint_rejects_conflicting_flags():
    assert run_cli(["mint", "--poll", "--stream"], {}).returncode == 64
    assert run_cli(["mint", "--b64", "--no-b64"], {}).returncode == 64


def test_v110_token_still_streams_plain(ct):
    import base64, json
    payload = {"s": "https://ntfy.sh", "t": "a" * 24, "k": "00" * 32}
    tok = "ct1_" + base64.urlsafe_b64encode(json.dumps(payload).encode()).decode().rstrip("=")
    assert ct.decode_token(tok) == {"server": "https://ntfy.sh", "topic": "a" * 24, "key": "00" * 32}
