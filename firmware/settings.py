# Parses the shared root .env (copied to the device by `make deploy`).
# Defaults + warning if the file is missing.

_FILE = ".env"


def _load(path=_FILE):
    cfg = {}
    try:
        with open(path) as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#"):
                    continue
                if "=" not in line:
                    continue
                key, _, value = line.partition("=")
                key = key.strip()
                value = value.strip()
                # strip optional surrounding quotes
                if len(value) >= 2 and value[0] == value[-1] and value[0] in (
                    "'",
                    '"',
                ):
                    value = value[1:-1]
                cfg[key] = value
    except OSError:
        print("[settings] WARNING: %s not found on device; using defaults" % _FILE)
    return cfg


_cfg = _load()

# --- Wi-Fi ---
WIFI_SSID = _cfg.setdefault("WIFI_SSID", "changeme-ssid")
WIFI_PASS = _cfg.setdefault("WIFI_PASS", "changeme-pass")

# --- Backend server ---
SERVER_HOST = _cfg.setdefault("SERVER_HOST", "192.168.1.2")
SERVER_PORT = int(_cfg.setdefault("SERVER_PORT", "5000"))

# --- Security (Phase 3) ---
API_KEY = _cfg.setdefault("API_KEY", "replace-with-a-long-random-string")

# --- Sampling (server may override via ACK) ---
SAMPLE_BUFFER_SIZE = int(_cfg.setdefault("SAMPLE_BUFFER_SIZE", "10"))
SAMPLE_INTERVAL = float(_cfg.setdefault("SAMPLE_INTERVAL", "0.5"))
HEIGHT_ASL = float(_cfg.setdefault("HEIGHT_ASL", "15"))
