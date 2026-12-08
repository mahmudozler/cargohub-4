import hashlib
import hmac
import json
import os

_ROOT = os.path.abspath(
    os.path.join(os.path.dirname(__file__), "..", "..", "data")
)

ROOT_PATH = _ROOT + os.sep


def _load_users():
    """Leest alle gebruikers uit user.json."""
    with open(ROOT_PATH + "user.json", "r", encoding="utf-8") as f:
        return json.load(f)


def hash_key(api_key):
    """Geeft de hsah van een API key."""
    return hashlib.sha256(api_key.encode("utf-8")).hexdigest()


def get_user(api_key):
    """Zoekt de gebruiker bij deze API key door de hashes te vergelijken."""
    if not api_key:
        return None
    key_hash = hash_key(api_key)
    for user in _load_users():
        if hmac.compare_digest(user["api_key_hash"], key_hash):
            return user
    return None

def has_access(user, paths, method):
    """Geeft True als deze gebruiker wat op deze resource mag doen."""
    access = user["endpoint_access"]
    # De resource is altijd het eerste deel van het pad (bv. ["warehouses", "3"]).
    resource = paths[0]
    if resource not in access:
        return False
    perms = access[resource]
    return perms.get(method, False)
