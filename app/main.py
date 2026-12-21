"""Tiny demo microservice. One image, three roles (web -> cart -> payments) set by env."""
import json, os, random, threading, time, urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from prometheus_client import Counter, Histogram, generate_latest, CONTENT_TYPE_LATEST

ROLE = os.getenv("ROLE", "web")
UPSTREAM = os.getenv("UPSTREAM", "")
ERROR_RATE = float(os.getenv("ERROR_RATE", "0"))   # 0..1, injected bad-config incident
LATENCY_MS = int(os.getenv("LATENCY_MS", "20"))

REQS = Counter("app_requests_total", "Requests", ["service", "code"])
LAT = Histogram("app_request_seconds", "Latency", ["service"],
                buckets=(.01, .025, .05, .1, .25, .5, 1, 2.5))

def log(**kw):
    print(json.dumps({"ts": time.time(), "service": ROLE, **kw}), flush=True)

class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def _send(self, code, body=b"ok", ctype="text/plain"):
        self.send_response(code); self.send_header("Content-Type", ctype); self.end_headers(); self.wfile.write(body)
    def do_GET(self):
        if self.path == "/metrics": return self._send(200, generate_latest(), CONTENT_TYPE_LATEST)
        if self.path == "/healthz": return self._send(200)
        t0 = time.time(); code = 200
        try:
            time.sleep(LATENCY_MS / 1000 * random.uniform(.5, 1.5))
            if random.random() < ERROR_RATE: raise RuntimeError("injected error (ERROR_RATE)")
            if UPSTREAM: urllib.request.urlopen(UPSTREAM, timeout=2).read()
            self._send(200)
        except Exception as e:
            code = 500; log(level="error", msg=str(e), path=self.path); self._send(500, str(e).encode())
        finally:
            REQS.labels(ROLE, str(code)).inc(); LAT.labels(ROLE).observe(time.time() - t0)

if __name__ == "__main__":
    log(level="info", msg="starting", upstream=UPSTREAM, error_rate=ERROR_RATE, latency_ms=LATENCY_MS)
    ThreadingHTTPServer(("", 8080), H).serve_forever()
