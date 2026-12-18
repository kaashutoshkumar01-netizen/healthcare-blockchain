"""
node_server.py
----------------
A REAL blockchain node — not a simulation. Built on Python's standard
library HTTP server only (no framework dependency needed).

Run this file multiple times, on different ports, as genuinely separate
OS processes. Each instance is an independent node that:
  - holds its own copy of the chain in its own process memory
  - exposes a REST API over real HTTP (so any other node can talk to it)
  - can register other nodes as peers
  - resolves conflicts using the real consensus rule used by Bitcoin's
    original design: the longest valid chain wins

Two instances of this script, running as two separate processes (even on
the same machine, on different ports -- exactly how you'd test before
deploying to two actual servers in two actual countries), communicate
ONLY over HTTP. Neither can see the other's memory.

Usage:
    python3 node_server.py --port 5001 --name HomeHospital
    python3 node_server.py --port 5002 --name AbroadHospital

Endpoints:
    GET  /status              node info
    GET  /chain                full chain as JSON
    POST /transactions/new     body: {...transaction fields...}
    GET  /mine                 mine pending transactions into a new block
    POST /nodes/register       body: {"nodes": ["http://host:port", ...]}
    GET  /nodes/resolve        run consensus against all registered peers
"""

import argparse
import hashlib
import json
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse
import urllib.request
import urllib.error


class Block:
    def __init__(self, index, timestamp, transactions, previous_hash, nonce=0):
        self.index = index
        self.timestamp = timestamp
        self.transactions = transactions
        self.previous_hash = previous_hash
        self.nonce = nonce
        self.hash = self.compute_hash()

    def compute_hash(self):
        block_string = json.dumps({
            "index": self.index, "timestamp": self.timestamp,
            "transactions": self.transactions, "previous_hash": self.previous_hash,
            "nonce": self.nonce,
        }, sort_keys=True).encode()
        return hashlib.sha256(block_string).hexdigest()

    def to_dict(self):
        return {
            "index": self.index, "timestamp": self.timestamp,
            "transactions": self.transactions, "previous_hash": self.previous_hash,
            "nonce": self.nonce, "hash": self.hash,
        }

    @staticmethod
    def from_dict(d):
        b = Block(d["index"], d["timestamp"], d["transactions"], d["previous_hash"], d["nonce"])
        b.hash = d["hash"]
        return b


class Node:
    def __init__(self, name, difficulty=3):
        self.name = name
        self.difficulty = difficulty
        self.chain = [self._genesis_block()]
        self.pending_transactions = []
        self.peers = set()

    def _genesis_block(self):
        genesis = Block(0, time.time(), [f"GENESIS - {self.name}"], "0")
        self._mine_block(genesis)
        return genesis

    def _mine_block(self, block):
        target = "0" * self.difficulty
        while not block.hash.startswith(target):
            block.nonce += 1
            block.hash = block.compute_hash()
        return block

    def last_block(self):
        return self.chain[-1]

    def add_transaction(self, tx):
        self.pending_transactions.append(tx)
        return self.last_block().index + 1

    def mine(self):
        if not self.pending_transactions:
            return None
        new_block = Block(
            index=self.last_block().index + 1,
            timestamp=time.time(),
            transactions=self.pending_transactions,
            previous_hash=self.last_block().hash,
        )
        self._mine_block(new_block)
        self.chain.append(new_block)
        self.pending_transactions = []
        return new_block

    def is_chain_valid(self, chain):
        for i in range(1, len(chain)):
            current, previous = chain[i], chain[i - 1]
            if current.compute_hash() != current.hash:
                return False
            if current.previous_hash != previous.hash:
                return False
            if not current.hash.startswith("0" * self.difficulty):
                return False
        return True

    def resolve_conflicts(self):
        """Real consensus: ask every known peer for their chain over the
        network, adopt theirs if longer AND valid (longest-valid-chain rule)."""
        longest = self.chain
        replaced = False
        for peer in self.peers:
            try:
                with urllib.request.urlopen(peer + "/chain", timeout=3) as resp:
                    data = json.loads(resp.read().decode())
            except (urllib.error.URLError, TimeoutError, ConnectionError):
                continue
            peer_chain = [Block.from_dict(b) for b in data["chain"]]
            if len(peer_chain) > len(longest) and self.is_chain_valid(peer_chain):
                longest = peer_chain
                replaced = True
        if replaced:
            self.chain = longest
        return replaced


def make_handler(node):
    class Handler(BaseHTTPRequestHandler):
        def _send_json(self, payload, status=200):
            body = json.dumps(payload).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _read_json(self):
            length = int(self.headers.get("Content-Length", 0))
            if length == 0:
                return {}
            return json.loads(self.rfile.read(length).decode())

        def log_message(self, fmt, *a):
            pass  # keep terminal output clean

        def do_GET(self):
            path = urlparse(self.path).path
            if path == "/status":
                self._send_json({
                    "node": node.name, "chain_length": len(node.chain),
                    "pending_transactions": len(node.pending_transactions),
                    "peers": list(node.peers),
                })
            elif path == "/chain":
                self._send_json({"node": node.name, "length": len(node.chain),
                                  "chain": [b.to_dict() for b in node.chain]})
            elif path == "/mine":
                block = node.mine()
                if block is None:
                    self._send_json({"message": "No pending transactions to mine"})
                else:
                    self._send_json({"message": "New block mined", "block": block.to_dict()})
            elif path == "/nodes/resolve":
                replaced = node.resolve_conflicts()
                self._send_json({
                    "message": "Chain was replaced by a longer peer chain" if replaced else "This chain is already authoritative",
                    "chain_length": len(node.chain),
                })
            else:
                self._send_json({"error": "not found"}, 404)

        def do_POST(self):
            path = urlparse(self.path).path
            data = self._read_json()
            if path == "/transactions/new":
                index = node.add_transaction(data)
                self._send_json({"message": f"Transaction queued for block {index}"}, 201)
            elif path == "/nodes/register":
                for url in data.get("nodes", []):
                    parsed = urlparse(url)
                    if parsed.scheme and parsed.netloc:
                        node.peers.add(url.rstrip("/"))
                self._send_json({"message": "Peers updated", "peers": list(node.peers)}, 201)
            else:
                self._send_json({"error": "not found"}, 404)

    return Handler


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--name", type=str, required=True)
    parser.add_argument("--difficulty", type=int, default=3)
    args = parser.parse_args()

    node = Node(args.name, difficulty=args.difficulty)
    server = ThreadingHTTPServer(("127.0.0.1", args.port), make_handler(node))
    print(f"Starting REAL node '{args.name}' on http://127.0.0.1:{args.port}", flush=True)
    server.serve_forever()
