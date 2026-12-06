"""Pairing-key authenticated discovery over the directly attached USB link."""

import hashlib
import hmac
import secrets


REQUEST = b"VPD1"
REPLY = b"VPD2"
MAC_PORT = 45558
WINDOWS_PORT = 45559
ALL_NODES = "ff02::1"
ALL_NODES_MAC = "33:33:00:00:00:01"


def seal(key, body):
    return body + hmac.digest(key, body, hashlib.sha256)


def opened(key, packet):
    if not 52 <= len(packet) <= 180:
        return None
    body, tag = packet[:-32], packet[-32:]
    return body if hmac.compare_digest(hmac.digest(key, body, hashlib.sha256), tag) else None


def challenge(key):
    nonce = secrets.token_bytes(16)
    return nonce, seal(key, REQUEST + nonce)


def answer(key, packet, hostname):
    body = opened(key, packet)
    if body is not None and len(body) == 20 and body.startswith(REQUEST):
        return seal(key, REPLY + body[4:] + hostname[:32].encode("utf-8"))
    return None


def peer_name(key, nonce, packet):
    body = opened(key, packet)
    if body is not None and body.startswith(REPLY + nonce):
        return body[20:].decode("utf-8", errors="replace").replace(".local", "").strip() or "Mac"
    return None
