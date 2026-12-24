import importlib.machinery
import importlib.util
import os
import sys
import time

import pytest

sys.path.insert(0, os.path.dirname(__file__))
from mock_relay import MockRelay  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CT_PATH = os.path.join(ROOT, "bin", "ct")


def load_ct():
    loader = importlib.machinery.SourceFileLoader("ct_mod", CT_PATH)
    spec = importlib.util.spec_from_loader("ct_mod", loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


@pytest.fixture(autouse=True)
def state_home(tmp_path_factory, monkeypatch):
    """ORCH state is durable by default: keep tests out of the real ~/.local/state."""
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path_factory.mktemp("state")))


@pytest.fixture
def ct():
    return load_ct()


class Clock(object):
    def __init__(self):
        self.t = time.time()

    def __call__(self):
        return self.t

    def advance(self, s):
        self.t += s


@pytest.fixture(autouse=True)
def sleeps(ct, monkeypatch):
    rec = []
    monkeypatch.setattr(ct, "_sleep", lambda s: rec.append(s))
    return rec


@pytest.fixture
def clock(ct, monkeypatch):
    c = Clock()
    monkeypatch.setattr(ct, "_clock", c)
    return c


@pytest.fixture
def relay():
    r = MockRelay()
    yield r
    r.close()


class World(object):
    def __init__(self, ct, tmp, relay):
        self.ct, self.tmp, self.relay = ct, tmp, relay
        self.cfg = ct.decode_token(ct.mint_token(relay.url))
        self.key = bytes.fromhex(self.cfg["key"])

    def node(self, cls, name, tag=None):
        home = str(self.tmp / (tag or name))
        self.ct.write_config(home, dict(self.cfg))
        t = self.ct.Transport(self.cfg["server"], self.cfg["topic"])
        t.poll_mode = True
        t.pub_timeout = 1
        n = cls(name, home, t)
        if cls is self.ct.Worker:
            n.init_state()
        elif not os.path.exists(n.store.path):
            with n.store.txn():
                pass
        return n

    def feed(self, node, wire):
        fr = self.ct.parse_wire(node.key, wire)
        with node.store.txn() as st:
            node.handle(st, fr)
        return fr

    def hello(self, name, inst, ts=None):
        return self.ct.make_frame(self.key, name, "ORCH", "HELLO",
                                  {"inst": inst}, ts=ts)

    def control(self, cmd, fid, ts=None):
        return self.ct.make_frame(self.key, "OP", "ORCH", "CONTROL",
                                  {"cmd": cmd}, fid=fid, ts=ts)

    def cycle(self, *nodes, rounds=3):
        for _ in range(rounds):
            for n in nodes:
                if isinstance(n, self.ct.Worker):
                    n.tick()
                    n.poll(1)
                    n.tick()
                elif isinstance(n, self.ct.Orch):
                    n.recover()
                    n.poll(1)
                else:
                    n.poll(1)

    def join_worker(self, orch, name="W1", tag=None):
        w = self.node(self.ct.Worker, name, tag)
        self.cycle(w, orch, w)
        return w


@pytest.fixture
def world(ct, tmp_path, relay):
    return World(ct, tmp_path, relay)
