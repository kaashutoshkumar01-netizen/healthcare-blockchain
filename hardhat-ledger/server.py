#!/usr/bin/env python3
"""server.py: local web server for the Hardhat healthcare ledger (http://localhost:5000). Python standard library only.

  /                 live ledger page (web/ledger.html)
  /api/ledger       blocks and decoded events, written by `npm run export` (WATCH=1 keeps it fresh)
  /api/status       is the Hardhat node reachable, current block number, chain id
It never holds medical data: the chain only has ids, hashes and events.
"""
import json, os, sys, urllib.request
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

ROOT = os.path.dirname(os.path.abspath(__file__))
RPC = os.environ.get("HARDHAT_RPC", "http://127.0.0.1:8545")
PORT = int(os.environ.get("PORT", "5000"))


def rpc(method, params=None):
    req = urllib.request.Request(RPC, json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params or []}).encode(), {"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=3) as r:
        return json.load(r)["result"]


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *a, **k):
        super().__init__(*a, directory=os.path.join(ROOT, "web"), **k)

    def _json(self, obj, code=200):
        body = json.dumps(obj).encode()
        self.send_response(code); self.send_header("Content-Type", "application/json"); self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body)

    def do_GET(self):
        if self.path.startswith("/api/ledger"):
            try:
                with open(os.path.join(ROOT, "out", "ledger.json")) as f:
                    return self._json(json.load(f))
            except FileNotFoundError:
                return self._json({"error": "No ledger export yet. Run: npm run export"}, 404)
        if self.path.startswith("/api/status"):
            try:
                return self._json({"node": "up", "block": int(rpc("eth_blockNumber"), 16), "chainId": int(rpc("eth_chainId"), 16), "rpc": RPC})
            except Exception as e:
                return self._json({"node": "down", "error": str(e), "rpc": RPC})
        if self.path in ("/", ""):
            self.path = "/ledger.html"
        return super().do_GET()

    def log_message(self, fmt, *args):
        sys.stderr.write("server.py: " + fmt % args + "\n")


if __name__ == "__main__":
    host = os.environ.get("HOST", "127.0.0.1")     # use HOST=0.0.0.0 to reach it from the VirtualBox host or other machines
    print(f"Healthcare ledger page on http://{host}:{PORT}  (Hardhat node expected at {RPC})")
    ThreadingHTTPServer((host, PORT), Handler).serve_forever()
