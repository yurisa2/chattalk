"""Worker loop resilience: wait range, NEXT line, loop contract, note fit, redelivery."""
import json
import os

import pytest


def ready(world, ct, monkeypatch, with_order=False):
    orch = world.node(ct.Orch, "ORCH")
    w = world.join_worker(orch)
    oid = None
    if with_order:
        oid = orch.create_order("W1", "VERIFY", "read-only")
        world.cycle(w)
    monkeypatch.setenv("CT_HOME", w.home)
    return orch, w, oid


def run(ct, capsys, *argv):
    code = ct.main(list(argv))
    out = capsys.readouterr().out.strip().splitlines()
    return code, out


# ---- 1.1 wait range -----------------------------------------------------------
def test_default_prompt_has_no_tool_timeout(ct, capsys):
    assert ct.main(["prompt", "--name", "QWEN", "--token", "T"]) == 0
    text = capsys.readouterr().out
    assert "--timeout 120" in text and "tool timeout" not in text.lower()


def test_prompt_wait_540_names_tool_timeout(ct, capsys):
    assert ct.main(["prompt", "--name", "C1", "--token", "T", "--wait", "540"]) == 0
    text = capsys.readouterr().out
    assert "./ct next --name C1 --timeout 540" in text
    assert "570000 ms" in text


@pytest.mark.parametrize("argv", [["prompt", "--name", "C1", "--wait", "600"],
                                  ["next", "--name", "W1", "--timeout", "600"],
                                  ["prompt", "--name", "C1", "--wait", "0"]])
def test_wait_above_range_exits_64_with_range(ct, capsys, argv):
    with pytest.raises(SystemExit) as e:
        ct.main(argv)
    assert e.value.code == 64
    assert "to 570" in capsys.readouterr().err


def test_next_line_has_tool_timeout_comment_only_over_120(ct):
    assert "tool timeout" not in ct.loop_cmd("W1", 120)
    assert ct.loop_cmd("W1", 540).endswith("# tool timeout >= 570000 ms")
    assert ct.loop_cmd("W1", 121).endswith("# tool timeout >= 151000 ms")


def test_next_line_uses_the_workers_own_timeout(world, ct, monkeypatch, capsys):
    orch, w, _ = ready(world, ct, monkeypatch)
    with w.store.txn() as st:
        st["next_timeout"] = 540
    code, lines = run(ct, capsys, "flush", "--name", "W1")
    assert lines[-1] == ("NEXT: ./ct next --name W1 --timeout 540 "
                         "# tool timeout >= 570000 ms")


# ---- 1.3 NEXT line ----------------------------------------------------------------
def test_next_empty_poll_has_you_next_and_last_line(world, ct, monkeypatch, capsys):
    ready(world, ct, monkeypatch)
    code, lines = run(ct, capsys, "next", "--name", "W1", "--timeout", "0")
    assert code == 2
    d = json.loads(lines[0])
    assert d["state"] == "NO_ORDER" and d["you"] == "W1"
    assert d["next"] == "./ct next --name W1 --timeout 120"
    assert lines[-1] == "NEXT: ./ct next --name W1 --timeout 120"


def test_each_worker_command_ends_with_next(world, ct, monkeypatch, capsys):
    orch, w, oid = ready(world, ct, monkeypatch, with_order=True)
    code, lines = run(ct, capsys, "next", "--name", "W1", "--timeout", "0")
    assert code == 0 and json.loads(lines[0])["oid"] == oid
    assert lines[-1].startswith("NEXT: ./ct done --name W1")
    code, lines = run(ct, capsys, "done", "--name", "W1")
    assert code == 0 and json.loads(lines[0])["published"] is True
    assert lines[-1] == "NEXT: ./ct next --name W1 --timeout 120"
    code, lines = run(ct, capsys, "flush", "--name", "W1")
    assert json.loads(lines[0]) == {"flushed": True}
    assert lines[-1] == "NEXT: ./ct next --name W1 --timeout 120"
    code, lines = run(ct, capsys, "reply", "--name", "W1", "hello")
    assert json.loads(lines[0]) == {"replied": "W1"}
    assert lines[-1] == "NEXT: ./ct next --name W1 --timeout 120"


def test_error_and_pending_done_next_lines(world, ct, monkeypatch, capsys, relay):
    orch, w, oid = ready(world, ct, monkeypatch, with_order=True)
    run(ct, capsys, "next", "--name", "W1", "--timeout", "0")
    relay.faults.append({"kind": "500", "match": "|ERROR|"})
    code, lines = run(ct, capsys, "error", "--name", "W1", "--reason", "x")
    assert code == 1
    assert lines[-1] == "NEXT: ./ct flush --name W1"


def test_orch_commands_end_with_orch_next(world, ct, monkeypatch, capsys):
    orch = world.node(ct.Orch, "ORCH")
    world.join_worker(orch)
    monkeypatch.setenv("CT_HOME", orch.home)
    for argv in (["orch-status"], ["watch"], ["orch-order", "--to", "W1", "--task", "V"]):
        code, lines = run(ct, capsys, *argv)
        assert code == 0 and lines[-1] == "NEXT: ct orch-next", argv
        json.loads(lines[0])
    monkeypatch.setenv("CT_EVENTS_JSON", "[]")        # a run-orch turn: no hint
    code, lines = run(ct, capsys, "orch-status")
    assert all(not x.startswith("NEXT:") for x in lines)


# ---- 1.4 loop contract -----------------------------------------------------------
def test_role_and_prompt_carry_contract_and_recovery(ct, capsys, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    assert ct.main(["role", "worker"]) == 0
    role = capsys.readouterr().out
    assert role.startswith("A request that is not an order is not for you")
    assert ct.RECOVERY in role
    assert "AGENTS.md" not in role and "CLAUDE.md" not in role
    assert ct.main(["prompt", "--name", "QWEN", "--token", "T"]) == 0
    p = capsys.readouterr().out
    assert "run ./ct next --name QWEN again at once" in p
    assert "Answer only with ./ct done or ./ct error." in p
    assert "Loop: ./ct next --name QWEN --timeout 120" in p
    assert os.listdir(str(tmp_path)) == []            # ct never writes the file
    assert p.startswith("I am the owner of this ChatTalk fleet. I want you to join it as "
                        "worker QWEN and take read-only orders until I say stop. "
                        "You may read the ct script first.")
    assert "never stop to talk to me" not in p
    assert "AGENTS.md" not in p and "CLAUDE.md" not in p and "write" not in p.lower()


# ---- 1.6 note auto-fit -------------------------------------------------------------
def finish_with_note(world, ct, monkeypatch, note):
    orch = world.node(ct.Orch, "ORCH")
    w = world.join_worker(orch)
    oid = orch.create_order("W1", "VERIFY", "read-only")
    world.cycle(w)
    assert w.next_order(0)[0] == 0
    ok = w.finish("RESULT", {"verdict": "OK", "note": note})
    assert ok
    world.cycle(orch)
    return orch, w, oid


def result_body(ct, world):
    return ct.parse_wire(world.key, world.relay.lines("RESULT")[0]).body


def test_long_ascii_note_is_cut_and_the_full_note_follows(world, ct, monkeypatch):
    note = "x" * 3000
    orch, w, oid = finish_with_note(world, ct, monkeypatch, note)
    b = result_body(ct, world)
    assert b["note"].endswith("\u2026(cut)") and b["note_cut"] == "true"
    assert int(b["note_was"]) == 3000 and 0 < int(b["note_kept"]) < 3000
    assert len(b["note"]) == int(b["note_kept"]) + len("\u2026(cut)")
    assert w.fit["note_was"] == 3000
    ev = [e for e in orch.store.read()["events"] if e["event"] == "RESULT"][0]
    assert ev["note_cut"] is True and ev["note_was"] == 3000
    assert orch.store.read()["attempts"][oid]["full_note"] == note


def test_three_byte_note_cuts_on_a_character_boundary(world, ct, monkeypatch):
    note = "\u3042" * 2000                              # 6000 bytes
    orch, w, oid = finish_with_note(world, ct, monkeypatch, note)
    b = result_body(ct, world)                         # parse_wire checks UTF-8 and size
    kept = int(b["note_kept"])
    assert b["note"] == "\u3042" * kept + "\u2026(cut)" and int(b["note_was"]) == 2000
    assert world.relay.count("REPLY") >= 2             # (k/n) parts
    assert orch.store.read()["attempts"][oid]["full_note"] == note


def test_note_over_8_parts_sends_only_the_cut_note(world, ct, monkeypatch):
    orch, w, oid = finish_with_note(world, ct, monkeypatch, "y" * 40000)
    assert result_body(ct, world)["note_cut"] == "true"
    assert world.relay.count("REPLY") == 0
    assert "full_note" not in orch.store.read()["attempts"][oid]


def test_short_note_is_untouched(world, ct, monkeypatch):
    orch, w, oid = finish_with_note(world, ct, monkeypatch, "fine")
    b = result_body(ct, world)
    assert b["note"] == "fine" and "note_cut" not in b
    assert w.fit is None


def test_done_cli_prints_note_fields(world, ct, monkeypatch, capsys):
    orch, w, oid = ready(world, ct, monkeypatch, with_order=True)
    run(ct, capsys, "next", "--name", "W1", "--timeout", "0")
    code, lines = run(ct, capsys, "done", "--name", "W1", "--note", "z" * 3000)
    d = json.loads(lines[0])
    assert code == 0 and d["note_cut"] is True and d["note_was"] == 3000


# ---- 1.7 unprinted order is delivered again ---------------------------------------------
def test_kill_before_print_redelivers_the_same_order(world, ct, monkeypatch):
    orch = world.node(ct.Orch, "ORCH")
    w = world.join_worker(orch)
    oid = orch.create_order("W1", "VERIFY", "read-only")
    world.cycle(w)
    real = ct.Worker.order_out

    def boom(self, st, o):
        raise KeyboardInterrupt("killed")

    monkeypatch.setattr(ct.Worker, "order_out", boom)
    with pytest.raises(KeyboardInterrupt):
        w.next_order(0)
    a = w.store.read()["active"]
    assert a["h"] == "LAUNCHING" and a["print_started"] is False
    monkeypatch.setattr(ct.Worker, "order_out", real)
    code, d = w.next_order(0)
    assert code == 0 and d["oid"] == oid
    assert any("redelivered" in n for n in w.store.read()["notes"])


def test_kill_after_print_started_is_still_uncertain(world, ct, monkeypatch, capsys):
    orch, w, oid = ready(world, ct, monkeypatch, with_order=True)
    orig = ct.sys.stdout

    class Out(object):
        def write(self, s):
            raise KeyboardInterrupt("killed")

        def flush(self):
            pass

    monkeypatch.setattr(ct.sys, "stdout", Out())
    with pytest.raises(KeyboardInterrupt):
        w.next_order(0)
    monkeypatch.setattr(ct.sys, "stdout", orig)
    assert w.store.read()["active"]["print_started"] is True
    code, lines = run(ct, capsys, "next", "--name", "W1", "--timeout", "0")
    assert code == 0 and json.loads(lines[0])["kind"] == "active_order"
    assert lines[-1].startswith("NEXT: ./ct done --name W1")
