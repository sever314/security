#!/usr/bin/env python3
"""
╔══════════════════════════════════════════════════════════════════════════════╗
║                                                                              ║
║         QUATOS PIPELINE SECURITY MIDDLEWARE  v1.0                            ║
║         quatos_pipeline_security.py                                          ║
║                                                                              ║
║   Security layer for Pipeline Servers (:5005/:5006/:5007).                   ║
║   Implements obfuscation, authentication, and QuatOS-native validation.      ║
║                                                                              ║
║   SECURITY MODEL:                                                            ║
║   • HTML is the mask (moving target)                                         ║
║   • Pipeline is the gatekeeper (QuatOS native)                               ║
║   • Bare Metal is the truth (protected)                                      ║
║                                                                              ║
╚══════════════════════════════════════════════════════════════════════════════╝
"""
import os, sys, json, time, hashlib, secrets, logging
from pathlib import Path
from typing import Dict, Optional, Any, Tuple
from dataclasses import dataclass, field
from datetime import datetime, timedelta

# Import QuatOS Core Constants
sys.path.insert(0, str(Path(__file__).parent))
try:
    from quatos_bare_metal import PHI_TARGET, PHI_INV, PHI_INV_SQ, PRECISION
    from quatos_bare_metal import QSTATE_TO_PHI, STATE_NAMES
except ImportError:
    # Fallback constants if core not available
    PHI_TARGET = 0.625
    PHI_INV = 0.6180339887498949
    PHI_INV_SQ = 0.38196601125010515
    PRECISION = 0.00000625
    QSTATE_TO_PHI = [0.0, 1/3, 2/3, 1.0]
    STATE_NAMES = {0: 'G', 1: 'T', 2: 'A', 3: 'C'}

# ── SECURITY CONFIG ───────────────────────────────────────────────────────────
@dataclass
class SecurityConfig:
    version: str = "1.0.0"
    token_expiry_seconds: int = 3600
    rate_limit_per_second: int = 10
    max_payload_size: int = 1024 * 1024  # 1MB
    localhost_only: bool = True
    obfuscation_level: int = 2  # 0=None, 1=Phi-map, 2=Phi-map+Noise
    log_level: str = "INFO"

# ── TOKEN MANAGER ─────────────────────────────────────────────────────────────
class TokenManager:
    """
    Manages authentication tokens for HTML ↔ Pipeline communication.
    Integrates with quatos_wallet_api.py (:5007) conceptually.
    """
    def __init__(self, workdir: Path):
        self.workdir = workdir
        self.tokens: Dict[str, Dict] = {}
        self.token_file = workdir / 'auth_tokens.json'
        self._load_tokens()
    
    def _load_tokens(self):
        if self.token_file.exists():
            try:
                with open(self.token_file, 'r') as f:
                    self.tokens = json.load(f)
                # Clean expired
                now = time.time()
                self.tokens = {k: v for k, v in self.tokens.items() 
                              if v.get('expires', 0) > now}
            except Exception:
                self.tokens = {}
    
    def _save_tokens(self):
        try:
            tmp = self.token_file.with_suffix('.tmp')
            with open(tmp, 'w') as f:
                json.dump(self.tokens, f, indent=2)
            os.replace(tmp, self.token_file)
        except Exception:
            pass
    
    def issue_token(self, client_id: str, scope: str = 'read') -> str:
        """Issue a new time-limited token."""
        token = secrets.token_urlsafe(32)
        expires = time.time() + 3600  # 1 hour
        self.tokens[token] = {
            'client_id': client_id,
            'scope': scope,
            'issued': time.time(),
            'expires': expires,
            'requests': 0
        }
        self._save_tokens()
        return token
    
    def validate_token(self, token: str) -> Tuple[bool, Optional[str]]:
        """Validate token and return scope if valid."""
        if token not in self.tokens:
            return False, None
        tok_data = self.tokens[token]
        if tok_data['expires'] < time.time():
            del self.tokens[token]
            self._save_tokens()
            return False, None
        # Rate limit check
        tok_data['requests'] = tok_data.get('requests', 0) + 1
        if tok_data['requests'] > 1000:  # Max requests per token
            del self.tokens[token]
            self._save_tokens()
            return False, None
        self._save_tokens()
        return True, tok_data.get('scope', 'read')
    
    def revoke_token(self, token: str):
        if token in self.tokens:
            del self.tokens[token]
            self._save_tokens()

# ── DATA OBFUSCATOR ───────────────────────────────────────────────────────────
class DataObfuscator:
    """
    Transforms raw hardware data into Phi-mapped metrics for HTML display.
    Ensures the HTML never sees raw memory addresses or sensitive hardware state.
    """
    def __init__(self, config: SecurityConfig):
        self.config = config
        self._noise_seed = secrets.randbelow(10000)
    
    def obfuscate_hw_state(self, raw_state: Dict) -> Dict:
        """Transform raw hardware state for public consumption."""
        if not raw_state:
            return {}
        
        safe_state = {}
        
        # CPU/MEM → Phi-normalized values (0-1 range based on golden ratio)
        cpu_raw = raw_state.get('cpu_pct', 0)
        mem_raw = raw_state.get('mem_pct', 0)
        
        # Map to Phi scale (0.382 ideal CPU, 0.618 ideal MEM)
        safe_state['cpu_phi'] = round(min(1.0, max(0.0, cpu_raw / 100.0)), 4)
        safe_state['mem_phi'] = round(min(1.0, max(0.0, mem_raw / 100.0)), 4)
        
        # Add obfuscation noise if level > 1
        if self.config.obfuscation_level >= 2:
            noise = (hash(str(time.time()) + str(self._noise_seed)) % 100) / 10000.0
            safe_state['cpu_phi'] = round(safe_state['cpu_phi'] + noise, 4)
            safe_state['mem_phi'] = round(safe_state['mem_phi'] - noise, 4)
        
        # Temperature → Coherence metric (not raw degrees)
        temp_raw = raw_state.get('temp_cpu', 0)
        if temp_raw > 0:
            # Map 30-90°C to 0-1 coherence
            coherence = 1.0 - abs(temp_raw - 38.2) / 50.0
            safe_state['thermal_coherence'] = round(max(0.0, min(1.0, coherence)), 4)
        else:
            safe_state['thermal_coherence'] = 0.5
        
        # Quaternary State → Safe string (G/T/A/C)
        qstate = raw_state.get('qstate', 2)
        safe_state['gate_state'] = STATE_NAMES.get(qstate, 'A')
        safe_state['gate_phi'] = QSTATE_TO_PHI[qstate]
        
        # Phi Suggestion → Already safe (it's the target)
        safe_state['phi_suggestion'] = round(raw_state.get('phi_suggestion', PHI_TARGET), 8)
        safe_state['phi_delta'] = round(safe_state['phi_suggestion'] - PHI_TARGET, 8)
        
        # Metadata → Sanitized
        safe_state['timestamp'] = datetime.now().isoformat()
        safe_state['version'] = self.config.version
        
        # NEVER expose: MSR values, raw cycles, memory addresses, process lists
        
        return safe_state
    
    def obfuscate_l2l_state(self, raw_state: Dict) -> Dict:
        """Transform L2L engine state for public consumption."""
        if not raw_state:
            return {}
        
        safe_state = {}
        
        # Strategy → Safe string
        safe_state['strategy'] = raw_state.get('strategy', 'bootstrap')
        
        # Gate Bias → Normalized
        bias = raw_state.get('gate_bias', {'G':0.25, 'T':0.25, 'A':0.25, 'C':0.25})
        safe_state['gate_bias'] = {k: round(v, 3) for k, v in bias.items()}
        
        # Phi → Safe
        safe_state['system_phi'] = round(raw_state.get('system_phi', PHI_TARGET), 8)
        safe_state['delta'] = round(raw_state.get('delta', 0.0), 8)
        
        # Capabilities → Count only (not details)
        caps = raw_state.get('capabilities', [])
        safe_state['capability_count'] = len(caps)
        
        safe_state['timestamp'] = datetime.now().isoformat()
        
        return safe_state

# ── SECURITY MIDDLEWARE ───────────────────────────────────────────────────────
class PipelineSecurityMiddleware:
    """
    Main security middleware for Pipeline Servers.
    Wraps API endpoints with auth, rate limiting, and obfuscation.
    """
    def __init__(self, workdir: Path, config: Optional[SecurityConfig] = None):
        self.workdir = workdir
        self.config = config or SecurityConfig()
        self.token_manager = TokenManager(workdir)
        self.obfuscator = DataObfuscator(self.config)
        self.rate_limit_window: Dict[str, list] = {}
        self.logger = logging.getLogger('quatos.security')
        
        # Load state file paths
        self.state_files = {
            'hw': workdir / 'hw_state.json',
            'gate': workdir / 'gate_state.json',
            'l2l': workdir / 'l2l_session_state.json',
            'agent': workdir / 'agent_state.json',
            'attractor': workdir / 'attractor_state.json'
        }
        
        self.logger.info(f"PipelineSecurityMiddleware initialized | workdir={workdir}")
    
    def check_rate_limit(self, client_id: str) -> bool:
        """Enforce rate limiting per client."""
        now = time.time()
        if client_id not in self.rate_limit_window:
            self.rate_limit_window[client_id] = []
        
        # Clean old entries
        self.rate_limit_window[client_id] = [
            t for t in self.rate_limit_window[client_id] 
            if now - t < 1.0
        ]
        
        if len(self.rate_limit_window[client_id]) >= self.config.rate_limit_per_second:
            return False
        
        self.rate_limit_window[client_id].append(now)
        return True
    
    def validate_request(self, headers: Dict, client_ip: str) -> Tuple[bool, Optional[str]]:
        """Validate incoming request (auth + rate limit + IP)."""
        # Localhost check
        if self.config.localhost_only and client_ip not in ['127.0.0.1', '::1', 'localhost']:
            self.logger.warning(f"Non-localhost access attempt: {client_ip}")
            return False, "Forbidden"
        
        # Rate limit
        if not self.check_rate_limit(client_ip):
            return False, "Rate Limit Exceeded"
        
        # Token auth (optional for read, required for write)
        auth_header = headers.get('Authorization', '')
        if auth_header.startswith('Bearer '):
            token = auth_header[7:]
            valid, scope = self.token_manager.validate_token(token)
            if not valid:
                return False, "Invalid Token"
            return True, scope
        
        # No token = read-only public access (obfuscated data only)
        return True, "public"
    
    def get_safe_state(self, state_type: str) -> Optional[Dict]:
        """Read state file and return obfuscated version."""
        state_file = self.state_files.get(state_type)
        if not state_file or not state_file.exists():
            return None
        
        try:
            with open(state_file, 'r') as f:
                raw_state = json.load(f)
            
            # Obfuscate based on type
            if state_type == 'hw':
                return self.obfuscator.obfuscate_hw_state(raw_state)
            elif state_type == 'l2l':
                return self.obfuscator.obfuscate_l2l_state(raw_state)
            else:
                # Generic sanitization
                safe = {}
                for k, v in raw_state.items():
                    if not k.startswith('_') and not k.endswith('_raw'):
                        if isinstance(v, (int, float, str, bool)):
                            safe[k] = v
                safe['timestamp'] = datetime.now().isoformat()
                return safe
        except Exception as e:
            self.logger.error(f"State read error: {e}")
            return None
    
    def issue_auth_token(self, client_id: str) -> str:
        """Issue a new auth token (called by Wallet API)."""
        return self.token_manager.issue_token(client_id)
    
    def log_access(self, client_ip: str, endpoint: str, status: str):
        """Log access attempt for audit."""
        self.logger.info(f"ACCESS | {client_ip} | {endpoint} | {status}")

# ── STANDALONE TEST ───────────────────────────────────────────────────────────
if __name__ == '__main__':
    logging.basicConfig(level=logging.INFO, format='%(asctime)s [%(name)s] %(message)s')
    workdir = Path('.')
    middleware = PipelineSecurityMiddleware(workdir)
    
    print("QUATOS Pipeline Security Middleware Test")
    print("=" * 50)
    
    # Test token issuance
    token = middleware.issue_auth_token('test_client')
    print(f"Token issued: {token[:20]}...")
    
    # Test validation
    valid, scope = middleware.validate_request({'Authorization': f'Bearer {token}'}, '127.0.0.1')
    print(f"Token valid: {valid} | Scope: {scope}")
    
    # Test obfuscation
    raw_hw = {'cpu_pct': 45.2, 'mem_pct': 62.1, 'temp_cpu': 42.0, 'qstate': 2, 'phi_suggestion': 0.624}
    safe_hw = middleware.obfuscator.obfuscate_hw_state(raw_hw)
    print(f"Raw HW: {raw_hw}")
    print(f"Safe HW: {safe_hw}")
    
    print("=" * 50)
    print("Security Middleware Ready")