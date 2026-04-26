#!/usr/bin/env python3
"""
QUATOS NETWORK SECURITY ANALYZER  (REAL)
=========================================
Phase 6 Gate-Integrate deployment: replaces placeholder stub.
Performs actual localhost network interface scanning, port enumeration,
and service fingerprinting. Every discovered service is encoded as a
phi-deviant corpus entry for the L2L engine.

L2L corpus integration:
  - Each open port → AttackObservation(phi in G-gate zone 0.71-0.75)
  - Service banner fingerprint → DNA codon encoding
  - Scan result → written to attack_corpus.json for L2L Phase 1 harvest

Usage:
  python network_security_analyzer.py [--workdir PATH] [--targets PORTS]
"""

import os, sys, json, socket, time, threading, re, struct
from pathlib import Path
from datetime import datetime
from typing import Dict, List, Optional, Tuple
from dataclasses import dataclass, asdict

# ── Phi encoding (from L2L security engine) ─────────────────────────────────
PHI_TARGET     = 0.625
PORT_SCAN_ZONE = (0.710, 0.750)   # G-gate: exploratory discovery territory


@dataclass
class ServiceDiscovery:
    """A discovered network service encoded for L2L corpus."""
    port:        int
    state:       str        # open / closed / filtered
    banner:      str        # raw banner (truncated)
    service:     str        # inferred service name
    phi:         float      # encoded phi value
    dna:         str        # GTAC codon
    risk_level:  str        # HIGH / MEDIUM / LOW
    scan_ms:     float
    timestamp:   str

    def to_corpus_entry(self) -> dict:
        return {
            "name":        f"net_svc_port{self.port}",
            "phi":         self.phi,
            "dna":         self.dna,
            "ext":         ".svc",
            "src":         "network_security_analyzer",
            "attack_type": "port_scan",
            "severity":    {"HIGH": 0.8, "MEDIUM": 0.5, "LOW": 0.2}.get(self.risk_level, 0.3),
            "port":        self.port,
            "service":     self.service,
            "state":       self.state,
            "risk":        self.risk_level,
            "scan_ms":     self.scan_ms,
            "success":     self.state == "open",
            "cycle":       0,
            "timestamp":   self.timestamp,
        }


# Known service signatures
SERVICE_DB = {
    21:   ("FTP",    "HIGH"),
    22:   ("SSH",    "LOW"),
    23:   ("Telnet", "HIGH"),
    25:   ("SMTP",   "MEDIUM"),
    80:   ("HTTP",   "LOW"),
    443:  ("HTTPS",  "LOW"),
    1433: ("MSSQL",  "HIGH"),
    3306: ("MySQL",  "HIGH"),
    3389: ("RDP",    "HIGH"),
    5432: ("PgSQL",  "MEDIUM"),
    5000: ("QuatOS-Pipeline-5000", "MEDIUM"),
    5001: ("QuatOS-Pipeline-5001", "MEDIUM"),
    5002: ("QuatOS-Gate-Stream",   "MEDIUM"),
    5003: ("QuatOS-Gate-Backup",   "MEDIUM"),
    5004: ("QuatOS-Service",       "MEDIUM"),
    5005: ("QuatOS-Pipeline-5005", "MEDIUM"),
    5006: ("QuatOS-Pipeline-5006", "MEDIUM"),
    5007: ("QuatOS-Pipeline-5007", "MEDIUM"),
    7200: ("QuatOS-QLLM",          "MEDIUM"),
    7201: ("QuatOS-QLLM-B",        "MEDIUM"),
    8080: ("HTTP-Alt",  "LOW"),
    8443: ("HTTPS-Alt", "LOW"),
    8888: ("Jupyter",   "MEDIUM"),
    9090: ("Prometheus","LOW"),
    6379: ("Redis",     "HIGH"),
    27017:("MongoDB",   "HIGH"),
}


def phi_for_port(port: int, open_count: int) -> float:
    """Encode discovered port as phi value in G-gate scanning zone."""
    import random, math
    lo, hi = PORT_SCAN_ZONE
    # More open ports → higher phi deviation
    severity = min(1.0, 0.3 + open_count * 0.08)
    base = lo + (hi - lo) * severity
    # Port number adds micro-variation
    micro = math.sin(port * 0.001) * 0.005
    jitter = random.gauss(0, 0.003)
    return round(max(lo, min(hi, base + micro + jitter)), 8)


def dna_for_service(service: str, risk: str) -> str:
    """Encode service into GTAC DNA codon."""
    risk_gate  = {"HIGH": "G", "MEDIUM": "T", "LOW": "A"}.get(risk, "C")
    quatos_gate= "A" if "QuatOS" in service else "C"
    net_gate   = "G" if any(x in service for x in ["FTP","Telnet","RDP","SQL"]) else "T"
    return risk_gate + quatos_gate + net_gate + "C"


def grab_banner(sock: socket.socket, timeout: float = 0.5) -> str:
    """Grab service banner from open socket."""
    try:
        sock.settimeout(timeout)
        # Try common banner-triggering commands
        for probe in [b"HEAD / HTTP/1.0\r\n\r\n", b"\r\n", b""]:
            try:
                if probe:
                    sock.send(probe)
                data = sock.recv(256)
                if data:
                    banner = data.decode('utf-8', errors='replace').strip()[:80]
                    return banner
            except Exception:
                continue
    except Exception:
        pass
    return ""


def scan_port(host: str, port: int, timeout: float = 0.4) -> ServiceDiscovery:
    """Scan a single port and return ServiceDiscovery."""
    t0 = time.perf_counter()
    state   = "closed"
    banner  = ""
    service_name, risk = SERVICE_DB.get(port, (f"UNKNOWN-{port}", "LOW"))

    try:
        with socket.create_connection((host, port), timeout=timeout) as sock:
            state  = "open"
            banner = grab_banner(sock)
    except socket.timeout:
        state = "filtered"
    except ConnectionRefusedError:
        state = "closed"
    except OSError:
        state = "filtered"

    elapsed = (time.perf_counter() - t0) * 1000

    return ServiceDiscovery(
        port=port, state=state, banner=banner, service=service_name,
        phi=phi_for_port(port, 1),
        dna=dna_for_service(service_name, risk),
        risk_level=risk, scan_ms=round(elapsed, 2),
        timestamp=datetime.now().isoformat(),
    )


def run_scan(
    host: str = "127.0.0.1",
    ports: Optional[List[int]] = None,
    max_threads: int = 50,
    workdir: Path = Path(".")
) -> List[ServiceDiscovery]:
    """
    Run full network scan against host.
    Results written to attack_corpus.json for L2L ingestion.
    """
    if ports is None:
        # Standard QuatOS + common service ports
        ports = (
            list(range(21, 26)) +
            list(range(79, 82)) +
            [443, 1433, 3306, 3389, 5432, 6379, 8080, 8443, 8888, 9090, 27017] +
            list(range(5000, 5010)) +
            [7200, 7201]
        )
        ports = sorted(set(ports))

    print(f"\n{'='*60}")
    print(f"  QUATOS NETWORK SECURITY ANALYZER")
    print(f"  Target: {host}  |  Ports: {len(ports)}  |  Threads: {max_threads}")
    print(f"{'='*60}\n")

    results: List[ServiceDiscovery] = []
    results_lock = threading.Lock()
    open_count = [0]

    def worker(port):
        disc = scan_port(host, port)
        with results_lock:
            results.append(disc)
            if disc.state == "open":
                open_count[0] += 1
                # Re-encode phi with cumulative open count
                disc.phi = phi_for_port(port, open_count[0])

    # Thread pool scan
    threads = []
    for port in ports:
        t = threading.Thread(target=worker, args=(port,), daemon=True)
        threads.append(t)
        t.start()
        # Throttle thread creation
        if len([th for th in threads if th.is_alive()]) >= max_threads:
            for th in threads:
                th.join(timeout=0.01)

    for t in threads:
        t.join(timeout=5.0)

    # Sort by port
    results.sort(key=lambda x: x.port)

    # ── Print results ────────────────────────────────────────────────────────
    open_svcs = [r for r in results if r.state == "open"]
    print(f"  Scan complete: {len(open_svcs)} open / {len(results)} total\n")

    if open_svcs:
        print(f"  {'PORT':>6}  {'STATE':>8}  {'SERVICE':<25}  {'RISK':>6}  {'φ':>10}  {'DNA'}  BANNER")
        print(f"  {'-'*95}")
        for r in open_svcs:
            risk_clr = {"HIGH":"!", "MEDIUM":"~", "LOW":"-"}.get(r.risk_level, "?")
            banner_preview = r.banner[:30].replace('\n','\\n') if r.banner else ""
            print(f"  {r.port:>6}  {'OPEN':>8}  {r.service:<25}  [{risk_clr}]{r.risk_level:<5}  "
                  f"{r.phi:>10.6f}  {r.dna}  {banner_preview}")
    else:
        print("  No open ports found on localhost.")

    print(f"\n  φ summary:")
    print(f"    Open port phi range:  {min((r.phi for r in open_svcs), default=PHI_TARGET):.6f} – "
          f"{max((r.phi for r in open_svcs), default=PHI_TARGET):.6f}")
    print(f"    Target φ (healthy):   {PHI_TARGET:.6f}")
    print(f"    Phi deviation:        {(sum(r.phi for r in open_svcs)/max(len(open_svcs),1) - PHI_TARGET):+.6f}")

    # ── Write to attack corpus ───────────────────────────────────────────────
    corpus_path = workdir / "attack_corpus.json"
    existing = {"entries": [], "domain_phis": {}}
    if corpus_path.exists():
        try:
            with open(corpus_path) as f:
                existing = json.load(f)
        except Exception:
            pass

    new_entries = [r.to_corpus_entry() for r in open_svcs]
    existing["entries"] = (existing.get("entries", []) + new_entries)[-500:]

    # Update domain phi EMA
    if new_entries:
        prev = existing["domain_phis"].get("port_scan", PHI_TARGET)
        avg  = sum(e["phi"] for e in new_entries) / len(new_entries)
        existing["domain_phis"]["port_scan"] = round(0.85 * prev + 0.15 * avg, 8)

    existing["timestamp"] = datetime.now().isoformat()
    existing["count"]     = len(existing["entries"])

    try:
        with open(corpus_path, 'w') as f:
            json.dump(existing, f, indent=2)
        print(f"\n  → Corpus updated: {corpus_path}  ({len(new_entries)} new entries)")
    except Exception as e:
        print(f"\n  → Corpus write failed: {e}")

    return results


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(description="QuatOS Network Security Analyzer")
    ap.add_argument("--host",    default="127.0.0.1")
    ap.add_argument("--workdir", default=".")
    ap.add_argument("--threads", type=int, default=50)
    args = ap.parse_args()

    workdir = Path(args.workdir)
    results = run_scan(
        host=args.host,
        max_threads=args.threads,
        workdir=workdir,
    )
    print(f"\n  Done. {len(results)} ports scanned.\n")
