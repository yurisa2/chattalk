import base64
import json
import os
import re

import pytest

from test_cli_contract import run_cli

B64 = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_"


def test_ct2_round_trip_and_format(ct):
    tok = ct.mint_token("https://relay.example")
    assert re.match(r"^ct2_[A-Za-z0-9_-]+[a-z2-7]{8}$", tok)
    assert ct.token_check(tok[4:-8]) == tok[-8:]
    cfg = ct.decode_token(tok)
    assert cfg["server"] == "https://relay.example" and len(cfg["topic"]) == 24


def test_every_single_char_change_is_refused(ct):
    tok = ct.mint_token("https://relay.example")
    for i in range(4, len(tok)):
        for c in B64 + "234567":
            if c == tok[i]:
                continue
            bad = tok[:i] + c + tok[i + 1:]
            with pytest.raises(ct.TokenDamaged):
                ct.decode_token(bad)
    for bad in (tok[:-1], tok + "a", tok[:4] + tok[5:]):
        with pytest.raises(ct.TokenDamaged):
            ct.decode_token(bad)


def test_ct1_round_trip_unchanged(ct):
    t1 = ct.mint_token("https://relay.example", fmt="ct1")
    t2 = ct.mint_token("https://relay.example")
    assert t1.startswith("ct1_") and not t2[:-8].startswith("ct1_")
    assert ct.decode_token(t1)["server"] == "https://relay.example"
    with pytest.raises(ct.CtError):
        ct.decode_token("ct1_!!!")


def test_damaged_token_exits_6_and_writes_no_state(relay, tmp_path):
    tok = run_cli(["mint", "--server", relay.url]).stdout.strip()
    bad = tok[:30] + ("A" if tok[30] != "A" else "B") + tok[31:]
    home = tmp_path / "w1"
    r = run_cli(["join", "--name", "W1", "--token", bad], {"CT_HOME": str(home)})
    assert r.returncode == 6
    assert r.stderr.strip() == "TOKEN_DAMAGED: copy the token again"
    assert not home.exists()


def test_ct1_join_warns_once_and_works(relay, tmp_path):
    tok = run_cli(["mint", "--server", relay.url, "--format", "ct1"]).stdout.strip()
    assert tok.startswith("ct1_")
    r = run_cli(["join", "--name", "W1", "--token", tok], {"CT_HOME": str(tmp_path / "a")})
    assert r.returncode == 0 and r.stderr.count("ct1_ token has no check") == 1
    ok = run_cli(["mint", "--server", relay.url]).stdout.strip()
    r = run_cli(["join", "--name", "W1", "--token", ok], {"CT_HOME": str(tmp_path / "b")})
    assert r.returncode == 0 and "no check" not in r.stderr


def test_token_sources(relay, tmp_path):
    tok = run_cli(["mint", "--server", relay.url]).stdout.strip()
    f = tmp_path / ".ct-token"
    f.write_text("  %s \n" % tok)
    h = lambda n: {"CT_HOME": str(tmp_path / n)}      # noqa: E731
    r = run_cli(["join", "--name", "W1", "--token-file", str(f)], h("a"))
    assert r.returncode == 0
    env = h("b")
    env["CT_TOKEN"] = tok + "\n"
    assert run_cli(["join", "--name", "W1"], env).returncode == 0
    r = run_cli(["join", "--name", "W1", "--token", tok, "--token-file", str(f)], h("c"))
    assert r.returncode == 64
    assert run_cli(["join", "--name", "W1"], dict(h("d"), CT_TOKEN="")).returncode in (6, 64)
    r = run_cli(["join", "--name", "W1", "--token-file", str(tmp_path / "none")], h("e"))
    assert r.returncode == 6 and "cannot read token file" in r.stderr


def test_gitignore_has_ct_token():
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    assert ".ct-token" in open(os.path.join(root, ".gitignore")).read().split()


def test_fleet_id_everywhere_and_differs_for_damaged_ct1(relay, tmp_path, ct):
    tok = run_cli(["mint", "--server", relay.url]).stdout.strip()
    cfg = ct.decode_token(tok)
    fleet = ct.fleet_id(cfg["server"], cfg["topic"])
    w, o = {"CT_HOME": str(tmp_path / "w")}, {"CT_HOME": str(tmp_path / "o")}
    r = run_cli(["join", "--name", "W1", "--token", tok], w)
    assert json.loads(r.stdout)["fleet"] == fleet
    assert "joined fleet %s" % fleet in r.stderr
    assert json.loads(run_cli(["join", "--name", "ORCH", "--token", tok], o).stdout)[
        "fleet"] == fleet
    n = run_cli(["next", "--name", "W1", "--timeout", "1"], w)
    assert json.loads(n.stdout.splitlines()[0])["fleet"] == fleet
    s = run_cli(["orch-status"], o)
    assert json.loads(s.stdout.splitlines()[0])["fleet"] == fleet
    # a damaged ct1_ topic lands in another fleet
    t1 = ct.mint_token(relay.url, fmt="ct1")
    c1 = ct.decode_token(t1)
    raw = t1[4:]
    d = json.loads(base64.urlsafe_b64decode(raw + "=" * (-len(raw) % 4)))
    d["t"] = d["t"][:-1] + ("a" if d["t"][-1] != "a" else "b")
    dam = "ct1_" + base64.urlsafe_b64encode(
        json.dumps(d, sort_keys=True).encode()).decode().rstrip("=")
    assert ct.fleet_id(c1["server"], c1["topic"]) != ct.fleet_id(
        c1["server"], ct.decode_token(dam)["topic"])


def failed_worker(world, ct, clock):
    w = world.node(ct.Worker, "W1")
    clock.advance(ct.JOIN_GIVE_UP + 1)
    w.tick()
    return w


def test_join_failed_hint_on_empty_topic(world, ct, clock):
    w = failed_worker(world, ct, clock)
    code, d = w.next_order(0, False, False)
    assert code == 5 and d["state"] == "JOIN_FAILED"
    assert d["fleet"] == ct.fleet_id(world.cfg["server"], world.cfg["topic"])
    assert d["relay"] == world.cfg["server"]
    assert d["topic_tail"] == world.cfg["topic"][-4:]
    assert d["hint"] == "no ORCH seen on this fleet: check the token"


def test_join_failed_no_hint_when_lease_seen(world, ct, clock):
    orch = world.node(ct.Orch, "ORCH")
    w = world.node(ct.Worker, "W1")
    world.feed(w, orch.lease_frame(orch.store.read()))
    assert w.store.read()["orch_seen"] is True
    clock.advance(ct.JOIN_GIVE_UP + 1)
    w.tick()
    code, d = w.next_order(0, False, False)
    assert code == 5 and d["fleet"] and "hint" not in d


def test_prompt_token_file_and_fleet(relay, ct, tmp_path):
    tok = run_cli(["mint", "--server", relay.url]).stdout.strip()
    f = tmp_path / "fleet.tok"
    f.write_text(tok + "\n")
    cfg = ct.decode_token(tok)
    fleet = ct.fleet_id(cfg["server"], cfg["topic"])
    r = run_cli(["prompt", "--name", "BIGPICKLE", "--token-file", str(f)])
    assert r.returncode == 0
    assert "printf '%%s' '%s' > .ct-token" % tok in r.stdout
    assert "./ct join --name BIGPICKLE --token-file .ct-token" in r.stdout
    assert "Expected fleet %s" % fleet in r.stdout
    plain = run_cli(["prompt", "--name", "X", "--token", tok]).stdout
    assert "--token %s" % tok in plain and "Expected fleet %s" % fleet in plain
    assert ".ct-token" not in plain
    bad = run_cli(["prompt", "--name", "X", "--token", tok[:-1] + ("a" if tok[-1] != "a" else "b")])
    assert bad.returncode == 6 and "TOKEN_DAMAGED" in bad.stderr
    both = run_cli(["prompt", "--name", "X", "--token", tok, "--token-file", str(f)])
    assert both.returncode == 64
