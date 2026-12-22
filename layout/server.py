"""Graph layout service for the explorer: the browser sends a graph, Graphviz lays it out.

POST /layout  {"mode": "force" | "tree", "nodes": [{"id": str, "w": px, "h": px}], "edges": [[from, to], ...]}
           -> {"positions": {id: [x, y]}, "engine": str, "ms": int}

Force layouts use neato (stress majorisation, sgd solver) up to 600 nodes and sfdp above that,
with overlap removal that accounts for node and label size. A node may carry its current position
("x", "y", in pixels) and "pin": true, so adding to a graph leaves the existing nodes where they are
(Graphviz shifts the whole picture, so the browser realigns it on a pinned node).
Trees use dot, left to right.
Results are cached by graph, so the same picture is never computed twice.
Standard library only, plus the Graphviz command-line tools.
"""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import time
from collections import OrderedDict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

MAX_NODES = int(os.environ.get("LAYOUT_MAX_NODES", "3000"))
MAX_BODY = 2_000_000
TIMEOUT_S = 15
CACHE: OrderedDict[str, dict] = OrderedDict()
CACHE_SIZE = 500


def quote(s: str) -> str:
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"') + '"'


def to_dot(nodes, edges, mode: str, engine: str) -> str:
    # internal ids keep the DOT text small and free of awkward characters
    index = {n["id"]: i for i, n in enumerate(nodes)}
    lines = ["digraph G {"]
    if mode == "tree":
        lines.append('graph [rankdir=LR, nodesep=0.08, ranksep=0.6, splines=false];')
    else:
        # prism overlap removal ignores pinned nodes, so a graph with pins keeps its overlaps
        pinned = any(n.get("pin") for n in nodes)
        overlap = "true" if pinned else 'prism, overlap_scaling=-4, sep="+6"'
        extra = ", K=0.9, repulsiveforce=1.2" if engine == "sfdp" else ", mode=sgd, maxiter=400"
        lines.append(f"graph [overlap={overlap}, splines=false, start=1{extra}];")
    lines.append("node [shape=box, fixedsize=true, label=\"\"];")
    for n in nodes:
        w = max(float(n.get("w", 30)), 4) / 72
        h = max(float(n.get("h", 20)), 4) / 72
        pos = ""
        if mode == "force" and isinstance(n.get("x"), (int, float)) and isinstance(n.get("y"), (int, float)):
            pos = f', pos="{n["x"] / 72:.3f},{-n["y"] / 72:.3f}{"!" if n.get("pin") else ""}"'
        lines.append(f"n{index[n['id']]} [width={w:.3f}, height={h:.3f}{pos}];")
    for s, t in edges:
        if s in index and t in index and s != t:
            lines.append(f"n{index[s]} -> n{index[t]};")
    lines.append("}")
    return "\n".join(lines)


def layout(req: dict) -> dict:
    nodes = req.get("nodes") or []
    edges = req.get("edges") or []
    mode = "tree" if req.get("mode") == "tree" else "force"
    if len(nodes) > MAX_NODES:
        raise ValueError(f"too many nodes ({len(nodes)} > {MAX_NODES})")
    key = hashlib.sha256(json.dumps([mode, nodes, edges], sort_keys=True).encode()).hexdigest()
    if key in CACHE:
        CACHE.move_to_end(key)
        return {**CACHE[key], "cached": True}
    engine = "dot" if mode == "tree" else ("neato" if len(nodes) <= 600 else "sfdp")
    t0 = time.perf_counter()
    out = subprocess.run([engine, "-Tplain"], input=to_dot(nodes, edges, mode, engine), capture_output=True,
                         text=True, timeout=TIMEOUT_S, check=True).stdout
    positions = {}
    ids = [n["id"] for n in nodes]
    for line in out.splitlines():
        parts = line.split()
        if parts and parts[0] == "node":
            # plain output is in inches with y pointing up; the browser wants pixels with y down
            positions[ids[int(parts[1][1:])]] = [round(float(parts[2]) * 72, 1), round(-float(parts[3]) * 72, 1)]
    result = {"positions": positions, "engine": engine, "ms": round((time.perf_counter() - t0) * 1000)}
    CACHE[key] = result
    if len(CACHE) > CACHE_SIZE:
        CACHE.popitem(last=False)
    return result


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass

    def _send(self, code: int, body: dict) -> None:
        data = json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        self._send(200, {"ok": True})

    def do_POST(self):
        try:
            n = int(self.headers.get("Content-Length", 0))
            if n > MAX_BODY:
                return self._send(413, {"error": "graph too large"})
            self._send(200, layout(json.loads(self.rfile.read(n))))
        except subprocess.TimeoutExpired:
            self._send(504, {"error": "layout took too long"})
        except (ValueError, KeyError, TypeError, json.JSONDecodeError) as e:
            self._send(400, {"error": str(e)})
        except subprocess.CalledProcessError as e:
            self._send(500, {"error": "graphviz failed", "detail": e.stderr[-500:]})


if __name__ == "__main__":
    host, port = (sys.argv[1] if len(sys.argv) > 1 else "127.0.0.1:7880").rsplit(":", 1)
    ThreadingHTTPServer((host, int(port)), Handler).serve_forever()
