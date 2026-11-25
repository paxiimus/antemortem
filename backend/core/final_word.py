"""The sealed Final Word is a small versioned JSON envelope, not bare text, so fields can be added
inside the seal later (a resting place for the Necropolis map, say) without changing the crypto or
breaking notes sealed today. Readers ignore keys they don't know. Notes sealed before the envelope
existed are bare text and still read correctly.

    {"v": 1, "text": "..."}           today
    {"v": 1, "text": "...", "place": {...}}   possible later: the server picks it up on release
"""
import json


def decode(plain: str) -> dict:
    try:
        d = json.loads(plain)
    except ValueError:
        return {"text": plain}
    if isinstance(d, dict) and d.get("v") == 1 and isinstance(d.get("text"), str):
        return d
    return {"text": plain}
