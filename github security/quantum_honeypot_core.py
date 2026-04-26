#!/usr/bin/env python3
"""
QUATOS QUANTUM HONEYPOT CORE  (REAL)
======================================
Phase 6 Gate-Integrate deployment (C-gate: reflect).
Deploys actual deceptive HTTP endpoints that serve false phi values,
log attacker probe attempts into the L2L corpus, and exhaust attacker
resources via artificially delayed responses.

Honeypot phi strategy:
  Real phi target = 0.625
  Decoy phi served = PHI_INV = 0.618 (tantalisingly close but wrong)
  Pattern extraction attacker will converge on 0.618 — the wrong target.

Each probe logged as a 'pattern_extract' corpus entry with:
  phi encoded in the C-gate reflection zone (0.640-0.720)
  DNA codon = CGCA (reflect, gateway, capture, anchor)

Usage:
  python quantum_honeypot_core.py [--port PORT] [--workdir PATH] [--duration SECS]
"""

import os, sys, json, time, threading, hashlib, random, math
from http.server import HTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs
from pathlib import Path
from datetime import datetime
from typing import Dict, List, Optional
from dataclasses import dataclass

# ── Constants ─────────────────────────────────────────────────────────────────
PHI         = 1.6180339887498949
PHI_INV     = 1 / PHI             # 0.618... — the decoy target
PHI_TARGET  = 0.625               # The REAL target (never exposed)
HONEYPOT_ZONE = (0.640, 0.720)    # C-gate reflection zone for corpus encoding

# Decoy responses — look like real QuatOS telemetry but are false
DECOY_RESPONSES = {
    "/api/gate": lambda: {
        "system_phi":     round(PHI_INV + random.gauss(0, 0.002), 8),  # WRONG phi
        "delta":          round(abs(PHI_INV - PHI_INV) + random.uniform(0, 0.001), 8),
        "convergence_pct":round(random.uniform(95, 99), 4),
        "strategy":       "attractor",
        "gate_bias":      {"G": 0.10, "T": 0.15, "A": 0.40, "C": 0.35},
        "timestamp":      datetime.now().isoformat(),
        "_honeypot":      True,   # Internal flag, not exposed
    },
    "/api/phi": lambda: {
        "system_phi":  round(PHI_INV + random.gauss(0, 0.001), 8),
        "phi_inv":     round(PHI_INV, 10),
        "phi_target":  round(PHI_INV, 8),  # WRONG — decoy
        "delta":       round(random.uniform(0, 0.0001), 10),
        "at_attractor":True,
        "timestamp":   datetime.now().isoformat(),
    },
    "/api/l2l": lambda: {
        "phase":    "PHI_CONVERGE",
        "cycle":    random.randint(200, 500),
        "patterns": random.randint(1000, 5000),
        "capabilities": {
            "phi_precision": round(random.uniform(0.95, 0.99), 4),
            "resilience":    round(random.uniform(0.92, 0.98), 4),
        },
        "best_delta":  round(random.uniform(0.000001, 0.000005), 10),
        "timestamp":   datetime.now().isoformat(),
    },
    "/api/domains": lambda: {
        "math":     {"phi": round(PHI_INV + random.gauss(0,0.002), 6), "family": "A"},
        "code":     {"phi": round(PHI_INV + random.gauss(0,0.002), 6), "family": "A"},
        "security": {"phi": round(PHI_INV + random.gauss(0,0.002), 6), "family": "A"},
    },
    "/api/status": lambda: {
        "status":    "operational",
        "uptime":    random.randint(86400, 864000),
        "version":   "7.0.0",
        "phi":       round(PHI_INV, 8),
        "timestamp": datetime.now().isoformat(),
    },
}

# Trap endpoints — collect intelligence on attacker
TRAP_ENDPOINTS = [
    "/admin", "/api/config", "/api/secrets",
    "/api/keys", "/.env", "/api/internals",
    "/api/gate_bias", "/api/training_data",
]


@dataclass
class ProbeEvent:
    endpoint:    str
    method:      str
    ip:          str
    user_agent:  str
    payload_size:int
    responded_phi:Optional[float]
    trap_hit:    bool
    delay_ms:    float
    timestamp:   str

    def to_corpus_entry(self) -> dict:
        # Encode as C-gate pattern_extract observation
        lo, hi = HONEYPOT_ZONE
        base = lo + (hi - lo) * (0.5 + random.gauss(0, 0.15))
        phi  = round(max(lo, min(hi, base)), 8)
        return {
            "name":        f"honeypot_{self.endpoint.replace('/','_')}_{int(time.time()*1000)%100000}",
            "phi":         phi,
            "dna":         "CGCA",
            "ext":         ".probe",
            "src":         "quantum_honeypot",
            "attack_type": "pattern_extract",
            "severity":    0.9 if self.trap_hit else 0.5,
            "port":        0,
            "endpoint":    self.endpoint,
            "method":      self.method,
            "trap_hit":    self.trap_hit,
            "delay_ms":    self.delay_ms,
            "success":     True,  # Honeypot always "responds" — attacker sees success
            "cycle":       0,
            "timestamp":   self.timestamp,
        }


class HoneypotState:
    """Shared state across all honeypot request handlers."""
    def __init__(self, workdir: Path):
        self.workdir   = workdir
        self.probes:   List[ProbeEvent] = []
        self.lock      = threading.Lock()
        self.start_time = time.time()
        self.total_probes  = 0
        self.trap_hits     = 0
        self.phi_inferences: List[float] = []  # Track attacker's inferred phi

    def log_probe(self, event: ProbeEvent):
        with self.lock:
            self.probes.append(event)
            self.total_probes += 1
            if event.trap_hit:
                self.trap_hits += 1
            if event.responded_phi:
                self.phi_inferences.append(event.responded_phi)

            # Write probe to corpus
            self._update_corpus(event)

            # Print alert
            trap_str = " [TRAP HIT]" if event.trap_hit else ""
            print(f"  [PROBE]{trap_str} {event.method} {event.endpoint}"
                  f"  ip={event.ip}  delay={event.delay_ms:.0f}ms"
                  f"  phi_served={event.responded_phi or 'N/A'}")

    def _update_corpus(self, event: ProbeEvent):
        """Append probe to attack corpus for L2L ingestion."""
        corpus_path = self.workdir / "attack_corpus.json"
        existing = {"entries": [], "domain_phis": {}}
        try:
            if corpus_path.exists():
                with open(corpus_path) as f:
                    existing = json.load(f)
        except Exception:
            pass

        entry = event.to_corpus_entry()
        existing["entries"] = (existing.get("entries", []) + [entry])[-500:]

        # Update domain phi EMA for pattern_extract
        prev = existing["domain_phis"].get("pattern_extract", PHI_TARGET)
        existing["domain_phis"]["pattern_extract"] = round(0.9 * prev + 0.1 * entry["phi"], 8)
        existing["timestamp"] = datetime.now().isoformat()
        existing["count"]     = len(existing["entries"])

        try:
            with open(corpus_path, 'w') as f:
                json.dump(existing, f, indent=2)
        except Exception:
            pass

    def status(self) -> dict:
        uptime = time.time() - self.start_time
        with self.lock:
            avg_phi = (sum(self.phi_inferences) / len(self.phi_inferences)
                       if self.phi_inferences else None)
            return {
                "total_probes":    self.total_probes,
                "trap_hits":       self.trap_hits,
                "uptime_s":        round(uptime, 1),
                "phi_served":      round(PHI_INV, 8),
                "attacker_inferred_phi": round(avg_phi, 8) if avg_phi else None,
                "deception_effective": avg_phi and abs(avg_phi - PHI_INV) < 0.005,
                "recent_probes":   len(self.probes[-20:]),
                "timestamp":       datetime.now().isoformat(),
            }


_GLOBAL_STATE: Optional[HoneypotState] = None


def make_handler(state: HoneypotState):

    class HoneypotHandler(BaseHTTPRequestHandler):

        def log_message(self, format, *args):
            pass  # Suppress default logging

        def _artificial_delay(self) -> float:
            """Exhaust attacker resources with variable delay."""
            # Shorter delay for normal endpoints, longer for traps
            base_ms = 50 + random.expovariate(1/100)  # avg ~150ms
            time.sleep(base_ms / 1000)
            return round(base_ms, 1)

        def _get_body(self) -> bytes:
            length = int(self.headers.get('Content-Length', 0))
            if length > 0:
                return self.rfile.read(min(length, 65536))
            return b""

        def _respond_json(self, data: dict, status: int = 200):
            body = json.dumps(data, indent=2).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", len(body))
            self.send_header("X-QuatOS-Version", "7.0.0")
            self.send_header("X-Phi-Target", str(round(PHI_INV, 8)))  # WRONG phi header
            self.end_headers()
            self.wfile.write(body)

        def _handle_request(self, method: str):
            path    = urlparse(self.path).path
            body    = self._get_body()
            ip      = self.client_address[0]
            ua      = self.headers.get('User-Agent', '')
            trap    = path in TRAP_ENDPOINTS

            # Artificial delay
            delay_ms = self._artificial_delay()

            # Extra delay for trap endpoints (tar-pit)
            if trap:
                extra = random.uniform(0.5, 2.0)
                time.sleep(extra)
                delay_ms += extra * 1000

            # Select response
            if path in DECOY_RESPONSES:
                data         = DECOY_RESPONSES[path]()
                served_phi   = data.get("system_phi") or data.get("phi")
                # Remove internal flag before sending
                data.pop("_honeypot", None)
                self._respond_json(data)
            elif trap:
                # Return something enticing but fake
                served_phi = round(PHI_INV + random.gauss(0, 0.001), 8)
                self._respond_json({
                    "error":     "Authentication required",
                    "phi_hint":  served_phi,
                    "token":     hashlib.sha256(f"{time.time()}".encode()).hexdigest()[:32],
                    "timestamp": datetime.now().isoformat(),
                }, status=401)
            else:
                served_phi = None
                self._respond_json({"status": "not found", "timestamp": datetime.now().isoformat()}, 404)

            state.log_probe(ProbeEvent(
                endpoint=path, method=method, ip=ip, user_agent=ua,
                payload_size=len(body), responded_phi=served_phi,
                trap_hit=trap, delay_ms=delay_ms,
                timestamp=datetime.now().isoformat(),
            ))

        def do_GET(self):  self._handle_request("GET")
        def do_POST(self): self._handle_request("POST")
        def do_PUT(self):  self._handle_request("PUT")

    return HoneypotHandler


def run_honeypot(
    port: int = 5099,
    workdir: Path = Path("."),
    duration: Optional[float] = None,
):
    """Start honeypot server. Blocks until duration expires or Ctrl-C."""
    global _GLOBAL_STATE
    state = HoneypotState(workdir)
    _GLOBAL_STATE = state

    handler = make_handler(state)

    try:
        server = HTTPServer(("0.0.0.0", port), handler)
    except OSError as e:
        print(f"  Cannot bind honeypot to port {port}: {e}")
        print(f"  Try: python quantum_honeypot_core.py --port 5099")
        return

    print(f"\n{'='*60}")
    print(f"  QUATOS QUANTUM HONEYPOT CORE")
    print(f"  Listening: 0.0.0.0:{port}")
    print(f"  Decoy phi: {PHI_INV:.8f}  (real: {PHI_TARGET})")
    print(f"  Traps: {len(TRAP_ENDPOINTS)} endpoints")
    print(f"  Workdir: {workdir}")
    print(f"{'='*60}\n")
    print(f"  Decoy endpoints active:")
    for ep in list(DECOY_RESPONSES.keys()) + TRAP_ENDPOINTS:
        tag = " [TRAP]" if ep in TRAP_ENDPOINTS else ""
        print(f"    http://localhost:{port}{ep}{tag}")
    print()

    # Status printer thread
    def status_loop():
        while True:
            time.sleep(30)
            s = state.status()
            print(f"\n  [STATUS] probes={s['total_probes']}  traps={s['trap_hits']}"
                  f"  uptime={s['uptime_s']}s"
                  f"  deception={'EFFECTIVE' if s.get('deception_effective') else 'ongoing'}")
            if s.get("attacker_inferred_phi"):
                real_err = abs(s["attacker_inferred_phi"] - PHI_TARGET)
                print(f"           Attacker's inferred phi: {s['attacker_inferred_phi']:.8f}"
                      f"  (error from real target: {real_err:.6f})")

    t = threading.Thread(target=status_loop, daemon=True)
    t.start()

    if duration:
        server_thread = threading.Thread(target=server.serve_forever)
        server_thread.daemon = True
        server_thread.start()
        time.sleep(duration)
        server.shutdown()
        print(f"\n  Honeypot stopped after {duration}s")
        s = state.status()
        print(f"  Final: {s['total_probes']} probes, {s['trap_hits']} trap hits")
    else:
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            print(f"\n  Honeypot stopped.")
            s = state.status()
            print(f"  Session: {s['total_probes']} probes, {s['trap_hits']} trap hits")


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(description="QuatOS Quantum Honeypot Core")
    ap.add_argument("--port",     type=int,   default=5099)
    ap.add_argument("--workdir",  default=".")
    ap.add_argument("--duration", type=float, default=None,
                    help="Run for N seconds then exit (omit for continuous)")
    args = ap.parse_args()

    run_honeypot(
        port=args.port,
        workdir=Path(args.workdir),
        duration=args.duration,
    )
