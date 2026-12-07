import pytest

INST = "1700000000000-aaaa"


def setup(world, ct, clock, names=("W1",)):
    clock.t = float(int(clock.t))
    orch = world.node(ct.Orch, "ORCH")
    for i, n in enumerate(names):
        world.feed(orch, world.hello(n, "17000000000%02d-aaaa" % i, ts=int(clock.t)))
    return orch


def result(world, ct, orch, oid, verdict, worker="W1"):
    att = orch.store.read()["attempts"][oid]
    fr = ct.make_frame(world.key, worker, "ORCH", "RESULT",
                       {"oid": oid, "inst": att["inst"], "gen": att["gen"],
                        "verdict": verdict})
    world.feed(orch, fr)


def state(orch, oid):
    a = orch.store.read()["attempts"][oid]
    return a["outcome"] if a["state"] == 3 else a["state"], a.get("held")


def test_cycle_rejected(world, ct, clock):
    orch = setup(world, ct, clock)
    orch.create_order("W1", "VERIFY", "", oid="A", deps=["B"])
    with pytest.raises(ct.OrchError) as e:
        orch.create_order("W1", "VERIFY", "", oid="B", deps=["A"])
    assert e.value.code == "DEPENDENCY_CYCLE"
    assert "B" not in orch.store.read()["attempts"]
    with pytest.raises(ct.OrchError) as e:
        orch.create_order("W1", "VERIFY", "", oid="S", deps=["S"])
    assert e.value.code == "DEPENDENCY_CYCLE"
    orch.create_order("W1", "VERIFY", "", oid="C", deps=["A"])    # no cycle
    with pytest.raises(ct.OrchError) as e:                        # A->B->C->A
        orch.create_order("W1", "VERIFY", "", oid="B", deps=["C"])
    assert e.value.code == "DEPENDENCY_CYCLE"


def test_dependent_released_on_default_unblock_verdicts(world, ct, clock):
    for verdict in ("DONE", "MERGE", "OK"):
        orch = setup(world, ct, clock)
        orch.create_order("W1", "VERIFY", "", oid="X" + verdict)
        orch.create_order("W1", "VERIFY", "", oid="Y" + verdict,
                          deps=["X" + verdict])
        assert state(orch, "Y" + verdict) == (0, True)
        result(world, ct, orch, "X" + verdict, verdict)
        assert state(orch, "Y" + verdict)[1] is False
        assert orch.store.read()["attempts"]["Y" + verdict]["wire"]


def test_fix_first_blocks_dependent(world, ct, clock):
    orch = setup(world, ct, clock)
    orch.create_order("W1", "REVIEW", "", oid="X")
    orch.create_order("W1", "VERIFY", "", oid="Y", deps=["X"])
    orch.create_order("W1", "VERIFY", "", oid="Z", deps=["Y"])
    result(world, ct, orch, "X", "FIX_FIRST")
    assert state(orch, "Y")[0] == "BLOCKED_DEPENDENCY"
    assert state(orch, "Z")[0] == "BLOCKED_DEPENDENCY"      # propagates
    kinds = [e["event"] for e in orch.store.read()["events"]]
    assert kinds.count("BLOCKED_DEPENDENCY") == 2
    orch.flush()
    assert world.relay.count("ORDER") == 1                   # only X was sent


def test_custom_unblock_on(world, ct, clock):
    orch = setup(world, ct, clock)
    orch.create_order("W1", "REVIEW", "", oid="X")
    orch.create_order("W1", "VERIFY", "", oid="Y", deps=["X"],
                      unblock_on=["FIX_FIRST"])
    result(world, ct, orch, "X", "FIX_FIRST")
    assert state(orch, "Y")[1] is False


def test_unretried_orphan_blocks_and_retried_orphan_waits(world, ct, clock):
    orch = setup(world, ct, clock)
    orch.create_order("W1", "VERIFY", "", oid="X")
    orch.create_order("W1", "VERIFY", "", oid="Y", deps=["X"])
    world.feed(orch, world.hello("W1", "1700000000099-bbbb", ts=int(clock.t)))
    assert state(orch, "X")[0] == "ORPHANED"
    assert state(orch, "Y")[0] == "BLOCKED_DEPENDENCY"      # unretried orphan
    # retried orphan: dependent created after the retry waits for the retry
    orch.create_order("W1", "VERIFY", "", oid="X2", retry_of="X")
    orch.create_order("W1", "VERIFY", "", oid="Y2", deps=["X"])
    assert state(orch, "Y2") == (0, True)
    result(world, ct, orch, "X2", "MERGE")
    assert state(orch, "Y2")[1] is False


def test_error_terminal_blocks_dependents(world, ct, clock):
    orch = setup(world, ct, clock)
    orch.create_order("W1", "VERIFY", "", oid="X")
    orch.create_order("W1", "VERIFY", "", oid="Y", deps=["X"])
    att = orch.store.read()["attempts"]["X"]
    world.feed(orch, ct.make_frame(world.key, "W1", "ORCH", "ERROR", {
        "oid": "X", "inst": att["inst"], "gen": att["gen"], "reason": "boom"}))
    assert state(orch, "Y")[0] == "BLOCKED_DEPENDENCY"


def test_dependency_state_persists_in_fleet_json(world, ct, clock):
    orch = setup(world, ct, clock)
    orch.create_order("W1", "VERIFY", "", oid="X")
    orch.create_order("W1", "VERIFY", "", oid="Y", deps=["X"],
                      unblock_on=["MERGE"])
    again = ct.Orch("ORCH", orch.home, orch.t)
    y = again.store.read()["attempts"]["Y"]
    assert y["deps"] == ["X"] and y["unblock_on"] == ["MERGE"] and y["held"]
    assert orch.store.path.endswith("fleet.json")


def test_retry_redirect_cannot_create_hidden_cycle(world, ct, clock):
    orch = setup(world, ct, clock)
    orch.create_order("W1", "VERIFY", "", oid="A")
    orch.create_order("W1", "VERIFY", "", oid="B", deps=["A"])
    with pytest.raises(ct.OrchError) as e:
        orch.create_order("W1", "VERIFY", "", oid="R", deps=["B"], retry_of="A")
    assert e.value.code == "DEPENDENCY_CYCLE"
    assert orch.store.read()["attempts"]["A"].get("retried_by") is None
