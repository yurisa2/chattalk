"""Self-healing dispatch: re-send, LOST, silent handoff, pool, roster."""
import json

import pytest


def inst(n):
    return "17000000000%02d-aaaa" % n


def mk(world, ct, clock, names=("W1",)):
    clock.t = float(int(clock.t))
    orch = world.node(ct.Orch, "ORCH")
    for i, n in enumerate(names):
        world.feed(orch, world.hello(n, inst(i)))
    return orch


def send(world, ct, orch, name, typ, body, i=0):
    body = dict(body, inst=inst(i), gen=1)
    world.feed(orch, ct.make_frame(world.key, name, "ORCH", typ, body))


def ack(world, ct, orch, name, oid, i=0):
    send(world, ct, orch, name, "ACK", {"oid": oid}, i)


def status(world, ct, orch, name, state="idle", i=0, **kw):
    send(world, ct, orch, name, "STATUS", dict({"state": state}, **kw), i)


def atts(orch):
    return orch.store.read()["attempts"]


def by_outcome(orch, outcome):
    return [a for a in atts(orch).values() if a["outcome"] == outcome]


def pool_orders(orch):
    return [a for a in atts(orch).values() if a.get("pool") and a["state"] < 3]


# ---- 2.1 re-send ---------------------------------------------------------------------
def test_resend_after_10_minutes_same_id_max_3(world, ct, clock):
    orch = mk(world, ct, clock)
    oid = orch.create_order("W1", "VERIFY", "x")
    assert world.relay.count("ORDER") == 1
    clock.advance(599)
    assert orch.heal() == []
    status(world, ct, orch, "W1")
    clock.advance(2)
    acts = orch.heal()
    assert acts == ["RESENT %s to W1 (try 1)" % oid]
    assert world.relay.count("ORDER") == 2
    assert set(x.split("|")[2] for x in world.relay.lines("ORDER")) == {oid}
    for _ in range(5):
        clock.advance(601)
        status(world, ct, orch, "W1")
        orch.heal()
    assert world.relay.count("ORDER") == 4            # first publish + 3 re-sends


def test_worker_runs_a_resent_order_once(world, ct, clock):
    orch = world.node(ct.Orch, "ORCH")
    w = world.join_worker(orch)
    oid = orch.create_order("W1", "VERIFY", "x")
    orch.store.read()
    with orch.store.txn() as st:
        orch.queue(st, st["attempts"][oid]["wire"])
    orch.flush()
    world.cycle(w)
    assert len(w.store.read()["queue"]) == 1
    assert w.next_order(0)[0] == 0
    assert w.finish("RESULT", {"verdict": "OK"})
    world.cycle(w)
    assert w.next_order(0)[0] == 2                    # a repeat after done: no-op


def test_acked_order_is_not_resent(world, ct, clock):
    orch = mk(world, ct, clock)
    oid = orch.create_order("W1", "VERIFY", "x")
    ack(world, ct, orch, "W1", oid)
    clock.advance(700)
    status(world, ct, orch, "W1", "working")
    assert orch.heal() == []


# ---- 2.2 LOST ---------------------------------------------------------------------------
def test_lost_after_retention_goes_to_pool_when_worker_gone(world, ct, clock):
    orch = mk(world, ct, clock, ("RAKU", "QWEN"))
    oid = orch.create_order("RAKU", "VERIFY", "check it")
    dep = orch.create_order("QWEN", "VERIFY", "after", deps=[oid])
    world.cfg["server"] = ct.DEFAULT_SERVER
    orch.cfg["server"] = ct.DEFAULT_SERVER            # 3 h retention
    clock.advance(3 * 3600 + 5)
    status(world, ct, orch, "QWEN", i=1)
    orch.heal(silent_after=24 * 60)                   # RAKU not silent for this test
    a = atts(orch)
    assert a[oid]["outcome"] == "LOST"
    new = a[oid]["retried_by"]
    assert a[new]["pool"] and a[new]["task"] == "VERIFY" and a[new]["focus"] == "check it"
    assert a[dep]["held"] is False or a[dep]["state"] < 3   # dependent not blocked
    assert orch.dep_status(orch.store.read(), oid, ("OK",)) == "WAIT"


def test_lost_reissued_to_same_worker_when_seen_recently(world, ct, clock):
    orch = mk(world, ct, clock)
    oid = orch.create_order("W1", "VERIFY", "x")
    orch.cfg["server"] = ct.DEFAULT_SERVER
    clock.advance(3 * 3600 + 5)
    status(world, ct, orch, "W1")
    orch.heal(silent_after=24 * 60)
    new = atts(orch)[oid]["retried_by"]
    assert atts(orch)[new]["worker"] == "W1" and not atts(orch)[new].get("pool")


def test_ntfy_sh_keeps_ten_hours(world, ct, clock):
    orch = mk(world, ct, clock)
    orch.cfg["server"] = "https://ntfy.sh"
    assert orch.lost_after() == 36000
    orch.cfg["server"] = "https://unknown.example"
    assert orch.lost_after() == 10800


def test_lost_dependent_released_when_reissue_returns_ok(world, ct, clock):
    orch = mk(world, ct, clock, ("RAKU", "QWEN"))
    a = orch.create_order("RAKU", "VERIFY", "a")
    b = orch.create_order("QWEN", "VERIFY", "b", deps=[a])
    orch.cfg["server"] = ct.DEFAULT_SERVER
    clock.advance(3 * 3600 + 5)
    status(world, ct, orch, "QWEN", i=1)
    orch.heal(silent_after=24 * 60)
    a2 = atts(orch)[a]["retried_by"]
    ack(world, ct, orch, "QWEN", a2, 1)
    send(world, ct, orch, "QWEN", "RESULT", {"oid": a2, "verdict": "OK"}, 1)
    assert atts(orch)[b]["held"] is False


# ---- 2.3 silent handoff -------------------------------------------------------------------
def test_eleven_orders_move_to_pool_and_action_line(world, ct, clock):
    orch = mk(world, ct, clock, ("BIGPICKLE", "CODEX"))
    ids = [orch.create_order("BIGPICKLE", "VERIFY", "j%d" % i) for i in range(11)]
    clock.advance(2 * 3600)
    status(world, ct, orch, "CODEX", i=1)
    acts = orch.heal()
    assert "SILENT BIGPICKLE 2h: 11 orders moved to pool; ask owner to paste a fresh " \
        "prompt for BIGPICKLE" in acts
    a = atts(orch)
    assert all(a[i]["outcome"] == "CANCELLED" and a[i]["reason"] == "silent" for i in ids)
    assert len(pool_orders(orch)) == 11
    assert world.relay.count("CANCEL") == 11


def test_worker_exactly_at_threshold_is_not_silent(world, ct, clock):
    orch = mk(world, ct, clock)
    oid = orch.create_order("W1", "VERIFY", "x")
    clock.advance(3600)
    assert not [x for x in orch.heal() if x.startswith("SILENT")]
    assert atts(orch)[oid]["state"] < 3
    rows = ct.fleet_roster(orch.store.read(), ct.now(), 60)
    assert rows[0]["silent"] is False
    clock.advance(1)
    rows = ct.fleet_roster(orch.store.read(), ct.now(), 60)
    assert rows[0]["silent"] is True
    assert any(x.startswith("SILENT W1") for x in orch.heal())


def test_silent_after_flag(world, ct, clock):
    orch = mk(world, ct, clock)
    clock.advance(11 * 60)
    assert ct.fleet_roster(orch.store.read(), ct.now(), 10)[0]["silent"]
    assert not ct.fleet_roster(orch.store.read(), ct.now(), 60)[0]["silent"]


def test_acked_long_order_does_not_trigger_handoff(world, ct, clock):
    orch = mk(world, ct, clock)
    oid = orch.create_order("W1", "VERIFY", "x")
    ack(world, ct, orch, "W1", oid)
    clock.advance(5 * 3600)
    assert orch.heal() == []
    assert atts(orch)[oid]["state"] == 2


def test_silent_with_no_orders_still_gets_a_line(world, ct, clock):
    orch = mk(world, ct, clock)
    clock.advance(27 * 3600)
    assert orch.heal() == ["SILENT W1 27h: no open orders; ask owner to paste a fresh "
                           "prompt for W1"]


def test_held_orders_keep_their_dependencies(world, ct, clock):
    orch = mk(world, ct, clock, ("W1", "W2"))
    a = orch.create_order("W2", "VERIFY", "a")
    b = orch.create_order("W1", "VERIFY", "b", deps=[a])
    clock.advance(2 * 3600)
    status(world, ct, orch, "W2", i=1)
    orch.heal()
    assert atts(orch)[b]["held"] and atts(orch)[b]["state"] < 3


def test_all_workers_live_prints_no_action(world, ct, clock):
    orch = mk(world, ct, clock, ("A1", "B1"))
    oid = orch.create_order("A1", "VERIFY", "x")
    ack(world, ct, orch, "A1", oid)
    clock.advance(30 * 60)
    status(world, ct, orch, "A1")
    status(world, ct, orch, "B1", i=1)
    assert orch.heal() == []
    rows = ct.fleet_roster(orch.store.read(), ct.now())
    assert [r["silent"] for r in rows] == [False, False]


# ---- retired workers -------------------------------------------------------------------------
def test_retired_worker_status_is_ignored_and_orders_are_dead(world, ct, clock):
    orch = mk(world, ct, clock, ("HUANG", "CODEX"))
    o1 = orch.create_order("HUANG", "VERIFY", "1")
    o2 = orch.create_order("HUANG", "VERIFY", "2")
    orch.retire("HUANG")
    before = orch.store.read()["workers"]["HUANG"]["last_seen"]
    clock.advance(120)
    status(world, ct, orch, "HUANG")                    # still posting STATUS idle
    w = orch.store.read()["workers"]["HUANG"]
    assert w["last_seen"] == before and "status_at" not in w
    st = orch.store.read()
    assert [r["name"] for r in ct.fleet_roster(st, ct.now())] == ["CODEX"]
    assert sorted(d["oid"] for d in ct.dead_orders(st)) == sorted([o1, o2])
    status(world, ct, orch, "CODEX", i=1)
    assert orch.heal() == ["DEAD HUANG: 2 orders cancelled and moved to pool"]
    assert len(pool_orders(orch)) == 2
    assert ct.dead_orders(orch.store.read()) == []


# ---- 3 pool --------------------------------------------------------------------------------------
def test_pool_order_first_ack_owns_it_and_loser_is_cancelled(world, ct, clock):
    orch = mk(world, ct, clock, ("QWEN", "RAKU"))
    oid = orch.create_order("ANY", "VERIFY", "x")
    line = world.relay.lines("ORDER")[0]
    fr = ct.parse_wire(world.key, line)
    assert fr.to == "*" and fr.body["pool"] == "1" and "target_inst" not in fr.body
    ack(world, ct, orch, "QWEN", oid, 0)
    ack(world, ct, orch, "RAKU", oid, 1)
    a = atts(orch)[oid]
    assert a["worker"] == "QWEN" and a["state"] == 2
    cancels = [ct.parse_wire(world.key, x) for x in world.relay.lines("CANCEL")]
    orch.flush()
    cancels = [ct.parse_wire(world.key, x) for x in world.relay.lines("CANCEL")]
    assert [(c.to, c.body["oid"]) for c in cancels] == [("RAKU", oid)]
    send(world, ct, orch, "QWEN", "RESULT", {"oid": oid, "verdict": "OK"}, 0)
    assert atts(orch)[oid]["outcome"] == "RESULT"


def test_two_workers_claim_one_pool_order_only_one_runs(world, ct, clock):
    orch = world.node(ct.Orch, "ORCH")
    w1 = world.join_worker(orch, "QWEN", "q")
    w2 = world.join_worker(orch, "RAKU", "r")
    oid = orch.create_order("ANY", "VERIFY", "x")
    world.cycle(w1, w2)
    assert len(w1.store.read()["queue"]) == 1 and len(w2.store.read()["queue"]) == 1
    # QWEN claims first and ACKs; RAKU then claims and finds the earlier ACK
    assert w1.next_order(0)[0] == 0
    world.cycle(w2)                                     # RAKU reads QWEN's ACK
    code, d = w2.next_order(0)
    assert code == 2                                    # dropped before claiming
    assert world.relay.count("RESULT") == 0
    orch.poll(1)
    assert atts(orch)[oid]["worker"] == "QWEN"


def test_pool_loser_that_claimed_at_once_drops(world, ct, clock, monkeypatch):
    orch = world.node(ct.Orch, "ORCH")
    w1 = world.join_worker(orch, "QWEN", "q")
    w2 = world.join_worker(orch, "RAKU", "r")
    oid = orch.create_order("ANY", "VERIFY", "x")
    world.cycle(w1, w2)
    with w2.store.txn() as st:                          # RAKU claims, ACK not yet sent
        w2.claim(st)
    assert w1.next_order(0)[0] == 0                     # QWEN's ACK lands first
    # relay order: QWEN ACK, then RAKU ACK
    w2.flush()
    monkeypatch.setattr(ct, "POOL_WAIT", 3)
    assert w2.pool_won(oid) is False
    assert w2.store.read()["active"] is None
    assert world.relay.count("RESULT") == 0 and world.relay.count("ERROR") == 0


def test_unclaimed_pool_order_goes_to_a_named_worker(world, ct, clock):
    orch = mk(world, ct, clock, ("QWEN", "RAKU"))
    oid = orch.create_order("ANY", "VERIFY", "x")
    clock.advance(1801)
    status(world, ct, orch, "QWEN", i=0)
    status(world, ct, orch, "RAKU", i=1)
    acts = orch.heal()
    assert acts and acts[0].startswith("POOL %s unclaimed 30m" % oid)
    new = atts(orch)[oid]["retried_by"]
    assert atts(orch)[new]["worker"] in ("QWEN", "RAKU") and not atts(orch)[new].get("pool")


def test_old_worker_ignores_pool_order(world, ct, clock):
    orch = world.node(ct.Orch, "ORCH")
    w = world.join_worker(orch)
    orch.create_order("ANY", "VERIFY", "x")
    fr = ct.parse_wire(world.key, world.relay.lines("ORDER")[0])
    assert fr.to == "*"
    del fr.body["pool"]                                 # what a 1.5 worker sees: no target
    with w.store.txn() as st:
        w.on_order(st, fr)
        assert st["queue"] == []


# ---- 4.1 true state --------------------------------------------------------------------------------
def shown(orch, ct, name):
    rows = ct.fleet_roster(orch.store.read(), ct.now())
    return [r for r in rows if r["name"] == name][0]["state"]


def test_idle_heartbeat_then_ack_shows_working(world, ct, clock):
    orch = mk(world, ct, clock)
    status(world, ct, orch, "W1")
    clock.advance(5)
    oid = orch.create_order("W1", "VERIFY", "x")
    ack(world, ct, orch, "W1", oid)
    clock.advance(1800)
    assert shown(orch, ct, "W1") == "working"


def test_idle_after_result_and_new_status(world, ct, clock):
    orch = mk(world, ct, clock)
    oid = orch.create_order("W1", "VERIFY", "x")
    ack(world, ct, orch, "W1", oid)
    clock.advance(10)
    send(world, ct, orch, "W1", "RESULT", {"oid": oid, "verdict": "OK"})
    clock.advance(10)
    status(world, ct, orch, "W1", "idle")
    assert shown(orch, ct, "W1") == "idle"
    assert ct.fleet_roster(orch.store.read(), ct.now())[0]["done"] == 1


def test_late_old_idle_status_is_ignored(world, ct, clock):
    orch = mk(world, ct, clock)
    old = ct.make_frame(world.key, "W1", "ORCH", "STATUS",
                        {"state": "idle", "inst": inst(0), "gen": 1}, ts=int(clock.t))
    clock.advance(30)
    oid = orch.create_order("W1", "VERIFY", "x")
    ack(world, ct, orch, "W1", oid)
    world.feed(orch, old)
    assert shown(orch, ct, "W1") == "working"


def test_claimed_order_shows_working_whatever_the_status(world, ct, clock):
    orch = mk(world, ct, clock)
    oid = orch.create_order("W1", "VERIFY", "x")
    ack(world, ct, orch, "W1", oid)
    clock.advance(5)
    status(world, ct, orch, "W1", "idle")
    assert shown(orch, ct, "W1") == "working"


# ---- 5 roster in the CLI ---------------------------------------------------------------------------
def run(ct, capsys, *argv):
    code = ct.main(list(argv))
    cap = capsys.readouterr()
    return code, cap.out.strip().splitlines() + cap.err.strip().splitlines()


def test_orch_status_lists_zero_order_worker(world, ct, clock, monkeypatch, capsys):
    orch = mk(world, ct, clock)
    status(world, ct, orch, "W1")
    monkeypatch.setenv("CT_HOME", orch.home)
    code, lines = run(ct, capsys, "orch-status")
    d = json.loads(lines[0])
    assert d["roster"] == [{"name": "W1", "last_seen_age": 0, "state": "idle",
                            "open": 0, "done": 0, "silent": False}]
    assert any(x.startswith("ROSTER W1") and "open 0" in x for x in lines)


def test_orch_next_prints_roster_dead_and_actions(world, ct, clock, monkeypatch, capsys):
    orch = mk(world, ct, clock, ("RAKU", "QWEN"))
    for i in range(9):
        orch.create_order("RAKU", "VERIFY", "j%d" % i)
    clock.advance(27 * 3600)
    status(world, ct, orch, "QWEN", i=1)
    monkeypatch.setenv("CT_HOME", orch.home)
    code, lines = run(ct, capsys, "orch-next", "--timeout", "0")
    d = json.loads(lines[0])
    assert [r["name"] for r in d["roster"]] == ["QWEN", "RAKU"]
    assert d["roster"][1]["silent"] is True and d["roster"][1]["last_seen_age"] >= 27 * 3600
    assert d["actions"] == ["SILENT RAKU 27h: 9 orders moved to pool; ask owner to "
                            "paste a fresh prompt for RAKU"]
    assert "ACTION SILENT RAKU 27h: 9 orders moved to pool; ask owner to paste a fresh " \
        "prompt for RAKU" in lines
    assert "NEXT: ct orch-next" in lines


def test_orch_next_no_action_when_nothing_to_do(world, ct, clock, monkeypatch, capsys):
    orch = mk(world, ct, clock)
    status(world, ct, orch, "W1")
    monkeypatch.setenv("CT_HOME", orch.home)
    code, lines = run(ct, capsys, "orch-next", "--timeout", "0")
    assert json.loads(lines[0])["actions"] == []
    assert not [x for x in lines if x.startswith("ACTION")]


def test_orch_next_silent_after_flag(world, ct, clock, monkeypatch, capsys):
    orch = mk(world, ct, clock)
    clock.advance(11 * 60)
    monkeypatch.setenv("CT_HOME", orch.home)
    code, lines = run(ct, capsys, "orch-next", "--timeout", "0", "--silent-after", "10")
    assert json.loads(lines[0])["roster"][0]["silent"] is True
    assert any(x.startswith("ACTION SILENT W1") for x in lines)
