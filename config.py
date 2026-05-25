import json
import os
import logging

log = logging.getLogger(__name__)

CONFIG_PATH = os.environ.get("CONFIG_PATH", "clients.json")
_cache = None
_mtime = None


def normalize_phone(number: str) -> str:
    """Normalize Australian phone to E.164 (+61XXXXXXXXX)."""
    if not number:
        return number
    n = number.strip().replace(" ", "").replace("-", "").replace("(", "").replace(")", "")
    if n.startswith("0"):
        return "+61" + n[1:]
    return n


def _load() -> dict:
    global _cache, _mtime
    try:
        mtime = os.path.getmtime(CONFIG_PATH)
        if _cache is None or mtime != _mtime:
            with open(CONFIG_PATH) as f:
                _cache = json.load(f)
            _mtime = mtime
            log.info(f"Config loaded: {len(_cache['clients'])} clients")
    except Exception as e:
        log.error(f"Config load failed: {e}")
        if _cache is None:
            raise
    return _cache


def get_client_by_twilio_number(number: str) -> dict | None:
    n = normalize_phone(number)
    for c in _load()["clients"]:
        if normalize_phone(c["twilio_number"]) == n:
            return c
    return None


def get_client_by_tradie_mobile(number: str) -> dict | None:
    n = normalize_phone(number)
    for c in _load()["clients"]:
        if normalize_phone(c["tradie_mobile"]) == n:
            return c
    return None


def get_client_by_id(client_id: str) -> dict | None:
    for c in _load()["clients"]:
        if c["id"] == client_id:
            return c
    return None


def get_all_clients() -> list:
    return _load()["clients"]
