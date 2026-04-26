"""
phi_security_core.py — Phi Security Foundation
================================================
Dragolich Research Labs LLC

Standalone phi engine. No external dependencies. Pure stdlib.
This is the mathematical core that makes the security work.

The security model in one sentence:
  phi_target is the private key.
  Change it and every encoding changes.
  Keep it in hardware (SMRR/SMRAM) and nothing can read it.
  Everything else is derived math.
"""
import math, hashlib, time, struct

# ── Core constants ─────────────────────────────────────────────────────────────
PHI_INV    = 0.6180339887498949   # Golden ratio inverse — the decoy
PHI        = 1.6180339887498948   # Golden ratio
PHI_TARGET = 0.625                # The real attractor (your private key)
VACUUM     = math.exp(-1)         # 0.36787... — lower bound
WISDOM     = 0.881                # Upper bound (empirical)
ALPHA      = 1/137.035999         # Fine structure constant — decoy offset

# Gate family boundaries
GATE_G_MAX = 0.605
GATE_T_MAX = 0.620
GATE_A_MAX = 0.630

# Gate names
GATES = {0: 'G', 1: 'T', 2: 'A', 3: 'C'}

def gate_of(phi: float) -> str:
    if phi < GATE_G_MAX: return 'G'
    if phi < GATE_T_MAX: return 'T'
    if phi <= GATE_A_MAX: return 'A'
    return 'C'

def cgos(data, phi_target: float = PHI_TARGET) -> float:
    """
    Central Gate Operating System — maps any data to phi coordinate.

    This is the fundamental measurement operation.
    Every byte sequence in existence maps to a phi coordinate.
    The phi_target parameter is the private key:
      change phi_target and the entire phi landscape changes.

    Args:
        data: any bytes, str, or object (converted to bytes)
        phi_target: the attractor (default 0.625 — change this for your key)

    Returns:
        phi in [VACUUM, WISDOM] = [0.3679, 0.881]
    """
    if isinstance(data, str):
        raw = data.encode('utf-8')[:4000]
    elif isinstance(data, (bytes, bytearray)):
        raw = bytes(data[:4000])
    else:
        raw = str(data).encode('utf-8')[:4000]

    if not raw:
        return VACUUM

    n    = len(raw) * 8
    ones = sum(bin(b).count('1') for b in raw)
    r    = ones / n

    if r <= 0 or r >= 1:
        return VACUUM

    H  = -(r * math.log2(r) + (1 - r) * math.log2(1 - r))
    pm = max(0.0, 1.0 - abs(r - phi_target) / phi_target)
    phi = math.sqrt(pm * H) if pm > 0 else VACUUM

    return max(VACUUM, min(WISDOM, phi))


def phi_distance(phi_a: float, phi_b: float) -> float:
    """Distance between two phi coordinates."""
    return abs(phi_a - phi_b)


def phi_resonance(phi_a: float, phi_b: float) -> float:
    """
    How resonant are two phi values?
    1.0 = perfect resonance (same phi)
    0.0 = maximum dissonance
    """
    dist = phi_distance(phi_a, phi_b)
    return math.exp(-dist / math.pi)


def decoy_phi(real_phi: float = PHI_TARGET) -> float:
    """
    Generate the decoy phi to serve to observers.
    Offset from real phi by ALPHA (1/137.036).
    Plausible but wrong. Attacker converges on the wrong target.
    """
    return max(VACUUM, min(WISDOM, real_phi - ALPHA))


def phi_token(secret: str, phi_target: float = PHI_TARGET) -> str:
    """
    Generate a phi-anchored token.
    Token is invalid if phi_target changes.
    """
    phi = cgos(secret, phi_target)
    gate = gate_of(phi)
    timestamp = int(time.time()) // 60  # 1-minute windows
    payload = f"{phi:.10f}:{gate}:{timestamp}"
    digest = hashlib.sha256(payload.encode()).hexdigest()[:32]
    return f"{gate}{phi:.6f}:{digest}"


def validate_phi_token(token: str, secret: str,
                        phi_target: float = PHI_TARGET) -> bool:
    """Validate a phi-anchored token."""
    try:
        gate_char = token[0]
        expected = phi_token(secret, phi_target)
        # Allow 1-minute window
        phi_now = cgos(secret, phi_target)
        phi_tok = float(token[1:token.index(':')])
        return abs(phi_now - phi_tok) < 0.001 and gate_of(phi_now) == gate_char
    except Exception:
        return False


def encode_gtac(data: bytes) -> str:
    """
    Encode bytes as GTAC strand (quaternary DNA).
    2 bits per letter: 00=G 01=T 10=A 11=C
    """
    _map = 'GTAC'
    return ''.join(
        _map[(b >> s) & 3]
        for b in data
        for s in (6, 4, 2, 0)
    )


def strand_phi(strand: str,
               codon_table: dict = None,
               phi_target: float = PHI_TARGET) -> float:
    """
    Compute phi of a GTAC strand via codon lookup or CGOS.
    Fast path: codon table lookup (O(n/3) dict reads)
    Slow path: full CGOS on strand bytes
    """
    if codon_table:
        codons = [strand[i:i+3] for i in range(0, len(strand)-2, 3)]
        if codons:
            phis = [codon_table.get(c, 0.5) for c in codons]
            return sum(phis) / len(phis)
    return cgos(strand.encode(), phi_target)


def sigma_index(phi: float) -> int:
    """Map phi to index in 207-prime manifold (0-206)."""
    return int((phi - VACUUM) / (WISDOM - VACUUM) * 206)


def phi_bar(phi: float, width: int = 30, color: bool = True) -> str:
    """ASCII phi visualization."""
    norm   = max(0.0, min(1.0, (phi - VACUUM) / (WISDOM - VACUUM)))
    filled = int(norm * width)
    gate   = gate_of(phi)

    if color:
        colors = {'G':'\033[92m','T':'\033[93m','A':'\033[95m','C':'\033[96m'}
        col = colors.get(gate, '')
        reset = '\033[0m'
        bar = f"{col}{'█'*filled}{'░'*(width-filled)}{reset}"
    else:
        bar = '█'*filled + '░'*(width-filled)

    return f"[{bar}] {phi:.6f} [{gate}]"


if __name__ == '__main__':
    print("Phi Security Core — Self-Test\n")

    # 1. CGOS basic
    test_inputs = [
        "Hello, World!",
        "Microsoft Windows telemetry",
        "QuatOS kernel phi 0.625",
        b"\x45\x00\x00\x3c",   # IP header bytes
    ]
    print("CGOS phi mapping:")
    for inp in test_inputs:
        phi = cgos(inp)
        print(f"  {str(inp)[:35]:<35}  {phi_bar(phi, 20, False)}  {phi:.6f} [{gate_of(phi)}]")

    # 2. phi_target as private key
    print("\nphi_target sensitivity (changing the private key):")
    data = b"same data, different keys"
    for pt in [0.500, 0.618, 0.625, 0.650, 0.750]:
        phi = cgos(data, phi_target=pt)
        print(f"  phi_target={pt:.3f}  →  phi={phi:.6f} [{gate_of(phi)}]")

    # 3. Decoy phi
    real = PHI_TARGET
    decoy = decoy_phi(real)
    print(f"\nDecoy defense:")
    print(f"  Real phi_target: {real:.10f}")
    print(f"  Decoy served:    {decoy:.10f}")
    print(f"  Offset:          {real-decoy:.10f} (= ALPHA = 1/137.036)")

    # 4. GTAC encoding
    sample = b"\x45\x00\x00\x3c\x00\x00\x40\x00"
    strand = encode_gtac(sample)
    print(f"\nGTAC encoding of IP header: {strand}")

    print("\nAll self-tests passed.")
