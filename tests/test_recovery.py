"""ORCH state recovery: durable dir, backup, rebuild from the relay, re-join."""
import json
import os

import pytest


def mk(world, ct, clock, names=("W1", "W2")):
    clock.t = float(int(clock.t))
    orch = world.node(ct.Orch, "ORCH")
    ws = [world.join_worker(orch, n) for n in names]
    world.cycle(orch, *ws)
    return orch, ws


def cli(ct, monkeypatch, home, args, capsys):
    monkeypatch.setenv("CT_HOME", home)
    rc = ct.main(args)
    cap = capsys.readouterr()
    return rc, cap.out, cap.err


def fresh_orch(world, ct, home):
    t = ct.Transport(world.cfg["server"], world.cfg["topic"])
    t.poll_mode = True
    return ct.Orch("ORCH", home, t)


def roster(orch):
    return dict((k, (v["inst"], v["gen"]))
                for k, v in orch.store.read()["workers"].items())


# ---- state safety -----------------------------------------------------------
def test_backup_is_rolling_and_not_every_write(world, ct, clock):
    orch = world.node(ct.Orch, "ORCH")
    bak = orch.store.path + ".bak"
    with orch.store.txn() as st:
        st["notes"].append("one")
    assert json.load(open(bak))["notes"] == []
    with orch.store.txn() as st:
        st["notes"].append("two")
    assert json.load(open(bak))["notes"] == []           # under 60 s: unchanged
    os.utime(bak, (1, 1))
    with orch.store.txn() as st:
        st["notes"].append("three")
    assert json.load(open(bak))["notes"] == ["one", "two"]


def test_corrupt_with_good_backup_uses_backup(world, ct, clock, monkeypatch, capsys):
    orch, _ = mk(world, ct, clock)
    want = roster(orch)
    with open(orch.store.path) as f, open(orch.store.path + ".bak", "w") as g:
        g.write(f.read())
    with open(orch.store.path, "w") as f:
        f.write('{"cursor": "m00')
    rc, out, err = cli(ct, monkeypatch, orch.home, ["orch-next", "--timeout", "1"],
                       capsys)
    assert rc in (0, ct.EXIT["NO_ORDER"]) and "CRASH" not in err
    assert "RECOVERED source=backup workers=2 (W1, W2)" in err
    assert roster(orch) == want
    assert os.path.exists(orch.store.path + ".corrupt")


def test_corrupt_without_backup_rebuilds_from_relay(world, ct, clock, monkeypatch,
                                                    capsys):
    orch, _ = mk(world, ct, clock)
    want = roster(orch)
    os.remove(orch.store.path + ".bak")
    with open(orch.store.path, "w") as f:
        f.write("not json")
    clock.advance(300)
    rc, out, err = cli(ct, monkeypatch, orch.home, ["orch-status"], capsys)
    assert rc == 0 and "CRASH" not in err
    assert roster(orch) == want
    rc, out, err = cli(ct, monkeypatch, orch.home, ["orch-next", "--timeout", "1"],
                       capsys)
    assert "RECOVERED source=empty workers=2" in err
    rc, out, err = cli(ct, monkeypatch, orch.home, ["orch-next", "--timeout", "1"],
                       capsys)
    assert "RECOVERED" not in err                         # printed once


def test_worker_state_corrupt_still_fails_loud(world, ct):
    w = world.node(ct.Worker, "W1")
    with open(w.store.path, "w") as f:
        f.write("{")
    with pytest.raises(ValueError):
        w.store.read()


# ---- rebuild ---------------------------------------------------------------------
def test_deleted_state_keeps_workers_and_gen(world, ct, clock, monkeypatch, capsys):
    orch, (w1, w2) = mk(world, ct, clock)
    want = roster(orch)
    hellos = world.relay.count("HELLO")
    clock.advance(300)                       # old HELLOs are past the skew now
    os.remove(orch.store.path)
    os.remove(orch.store.path + ".bak") if os.path.exists(
        orch.store.path + ".bak") else None
    rc, out, err = cli(ct, monkeypatch, orch.home, ["orch-next", "--timeout", "1"],
                       capsys)
    assert roster(orch) == want
    assert "RECOVERED source=empty workers=2 (W1, W2)" in err
    assert world.relay.count("HELLO") == hellos      # nobody started over
    assert orch.create_order("W1", "VERIFY", "x")


def test_orch_next_calls_rebuild(world, ct, clock, monkeypatch, capsys):
    """Removing the rebuild call from the CLI path must fail this test."""
    orch, _ = mk(world, ct, clock)
    calls = []
    monkeypatch.setattr(ct.Orch, "rebuild", lambda self: calls.append(1))
    os.remove(orch.store.path)
    cli(ct, monkeypatch, orch.home, ["orch-next", "--timeout", "1"], capsys)
    assert calls == [1]


def test_second_orch_on_new_host_with_only_the_token(world, ct, clock, tmp_path,
                                                     monkeypatch, capsys):
    orch, _ = mk(world, ct, clock)
    want = roster(orch)
    clock.advance(300)
    home2 = str(tmp_path / "host2" / "ORCH")
    ct.write_config(home2, dict(world.cfg))
    rc, out, err = cli(ct, monkeypatch, home2, ["orch-next", "--timeout", "1"], capsys)
    o2 = fresh_orch(world, ct, home2)
    assert roster(o2) == want
    assert "RECOVERED source=empty workers=2" in err


def test_empty_relay_stays_empty_and_quiet(world, ct, monkeypatch, capsys, tmp_path):
    home = str(tmp_path / "e" / "ORCH")
    ct.write_config(home, dict(world.cfg))
    rc, out, err = cli(ct, monkeypatch, home, ["orch-next", "--timeout", "1"], capsys)
    assert "RECOVERED" not in err and "CRASH" not in err
    assert fresh_orch(world, ct, home).store.read()["workers"] == {}


def test_worker_with_higher_gen_than_rebuilt(world, ct, clock):
    clock.t = float(int(clock.t))
    orch = world.node(ct.Orch, "ORCH")
    i = "1700000000001-aaaa"
    world.relay._store(ct.make_frame(world.key, "W1", "ORCH", "HELLO",
                                     {"inst": i}))
    world.relay._store(ct.make_frame(world.key, "W1", "ORCH", "STATUS", {
        "state": "idle", "inst": i, "gen": 3}))
    orch.rebuild()
    assert orch.store.read()["workers"]["W1"]["gen"] == 3
    # a known worker is raised by its own frames too
    with orch.store.txn() as st:
        st["workers"]["W1"]["gen"] = 1
    world.feed(orch, ct.make_frame(world.key, "W1", "ORCH", "STATUS", {
        "state": "idle", "inst": i, "gen": 3}))
    assert orch.store.read()["workers"]["W1"]["gen"] == 3


def test_hello_alone_gets_next_gen_and_retired_inst_is_ignored(world, ct, clock):
    clock.t = float(int(clock.t))
    orch = world.node(ct.Orch, "ORCH")
    a, b = "1700000000001-aaaa", "1700000000002-bbbb"
    t0 = int(clock.t)
    for f in (ct.make_frame(world.key, "W1", "ORCH", "HELLO", {"inst": a}, ts=t0 - 90),
              ct.make_frame(world.key, "ORCH", "W1", "JOIN_ACK",
                            {"inst": a, "gen": 4}, ts=t0 - 80),
              ct.make_frame(world.key, "ORCH", "W1", "SUPERSEDE",
                            {"inst": a, "gen": 5}, ts=t0 - 70),
              ct.make_frame(world.key, "W1", "ORCH", "HELLO", {"inst": b}, ts=t0 - 60),
              ct.make_frame(world.key, "W1", "ORCH", "STATUS",
                            {"state": "idle", "inst": a}, ts=t0 - 5)):
        world.relay._store(f)
    orch.rebuild()
    st = orch.store.read()
    assert st["workers"]["W1"]["inst"] == b
    assert st["workers"]["W1"]["gen"] == 5            # highest older gen + 1
    assert a in st["retired_insts"]
    world.feed(orch, ct.make_frame(world.key, "W1", "ORCH", "STATUS",
                                   {"state": "left", "inst": a}))
    st = orch.store.read()
    assert not st["workers"]["W1"].get("left") and not st.get("rejoin_asked")


def test_left_worker_stays_left_after_replay(world, ct, clock, monkeypatch, capsys):
    orch, (w1, w2) = mk(world, ct, clock)
    w1.leave()
    os.remove(orch.store.path)
    cli(ct, monkeypatch, orch.home, ["orch-next", "--timeout", "1"], capsys)
    ws = orch.store.read()["workers"]
    assert ws["W1"].get("left") and not ws["W2"].get("left")


def test_halt_and_resume_are_recovered(world, ct, clock):
    orch, _ = mk(world, ct, clock)
    world.feed(orch, world.control("halt", "c1"))
    orch.flush()
    os.remove(orch.store.path)
    o2 = fresh_orch(world, ct, orch.home)
    o2.rebuild()
    st = o2.store.read()
    assert st["paused"] and st["halt_epoch"] == 1
    clock.advance(5)
    o3 = world.node(ct.Orch, "ORCH", "o3")
    world.relay._store(ct.make_frame(world.key, "ORCH", "OP", "REPLY", {
        "text": "resumed halt_epoch=1", "re": "c2", "halt_epoch": 1},
        ts=int(clock.t) + 1))
    clock.advance(10)
    o3.rebuild()
    assert not o3.store.read()["paused"]


def test_lease_is_kept_for_interactive_orch(world, ct, clock):
    clock.t = float(int(clock.t))
    orch = world.node(ct.Orch, "ORCH")
    world.relay._store(ct.make_frame(world.key, "ORCH", "*", "LEASE", {
        "orch": "1700000000001-cccc", "lease": 2, "ttl": 60}))
    orch.rebuild()
    st = orch.store.read()
    assert st["lease_seen"] == 2 and st["lease"] == 2


# ---- open orders -----------------------------------------------------------------
def test_open_orders_are_relearned_and_healed(world, ct, clock, monkeypatch, capsys):
    orch, (w1, w2) = mk(world, ct, clock)
    o_unacked = orch.create_order("W1", "VERIFY", "a")
    o_claimed = orch.create_order("W2", "VERIFY", "b")
    world.cycle(w2)
    assert w2.next_order(0)[0] == 0                      # ACK for o_claimed
    clock.advance(1200)
    os.remove(orch.store.path)
    rc, out, err = cli(ct, monkeypatch, orch.home, ["orch-next", "--timeout", "1"],
                       capsys)
    at = orch.store.read()["attempts"]
    assert at[o_unacked]["state"] == ct.DISPATCHED and at[o_unacked]["recovered"]
    assert at[o_claimed]["state"] == ct.CLAIMED
    assert "RESENT %s to W1" % o_unacked in err
    assert "orders=2 open" in err
    sent = [x for x in world.relay.lines("ORDER") if o_unacked in x.split("|")[2]]
    assert len(sent) == 2                                # same id, re-sent
    # the rebuilt order carries the old inst and gen, so the worker takes it
    world.cycle(w1)
    assert w1.next_order(0)[0] == 0


def test_finished_order_replays_as_redelivered_event(world, ct, clock, monkeypatch,
                                                     capsys):
    orch, (w1, w2) = mk(world, ct, clock)
    oid = orch.create_order("W1", "VERIFY", "a")
    world.cycle(w1)
    assert w1.next_order(0)[0] == 0
    w1.finish("RESULT", {"verdict": "OK", "link": "none", "note": "n"})
    clock.advance(30)
    os.remove(orch.store.path)
    o2 = fresh_orch(world, ct, orch.home)
    o2.ensure_state()
    o2.poll(2)
    st = o2.store.read()
    assert st["attempts"][oid]["outcome"] == "RESULT"
    ev = [e for e in st["events"] if e["event"] == "RESULT"]
    assert ev and ev[0]["redelivered"] is True


def test_order_past_the_relay_window_is_lost_and_reissued(world, ct, clock):
    orch, (w1, w2) = mk(world, ct, clock)
    oid = orch.create_order("W1", "VERIFY", "a")
    clock.advance(ct.RETAIN_DEFAULT + 100)
    os.remove(orch.store.path)
    o2 = fresh_orch(world, ct, orch.home)
    o2.ensure_state()
    o2.poll(2)
    acts = o2.heal()
    assert any(a.startswith("LOST %s" % oid) for a in acts)


def test_working_oid_without_order_frame_becomes_claimed_stub(world, ct, clock):
    clock.t = float(int(clock.t))
    orch = world.node(ct.Orch, "ORCH")
    i = "1700000000001-aaaa"
    for f in (ct.make_frame(world.key, "W1", "ORCH", "HELLO", {"inst": i}),
              ct.make_frame(world.key, "W1", "ORCH", "STATUS", {
                  "state": "working", "inst": i, "gen": 1, "oid": "oOLD"})):
        world.relay._store(f)
    orch.rebuild()
    a = orch.store.read()["attempts"]["oOLD"]
    assert a["state"] == ct.CLAIMED and a["task"] == "UNKNOWN"
    world.feed(orch, ct.make_frame(world.key, "W1", "ORCH", "RESULT", {
        "oid": "oOLD", "inst": i, "gen": 1, "verdict": "OK", "link": "none"}))
    assert orch.store.read()["attempts"]["oOLD"]["outcome"] == "RESULT"


# ---- re-join -----------------------------------------------------------------------
def test_relay_window_expired_unknown_worker_is_asked_to_rejoin(world, ct, clock):
    orch, (w1,) = mk(world, ct, clock, ("W1",))
    clock.advance(ct.RETAIN_DEFAULT + 100)
    os.remove(orch.store.path)
    world.relay.msgs[:] = []                       # the relay forgot everything
    with w1.store.txn() as st:
        st["cursor"] = None
    o2 = fresh_orch(world, ct, orch.home)
    o2.ensure_state()
    assert o2.store.read()["workers"] == {}
    w1.ping()
    o2.poll(2)
    w1.ping()
    o2.poll(2)
    asks = [x for x in world.relay.lines("JOIN_ACK") if "rehello" in x]
    assert len(asks) == 1                            # once per 10 minutes
    w1.poll(2)
    assert w1.store.read()["rehello_at"] is not None
    w1.tick()
    o2.poll(2)
    w1.poll(2)
    assert roster(o2)["W1"][1] >= 1 and w1.store.read()["rehello_at"] is None


def test_worker_rehellos_forever(world, ct, clock):
    orch, (w1,) = mk(world, ct, clock, ("W1",))
    with w1.store.txn() as st:
        st["rehello_at"], st["rehello_tries"] = 0, 0
    n0 = world.relay.count("HELLO")
    for _ in range(20):
        clock.advance(400)
        w1.tick()
        assert w1.store.read()["rehello_at"] is not None
    assert world.relay.count("HELLO") - n0 == 20


def test_worker_rejoins_when_orch_instance_changes(world, ct, clock):
    orch, (w1,) = mk(world, ct, clock, ("W1",))
    a, b = "1700000000001-aaaa", "1700000000002-bbbb"
    world.feed(w1, ct.make_frame(world.key, "ORCH", "*", "CANCEL",
                                 {"oid": "x", "orch": a}))
    assert w1.store.read()["rehello_at"] is None      # first sight: just remember
    world.feed(w1, ct.make_frame(world.key, "ORCH", "*", "CANCEL",
                                 {"oid": "x", "orch": a}))
    assert w1.store.read()["rehello_at"] is None
    world.feed(w1, ct.make_frame(world.key, "ORCH", "*", "CANCEL",
                                 {"oid": "x", "orch": b}))
    st = w1.store.read()
    assert st["rehello_at"] == 0 and st["state"] == "ACTIVE" and st["gen"] == 1


def test_old_style_join_ack_without_gen_is_harmless(world, ct, clock):
    orch, (w1,) = mk(world, ct, clock, ("W1",))
    inst = w1.store.read()["inst"]
    w = world.node(ct.Worker, "W9")
    st = w.store.read()
    world.feed(w, ct.make_frame(world.key, "ORCH", "W9", "JOIN_ACK",
                                {"inst": st["inst"], "rehello": "1"}))
    assert w.store.read()["state"] == "JOINING"
    assert inst


def test_orch_key_rides_on_orders_and_frame_still_fits(world, ct, clock):
    orch, (w1,) = mk(world, ct, clock, ("W1",))
    with orch.store.txn() as st:
        st["orch_inst"] = "1700000000009-dddd"
    orch.create_order("W1", "VERIFY", "x" * 900)
    last = ct.parse_wire(world.key, world.relay.lines("ORDER")[-1])
    assert last.body["orch"] == "1700000000009-dddd"


# ---- durable directory ------------------------------------------------------------
def test_orch_home_is_durable_and_workers_stay(ct, tmp_path, monkeypatch):
    monkeypatch.delenv("CT_HOME", raising=False)
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path / "run"))
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    uid = os.getuid()
    assert ct.home_for("ORCH", "abc123abc123") == \
        str(tmp_path / "state" / ("ct-%d" % uid) / "abc123abc123" / "ORCH")
    assert ct.home_for("W1", "abc123abc123") == \
        str(tmp_path / "run" / ("ct-%d" % uid) / "abc123abc123" / "W1")


def test_old_runtime_orch_is_copied_once(ct, tmp_path, monkeypatch):
    monkeypatch.delenv("CT_HOME", raising=False)
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path / "run"))
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    fleet = "abc123abc123"
    old = ct.runtime_base() + "/%s/ORCH" % fleet
    ct.ensure_home(os.path.dirname(os.path.dirname(old)))
    ct.ensure_home(os.path.dirname(old))
    ct.write_config(old, {"key": "00" * 32, "server": "http://x", "topic": "t"})
    with open(old + "/fleet.json", "w") as f:
        json.dump({"workers": {"W1": {}}}, f)
    new = ct.home_for("ORCH")
    assert new.startswith(str(tmp_path / "state"))
    moved = json.load(open(new + "/fleet.json"))
    assert moved["workers"] == {"W1": {}} and moved["recovered"] == {"source": "moved"}
    assert os.path.exists(old + "/fleet.json")           # old one is left alone
    assert os.stat(new).st_mode & 0o777 == 0o700
    with open(new + "/fleet.json", "w") as f:
        f.write("{}")
    assert ct.home_for("ORCH") == new                     # no second copy
    assert open(new + "/fleet.json").read() == "{}"


def test_no_durable_base_falls_back_to_runtime(ct, tmp_path, monkeypatch):
    monkeypatch.delenv("CT_HOME", raising=False)
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path / "run"))
    monkeypatch.setenv("XDG_STATE_HOME", "/proc/nope/state")
    assert ct.home_for("ORCH", "abc123abc123").startswith(str(tmp_path / "run"))
