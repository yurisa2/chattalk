"""Local mock ntfy relay: POST publish, NDJSON stream, ?since= replay, faults."""
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse


class MockRelay(object):
    def __init__(self, hold=0.3, hang=3.0):
        self.msgs = []            # (seq, id, text)
        self.meta = {}            # seq -> {"title", "tags", "time"} of a posted line
        self.post_headers = []    # (Title, Tags) of every POST, for tests
        self.faults = []          # consumed by publishes, first match wins
        self.hide = None          # predicate(text) -> True hides from streams
        self.reverse = False      # simulate out-of-order delivery of a batch
        self.hold = hold
        self.hang = hang
        self.lock = threading.Lock()
        relay = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_POST(self):
                n = int(self.headers.get("Content-Length", 0))
                text = self.rfile.read(n).decode("utf-8")
                relay.post_headers.append((self.headers.get("Title"),
                                           self.headers.get("Tags")))
                fault = relay._take_fault(text)
                if fault:
                    k = fault["kind"]
                    if k in ("500", "403", "400"):
                        self.send_response(int(k))
                        self.end_headers()
                        return
                    if k == "429":
                        self.send_response(429)
                        if fault.get("retry_after") is not None:
                            self.send_header("Retry-After",
                                             str(fault["retry_after"]))
                        self.end_headers()
                        return
                    if k == "timeout":        # stored, but the client never hears
                        relay._store(text)
                        time.sleep(relay.hang)
                        return
                    if k == "slow":           # stored and answered, but late
                        time.sleep(fault.get("delay", 1.0))
                        relay._store(text)
                        self.send_response(200)
                        self.end_headers()
                        self.wfile.write(b"{}")
                        return
                    if k == "drop_timeout":   # not stored, client never hears
                        time.sleep(relay.hang)
                        return
                relay._store(text, self.headers.get("Title"), self.headers.get("Tags"))
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(b"{}")

            def do_GET(self):
                u = urlparse(self.path)
                q = parse_qs(u.query)
                since = q.get("since", ["all"])[0]
                poll = q.get("poll", ["0"])[0] == "1"
                self.send_response(200)
                self.send_header("Content-Type", "application/x-ndjson")
                self.end_headers()
                try:
                    self._emit({"event": "open"})
                    sent = relay._seq_of(since)
                    end = time.time() + relay.hold
                    while True:
                        batch = relay._after(sent)
                        if relay.reverse:
                            batch = list(reversed(batch))
                        for seq, mid, text in batch:
                            ev = {"id": mid, "event": "message", "message": text}
                            ev.update(relay.meta.get(seq, {}))
                            self._emit(ev)
                            sent = max(sent, seq)
                        if poll or time.time() >= end:
                            break
                        time.sleep(0.05)
                except (BrokenPipeError, ConnectionResetError):
                    pass

            def _emit(self, obj):
                self.wfile.write((json.dumps(obj) + "\n").encode())
                self.wfile.flush()

        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.httpd.daemon_threads = True
        self.url = "http://127.0.0.1:%d" % self.httpd.server_address[1]
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def _take_fault(self, text):
        with self.lock:
            for i, f in enumerate(self.faults):
                if f.get("match") is None or f["match"] in text:
                    return self.faults.pop(i)
        return None

    def _store(self, text, title=None, tags=None, when=None):
        with self.lock:
            seq = len(self.msgs) + 1
            self.msgs.append((seq, "m%06d" % seq, text))
            m = {"time": int(time.time() if when is None else when)}
            if title:
                m["title"] = title
            if tags:
                m["tags"] = [x.strip() for x in tags.split(",")]
            self.meta[seq] = m

    def _seq_of(self, since):
        if since in ("all", "", None):
            return 0
        if since.startswith("m") and since[1:].isdigit():
            return int(since[1:])
        return 0

    def _after(self, seq):
        with self.lock:
            out = [m for m in self.msgs if m[0] > seq]
        if self.hide:
            out = [m for m in out if not self.hide(m[2])]
        return out

    # ---- test helpers
    def post_human(self, text, title=None, tags=None, when=None):
        """A person typing on the relay page: plain text, no signature."""
        self._store(text, title, tags, when)

    def plain(self):
        """(text, title, tags) of every line that is not a CT1 frame."""
        return [(m[2], self.meta[m[0]].get("title"), self.meta[m[0]].get("tags"))
                for m in self.msgs if not m[2].startswith("CT1|")]

    def lines(self, typ=None):
        res = [m[2] for m in self.msgs if m[2].startswith("CT1|")]
        if typ:
            res = [x for x in res if x.split("|")[5] == typ]
        return res

    def count(self, typ=None, contains=None):
        res = self.lines(typ)
        if contains:
            res = [x for x in res if contains in x]
        return len(res)

    def close(self):
        self.httpd.shutdown()
        self.httpd.server_close()
