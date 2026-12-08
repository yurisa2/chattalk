"""Worker liveness: STATUS heartbeat, ping, leave, retire, silent and stuck alerts."""
import json

import pytest

INST = "1700000000000-aaaa"
INST2 = "1700000000001-bbbb"


def mk_orch(world, ct, clock, hb=600, inst=INST, name="W1"):
    clock.t = float(int(clock.t))
    orch = world.node(ct.Orch, "ORCH")
    hello(world, ct, orch, hb, inst, name)
    return orch


def hello(world, ct, orch, hb, inst=INST, name="W1"):
    body = {"inst": inst}
    if hb is not None:
        body["hb"] = hb
    world.feed(orch, ct.make_frame(world.key, name, "ORCH", "HELLO", body))


def status(world, ct, orch, state="idle", inst=INST, name="W1", **kw):
    body = {"state": state, "inst": inst, "gen": 1}
    body.update(kw)
    world.feed(orch, ct.make_frame(world.key, name, "ORCH", "STATUS", body))


def silent(found):
    return [x for x in found if x["kind"] == "silent"]


def events(orch, kind):
    return [e for e in orch.store.read()["events"]
            if e["event"] == "STALLED" and e["kind"] == kind]


def page_lines(world):
    return [t for t, _, _ in world.relay.plain() if t.startswith("@")]


# ---- 2.1 heartbeat ---------------------------------------------------------------------
def joined_worker(world, ct, hb):
    if hb is not None:
        world.cfg["heartbeat"] = hb
    orch = world.node(ct.Orch, "ORCH")
    return orch, world.join_worker(orch)


@pytest.mark.parametrize("hb,expected", [(600, 2), (0, 0), (60, 24)])
def test_heartbeat_cadence_follows_the_setting(world, ct, clock, hb, expected):
    orch, w = joined_worker(world, ct, hb)
    before = world.relay.count("STATUS")
    for _ in range(1500 // 5):                     # 25 minutes, fake clock
        w.tick()
        clock.advance(5)
    assert world.relay.count("STATUS") - before == expected


def test_no_status_while_joining(world, ct, clock):
    world.cfg["heartbeat"] = 60
    w = world.node(ct.Worker, "W1")
    for _ in range(10):
        w.tick()
        clock.advance(60)
    assert w.store.read()["state"] == "JOINING"
    assert world.relay.count("STATUS") == 0
    assert w.hb() == 60 and world.relay.count("HELLO") >= 1


def test_profile_defaults_and_hello_carries_hb(world, ct):
    orch, w = joined_worker(world, ct, None)
    assert w.hb() == 0                                    # unknown relay
    w.cfg["server"] = ct.DEFAULT_SERVER
    assert w.hb() == 600
    w.cfg["server"] = "https://ntfy.sh"
    assert w.hb() == 0
    w.cfg["heartbeat"] = 900
    assert w.hb() == 900
    w2 = world.node(ct.Worker, "W2")
    w2.cfg["heartbeat"] = 120
    w2.maybe_hello()
    w2.flush()
    hello_wire = [x for x in world.relay.lines("HELLO") if "|W2|" in x][0]
    assert ct.parse_wire(world.key, hello_wire).body["hb"] == "120"


def test_join_heartbeat_flag(world, ct, tmp_path, monkeypatch, capsys):
    tok = ct.mint_token(world.relay.url)
    monkeypatch.setenv("CT_HOME", str(tmp_path / "wj"))
    assert ct.main(["join", "--name", "W9", "--token", tok, "--heartbeat", "60"]) == 0
    assert json.loads((tmp_path / "wj" / "config.json").read_text())["heartbeat"] == 60
    for bad in ("30", "4000", "-1"):
        with pytest.raises(SystemExit) as e:
            ct.main(["join", "--name", "W9", "--token", tok, "--heartbeat", bad])
        assert e.value.code == 64


def test_v13_peers_drop_status_and_ignore_hb(world, ct, monkeypatch):
    orch = world.node(ct.Orch, "ORCH")
    st_wire = ct.make_frame(world.key, "W1", "ORCH", "STATUS",
                            {"state": "idle", "inst": INST, "gen": 1})
    hello_wire = ct.make_frame(world.key, "W1", "ORCH", "HELLO",
                               {"inst": INST, "hb": 600})
    monkeypatch.setattr(ct, "TYPES", ct.TYPES - {"STATUS"})   # what a 1.3 build knows
    with pytest.raises(ct.CodecError) as e:
        ct.parse_wire(world.key, st_wire)
    assert str(e.value) == "bad_type"
    fr = ct.parse_wire(world.key, hello_wire)                # unknown key is kept, unused
    with orch.store.txn() as st:
        orch.handle(st, fr)
    assert orch.store.read()["workers"]["W1"]["gen"] == 1


# ---- 2.2 ping, leave, retire ------------------------------------------------------------
def test_ping_sends_working_with_oid(world, ct, clock, monkeypatch, capsys):
    orch, w = joined_worker(world, ct, 0)
    oid = orch.create_order("W1", "VERIFY", "x")
    world.cycle(w)
    assert w.next_order(0)[0] == 0
    capsys.readouterr()
    monkeypatch.setenv("CT_HOME", w.home)
    assert ct.main(["ping", "--name", "W1"]) == 0
    lines = capsys.readouterr().out.strip().splitlines()
    assert json.loads(lines[0]) == {"pinged": True, "state": "working"}
    assert lines[-1].startswith("NEXT: ./ct next --name W1")
    body = ct.parse_wire(world.key, world.relay.lines("STATUS")[-1]).body
    assert body["state"] == "working" and body["oid"] == oid


def test_ping_before_join_exits_6(world, ct, monkeypatch, capsys):
    w = world.node(ct.Worker, "W1")
    monkeypatch.setenv("CT_HOME", w.home)
    assert ct.main(["ping", "--name", "W1"]) == 6
    assert capsys.readouterr().err.startswith("NOT_JOINED")
    assert world.relay.count("STATUS") == 0


def test_leave_then_next_exits_6_left(world, ct, clock, monkeypatch, capsys):
    orch, w = joined_worker(world, ct, 600)
    monkeypatch.setenv("CT_HOME", w.home)
    assert ct.main(["leave", "--name", "W1"]) == 0
    assert capsys.readouterr().out.strip().splitlines()[-1] == \
        "NEXT: ./ct join --name W1 --token <TOKEN>"
    assert ct.main(["next", "--name", "W1", "--timeout", "0"]) == 6
    assert capsys.readouterr().err.startswith("LEFT")
    n = world.relay.count("STATUS")
    w.tick()
    assert world.relay.count("STATUS") == n               # a left worker stays quiet
    world.cycle(orch)
    clock.advance(7200)
    assert orch.watch() == []                             # no silent alert
    assert orch.store.read()["workers"]["W1"]["left"] is True


def test_retire_stops_alerts_and_new_inst_clears_it(world, ct, clock, monkeypatch, capsys):
    orch = mk_orch(world, ct, clock)
    status(world, ct, orch)
    monkeypatch.setenv("CT_HOME", orch.home)
    assert ct.main(["orch-retire", "W1"]) == 0
    assert capsys.readouterr().out.strip().splitlines()[-1] == "NEXT: ct orch-next"
    clock.advance(7200)
    assert orch.watch() == []
    assert ct.main(["orch-retire", "NOPE"]) == 6
    hello(world, ct, orch, 600, INST2)                    # the agent came back
    status(world, ct, orch, inst=INST2)
    assert "retired" not in orch.store.read()["workers"]["W1"]
    clock.advance(1600)
    assert [x["kind"] for x in orch.watch()] == ["silent"]


# ---- 2.3 last seen ------------------------------------------------------------------------
def test_last_seen_is_persisted_and_shown(world, ct, clock, monkeypatch, capsys):
    orch = mk_orch(world, ct, clock)
    clock.advance(100)
    status(world, ct, orch)
    seen = orch.store.read()["workers"]["W1"]["last_seen"]
    assert seen == int(clock.t)
    fresh = ct.Orch("ORCH", orch.home, orch.t)            # a restart
    assert fresh.store.read()["workers"]["W1"]["last_seen"] == seen
    clock.advance(42)
    monkeypatch.setenv("CT_HOME", orch.home)
    ct.main(["orch-status"])
    d = json.loads(capsys.readouterr().out.splitlines()[0])
    assert d["workers"]["W1"]["last_seen_age"] == 42


def test_missing_last_seen_starts_now_and_takeover_resets(world, ct, clock):
    orch = mk_orch(world, ct, clock)
    status(world, ct, orch)
    with orch.store.txn() as st:
        del st["workers"]["W1"]["last_seen"]               # a 1.3 fleet.json
    clock.advance(5000)
    assert orch.watch() == []                              # no burst
    assert orch.store.read()["workers"]["W1"]["last_seen"] == int(clock.t)
    clock.advance(1400)
    with orch.store.txn() as st:                           # takeover after 50 minutes
        st["orch_inst"] = ct.new_inst()
        orch.take_lease(st, True)
    assert orch.store.read()["workers"]["W1"]["last_seen"] == int(clock.t)
    clock.advance(100)
    assert silent(orch.watch()) == []


# ---- 2.4 silent check ------------------------------------------------------------------------
def test_silent_page_then_alert_after_grace(world, ct, clock):
    orch = mk_orch(world, ct, clock)
    status(world, ct, orch)
    clock.advance(1499)
    assert orch.watch() == []
    clock.advance(2)
    r = orch.watch()
    assert [(x["worker"], x["kind"]) for x in r] == [("W1", "silent")]
    assert page_lines(world) == ["@W1 run ./ct next --name W1"]
    assert world.relay.plain()[0][1] == "ORCH (orchestrator)"
    assert len(events(orch, "silent")) == 1 and world.relay.count("ALERT") == 0
    clock.advance(599)
    assert orch.watch() == [] and world.relay.count("ALERT") == 0
    clock.advance(2)
    orch.watch()
    assert world.relay.count("ALERT") == 1
    alert = ct.parse_wire(world.key, world.relay.lines("ALERT")[0])
    assert alert.to == "OP" and alert.body["kind"] == "silent"
    clock.advance(5000)
    assert orch.watch() == [] and world.relay.count("ALERT") == 1   # once per period


def test_back_before_grace_sends_no_alert(world, ct, clock):
    orch = mk_orch(world, ct, clock)
    status(world, ct, orch)
    clock.advance(1600)
    assert len(silent(orch.watch())) == 1
    clock.advance(300)
    status(world, ct, orch)                                # the loop is back
    clock.advance(400)
    orch.watch()
    assert world.relay.count("ALERT") == 0
    assert "silent" not in orch.store.read()["workers"]["W1"]


def test_unarmed_and_hb0_and_v13_workers_never_alert(world, ct, clock):
    orch = mk_orch(world, ct, clock, hb=600)               # joined, never sent STATUS
    hello(world, ct, orch, None, INST2, "W2")              # a 1.3 worker: no hb at all
    hello(world, ct, orch, 0, "1700000000002-cccc", "W3")
    status(world, ct, orch, inst="1700000000002-cccc", name="W3")   # armed, hb 0
    clock.advance(4 * 3600)
    assert orch.watch() == []
    assert world.relay.count("ALERT") == 0 and page_lines(world) == []


def test_v13_worker_with_v14_orch_alerts_only_after_first_status(world, ct, clock):
    orch = mk_orch(world, ct, clock, hb=None)
    clock.advance(3600)
    assert orch.watch() == []
    hello(world, ct, orch, 600)                            # same inst: hb learned
    clock.advance(3600)
    assert orch.watch() == []                              # still unarmed
    status(world, ct, orch)
    clock.advance(1600)
    assert len(silent(orch.watch())) == 1


def test_threshold_scales_with_hb(world, ct, clock):
    orch = mk_orch(world, ct, clock, hb=3600)
    status(world, ct, orch)
    clock.advance(8999)
    assert orch.watch() == []
    clock.advance(2)
    assert len(silent(orch.watch())) == 1


def test_forty_minute_order_never_alerts(world, ct, clock):
    orch = mk_orch(world, ct, clock)
    status(world, ct, orch)
    oid = orch.create_order("W1", "VERIFY", "x")
    a = orch.store.read()["attempts"][oid]
    world.feed(orch, ct.make_frame(world.key, "W1", "ORCH", "ACK",
                                   {"oid": oid, "inst": INST, "gen": a["gen"]}))
    clock.advance(2400)
    r = orch.watch()
    assert silent(r) == [] and [x["kind"] for x in r] == ["no_result"]
    assert page_lines(world) == []


def test_patrol_orch_next_returns_stalled(world, ct, clock):
    orch = mk_orch(world, ct, clock)
    status(world, ct, orch)
    with orch.store.txn() as st:
        st["events"] = []
    clock.advance(1600)
    e = orch.next_event(2)
    assert e["event"] == "STALLED" and e["kind"] == "silent" and e["worker"] == "W1"
    assert orch.next_event(0) is None                       # once per period


def test_new_inst_alerts_again(world, ct, clock):
    orch = mk_orch(world, ct, clock)
    status(world, ct, orch)
    clock.advance(1600)
    assert len(silent(orch.watch())) == 1
    hello(world, ct, orch, 600, INST2)
    status(world, ct, orch, inst=INST2)
    clock.advance(1600)
    assert len(silent(orch.watch())) == 1
    assert len(events(orch, "silent")) == 2
    assert len(page_lines(world)) == 2


def test_status_of_an_old_inst_does_not_arm(world, ct, clock):
    orch = mk_orch(world, ct, clock)
    hello(world, ct, orch, 600, INST2)
    status(world, ct, orch, inst=INST)                      # stale instance
    assert orch.store.read()["workers"]["W1"].get("armed") is not True


# ---- 2.5 stuck call ------------------------------------------------------------------------
def test_ping_says_stuck_only_past_timeout_plus_60(world, ct, clock, monkeypatch, capsys):
    orch, w = joined_worker(world, ct, 0)
    with w.store.txn() as st:
        st["call_started_at"], st["call_timeout"] = clock.t, 120
    monkeypatch.setenv("CT_HOME", w.home)
    clock.advance(179)                                      # timeout + 59
    ct.main(["ping", "--name", "W1"])
    assert json.loads(capsys.readouterr().out.splitlines()[0])["state"] == "idle"
    clock.advance(2)                                        # timeout + 61
    ct.main(["ping", "--name", "W1"])
    assert json.loads(capsys.readouterr().out.splitlines()[0])["state"] == "stuck"
    body = ct.parse_wire(world.key, world.relay.lines("STATUS")[-1]).body
    assert body["state"] == "stuck" and int(body["age"]) == 181
    world.cycle(orch)
    assert len(events(orch, "stuck")) == 0                  # not scanned yet
    orch.watch()
    assert len(events(orch, "stuck")) == 1
    assert world.relay.count("ALERT") == 1
    w.ping()
    world.cycle(orch)
    orch.watch()
    assert len(events(orch, "stuck")) == 1                  # once per period
    assert world.relay.count("ALERT") == 1


def test_next_clears_its_call_marker(world, ct, clock):
    orch, w = joined_worker(world, ct, 0)
    w.next_order(0)
    st = w.store.read()
    assert st["call_started_at"] is None and st["call_timeout"] == 0
