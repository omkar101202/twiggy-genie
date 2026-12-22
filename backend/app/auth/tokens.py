"""Random login tokens. The browser keeps the raw token in a cookie; the database keeps only its SHA-256 hash.

A token has 256 random bits, so a plain hash is enough: it can't be guessed or reversed,
and a copy of the database holds nothing that logs anyone in.
"""
import hashlib
import secrets

SESSION_PREFIX = "tws_"  # browser login sessions
MCP_PREFIX = "twt_"      # access tokens for AI assistants (MCP), sent as "Authorization: Bearer ..."


def new_token(prefix: str) -> tuple[str, str]:
    """Returns (raw token for the client, hash for the database)."""
    raw = prefix + secrets.token_urlsafe(32)
    return raw, hash_token(raw)


def hash_token(raw: str) -> str:
    return hashlib.sha256(raw.encode()).hexdigest()
