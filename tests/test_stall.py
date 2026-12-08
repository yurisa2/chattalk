import json


def setup(world, ct, clock):
    clock.t = float(int(clock.t))
    orch = world.node(ct.Orch, "ORCH")
    world.feed(orch, world.hello("W1", "1700000000000-aaaa", ts=int(clock.t)))
    return orch


def ack(world, ct, orch, oid, inst="1700000000000-aaaa"):
    a = orch.store.read()["attempts"][oid]
    wire = ct.make_frame(world.key, "W1", "ORCH", "ACK",
                         {"oid": oid, "inst": inst, "gen": a["gen"]})
    world.feed(orch, wire)


def stalls(orch):
    return [e for e in orch.store.read()["events"] if e["event"] == "STALLED"]


def test_no_ack_after_default_limit(world, ct, clock):
    orch = setup(world, ct, clock)
    orch.create_order("W1", "VERIFY", "a", oid="A")
    clock.advance(599)
    assert orch.watch() == []
    clock.advance(12)
    r = orch.watch()
    assert [(x["oid"], x["worker"], x["kind"]) for x in r] == [("A", "W1", "no_ack")]
    ev = stalls(orch)
    assert len(ev) == 1 and ev[0]["kind"] == "no_ack"
    alert = ct.parse_wire(world.key, world.relay.lines("ALERT")[0])
    assert alert.to == "OP"
    assert alert.body["oid"] == "A" and alert.body["worker"] == "W1"
    assert alert.body["kind"] == "no_ack" and int(alert.body["age"]) >= 600


def test_no_result_after_claim(world, ct, clock):
    orch = setup(world, ct, clock)
    orch.create_order("W1", "VERIFY", "a", oid="A")
    ack(world, ct, orch, "A")
    clock.advance(1799)
    assert orch.watch() == []
    clock.advance(2)
    assert [x["kind"] for x in orch.watch()] == ["no_result"]


def test_custom_limits(world, ct, clock):
    orch = setup(world, ct, clock)
    orch.create_order("W1", "VERIFY", "a", oid="A")
    clock.advance(11)
    assert [x["kind"] for x in orch.watch(ack_after=10)] == ["no_ack"]


def test_reported_once(world, ct, clock):
    orch = setup(world, ct, clock)
    orch.create_order("W1", "VERIFY", "a", oid="A")
    clock.advance(700)
    assert len(orch.watch()) == 1
    clock.advance(100)
    assert orch.watch() == []
    assert world.relay.count("ALERT") == 1 and len(stalls(orch)) == 1


def test_recovers_then_stalls_again(world, ct, clock):
    orch = setup(world, ct, clock)
    orch.create_order("W1", "VERIFY", "a", oid="A")
    clock.advance(700)
    orch.watch()
    ack(world, ct, orch, "A")
    clock.advance(1900)
    r = orch.watch()
    assert [x["kind"] for x in r] == ["no_result"]
    assert world.relay.count("ALERT") == 2


def test_acked_attempt_not_reported_for_no_ack(world, ct, clock):
    orch = setup(world, ct, clock)
    orch.create_order("W1", "VERIFY", "a", oid="A")
    ack(world, ct, orch, "A")
    clock.advance(700)
    assert orch.watch() == []


def test_paused_terminal_and_held_are_skipped(world, ct, clock):
    orch = setup(world, ct, clock)
    orch.create_order("W1", "VERIFY", "a", oid="A")
    orch.create_order("W1", "VERIFY", "b", oid="B", deps=["A"])
    clock.advance(700)
    r = orch.watch()
    assert [x["oid"] for x in r] == ["A"]          # B is held
    orch.create_order("W1", "VERIFY", "c", oid="C")
    clock.advance(700)
    world.feed(orch, world.control("halt", "H1", ts=int(clock.t)))
    assert orch.watch() == []                      # paused, all cancelled
    world.feed(orch, world.control("resume", "H2", ts=int(clock.t)))
    assert orch.watch() == []                      # terminal


def test_early_ack_during_dispatching_sets_both_timestamps(world, ct, clock):
    orch = setup(world, ct, clock)
    world.relay.faults.append({"kind": "500", "match": "|ORDER|"})
    orch.create_order("W1", "VERIFY", "a", oid="A")
    assert orch.store.read()["attempts"]["A"]["state"] == ct.DISPATCHING
    ack(world, ct, orch, "A")
    a = orch.store.read()["attempts"]["A"]
    assert a["state"] == ct.CLAIMED
    assert a["dispatched_at"] == clock.t and a["claimed_at"] == clock.t
    orch.flush()                                    # late publish never regresses
    a = orch.store.read()["attempts"]["A"]
    assert a["state"] == ct.CLAIMED and a["claimed_at"] == clock.t


def test_backfill_old_fleet_does_not_burst(world, ct, clock):
    orch = setup(world, ct, clock)
    orch.create_order("W1", "VERIFY", "a", oid="A")
    with orch.store.txn() as st:                   # simulate a pre-upgrade fleet
        del st["attempts"]["A"]["dispatched_at"]
    clock.advance(5000)
    assert orch.watch() == []
    assert orch.store.read()["attempts"]["A"]["dispatched_at"] == clock.t
    clock.advance(601)
    assert [x["kind"] for x in orch.watch()] == ["no_ack"]


def test_status_age_only_for_open_attempts(world, ct, clock, monkeypatch, capsys):
    orch = setup(world, ct, clock)
    orch.create_order("W1", "VERIFY", "a", oid="A")
    orch.create_order("W1", "VERIFY", "b", oid="B")
    ack(world, ct, orch, "B")
    done = ct.make_frame(world.key, "W1", "ORCH", "RESULT", {
        "oid": "B", "inst": "1700000000000-aaaa", "verdict": "OK"})
    world.feed(orch, done)
    clock.advance(42)
    monkeypatch.setenv("CT_HOME", orch.home)
    assert ct.main(["orch-status"]) == 0
    d = json.loads(capsys.readouterr().out.splitlines()[0])
    assert d["attempts"]["A"]["age"] == 42
    assert "age" not in d["attempts"]["B"]


def test_watch_cli(world, ct, clock, monkeypatch, capsys):
    orch = setup(world, ct, clock)
    orch.create_order("W1", "VERIFY", "a", oid="A")
    clock.advance(30)
    monkeypatch.setenv("CT_HOME", orch.home)
    assert ct.main(["watch", "--ack-after", "10"]) == 0
    d = json.loads(capsys.readouterr().out.splitlines()[0])
    assert d["stalled"][0]["oid"] == "A"


def test_subcommand_names_are_unique(ct):
    import re
    src = open(ct.CT_PATH if hasattr(ct, "CT_PATH") else __file__.replace(
        "tests/test_stall.py", "bin/ct")).read()
    names = re.findall(r'sub\.add_parser\("([a-z-]+)"', src)
    assert len(names) == len(set(names))      # Python 3.12 rejects duplicates
