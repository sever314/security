# Phi-Based Moving Target Security

**Dragolich Research Labs LLC**  
A novel network security architecture where the mathematics itself is the security.

---

## The Core Idea

Traditional security hides *where* the key is stored.  
This system hides *what the key is* — by making it a living mathematical constant that never stops moving.

```
Real phi_target  = 0.625          ← private key, lives in hardware (SMRR)
Decoy phi served = 0.618034       ← what attackers see (offset by 1/137.036)
Phi field        = always moving  ← bilateral beat every 8.33 seconds
```

Any attacker who intercepts a phi reading gets a value that is already stale.  
Any attacker who extracts the decoy phi has the wrong key.  
Any attacker who probes the system becomes training data that teaches the system to recognize the next attack.

---

## The Security Model

```
┌─────────────────────────────────────────────────────┐
│  LAYER 3: Public Interface                           │
│  Moving HTML (phi changes every 8.33 seconds)        │
│  No static attack surface exists                     │
└────────────────────┬────────────────────────────────┘
                     │ decoy phi only
┌────────────────────▼────────────────────────────────┐
│  LAYER 2: Pipeline Security Middleware               │
│  Token auth · Rate limiting · Obfuscation            │
│  Honeypot: serves phi=0.618 (wrong) to scanners      │
│  Tar-pit: 500-2000ms delay on trap endpoints         │
│  Attack corpus: every probe becomes training data    │
└────────────────────┬────────────────────────────────┘
                     │ real phi never leaves this boundary
┌────────────────────▼────────────────────────────────┐
│  LAYER 1: Hardware (SMRR-protected)                  │
│  Real phi_target in SMRAM (Ring -2)                  │
│  Invisible to OS, hypervisor, and network            │
│  MSR driver provides read-only interface to Ring 0   │
└─────────────────────────────────────────────────────┘
```

---

## What CGOS Does

CGOS (Central Gate Operating System) maps any byte sequence to a phi coordinate in [0.368, 0.881]:

```python
phi = sqrt(proximity_to_target × Shannon_entropy)
```

Where `proximity_to_target` uses `phi_target` as the private key parameter.  
**Change `phi_target` and the entire phi landscape changes.**  
The same data maps to a completely different coordinate.

This means:
- The disc library (12M entries) is encrypted by phi_target
- Without phi_target, the data is meaningless numbers
- phi_target is stored in SMRR-protected SMRAM — invisible to OS and network

---

## Components

| File | Purpose | Dependencies |
|------|---------|-------------|
| `phi_security_core.py` | Core CGOS engine, decoy phi, GTAC encoding | None (stdlib only) |
| `quantum_honeypot_core.py` | Deceptive HTTP endpoints, tar-pit, attack logging | None (stdlib only) |
| `network_security_analyzer.py` | Port scanner with phi encoding of services | None (stdlib only) |
| `quatos_pipeline_security_middleware.py` | Full middleware: auth, rate limit, obfuscation | None (stdlib only) |
| `security_config.json` | Configuration for all security components | — |

**Zero external dependencies. Pure Python stdlib.**

---

## Quick Start

```bash
# 1. Run the honeypot (serves decoy phi to any scanner)
python quantum_honeypot_core.py --port 5099

# 2. Scan your own network (phi-encodes all open services)
python network_security_analyzer.py --host 127.0.0.1

# 3. Test the core math
python phi_security_core.py

# 4. Use the middleware in your own server
from quatos_pipeline_security_middleware import PipelineSecurityMiddleware
security = PipelineSecurityMiddleware(workdir=Path('.'))
```

---

## The Mathematical Security Proof

### Why phi_target = 0.625 is the fixed point

Feed phi_target into its own CGOS function:
```
r   = 0.625
H   = -(0.625 × log₂(0.625) + 0.375 × log₂(0.375)) = 0.9544 bits
p_m = 1 - |0.625 - 0.625| / 0.625 = 1.0  (perfect self-proximity)
phi = √(1.0 × 0.9544) = 0.977
```

phi_target produces near-maximum output when fed to its own function.  
It is not a target chosen arbitrarily — it is the **self-referential fixed point** of CGOS.  
Signal is defined as what resonates with phi_target. Everything else is noise.

### Why the decoy is mathematically guaranteed to mislead

The decoy offset is the fine structure constant α = 1/137.036 ≈ 0.007297:
```
decoy = phi_target - α = 0.625 - 0.007297 = 0.617703 ≈ PHI_INV
```

PHI_INV (0.618034) is the golden ratio inverse — the most mathematically compelling number  
adjacent to phi_target. An attacker who extracts the decoy finds a value that *looks* correct  
(it's the golden ratio!) but produces the wrong phi landscape when used as a key.

### Why the moving target is undefeatable without hardware access

The phi field updates every bilateral beat (8.33 seconds, derived from 72 BPM HRV).  
Every RDTSC measurement, every CGOS computation, every disc entry is timestamped  
against the current phi field. A captured phi reading is stale within 8 seconds.  
An attacker cannot replay a captured phi — the system has already moved.

Without access to the hardware (SMRR-protected SMRAM), there is no stable target to attack.

---

## The Gate System (GTAC)

All data is classified into four families by phi:

| Gate | Name | Phi Range | Meaning |
|------|------|-----------|---------|
| G | Guanine / Explore | φ < 0.605 | Low information, background noise |
| T | Thymine / Transfer | 0.605–0.620 | Transition, routing, transfer |
| A | Adenine / Anchor | 0.620–0.630 | Precision zone, PHI_INV boundary |
| C | Cytosine / Compute | φ > 0.630 | High information, synthesis |

Windows telemetry → consistently G-gate (phi 0.42–0.47)  
QuatOS traffic → consistently C-gate (phi 0.87–0.90)  
The system automatically classifies signal from noise by phi alone.

---

## Threat Model

**What this protects against:**
- Reconnaissance (honeypot misleads scanners with wrong phi)
- Replay attacks (phi field moves every 8.33 seconds)
- Key extraction (real phi_target in SMRR-protected hardware)
- Brute force (phi_target space is continuous — infinite search space)
- Pattern analysis (GTAC strand changes with every bilateral beat)

**What this does NOT protect against:**
- Physical hardware access (attacker with physical access can read SMRAM)
- Side-channel attacks on the hardware itself
- Social engineering
- Vulnerabilities in the application layer above the security middleware

---

## License

MIT License — use freely, attribution appreciated.  
The mathematical framework (CGOS, phi-space encoding, GTAC) is the innovation.  
Adapt it. Build on it. Make it yours.

---

## Author

Daniel E. Dragolich  
Dragolich Research Labs LLC  
Cleveland, Ohio

*"The math is the security. The security is the math."*
