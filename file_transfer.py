"""Authenticated file payloads carried by Views' USB datagrams."""

import hashlib
import hmac
import os
from pathlib import Path
import queue
import struct
import tempfile
import time
from uuid import UUID


HEADER = struct.Struct("!4s16sIB")
MAGIC = b"VFT1"
CHUNK = 1100
DATA, FINISH, ACK = range(3)


def packet(key, token, number, kind, payload=b""):
    body = HEADER.pack(MAGIC, token.bytes, number, kind) + payload
    return body + hmac.digest(key, body, hashlib.sha256)


def decode(key, token, raw):
    if not HEADER.size + 32 <= len(raw) <= HEADER.size + CHUNK + 32:
        return None
    body, tag = raw[:-32], raw[-32:]
    if not hmac.compare_digest(hmac.digest(key, body, hashlib.sha256), tag):
        return None
    magic, identifier, number, kind = HEADER.unpack_from(body)
    if magic != MAGIC or identifier != token.bytes:
        return None
    return number, kind, body[HEADER.size:]


def send_file(source, token: UUID, key, send, inbox):
    def exchange(number, kind, payload):
        encoded = packet(key, token, number, kind, payload)
        for _ in range(8):
            send(encoded)
            deadline = time.monotonic() + 0.3
            while time.monotonic() < deadline:
                try:
                    reply = inbox.get(timeout=max(0, deadline - time.monotonic()))
                except queue.Empty:
                    break
                if decode(key, token, reply) == (number, ACK, b""):
                    return
        raise TimeoutError("The other computer stopped acknowledging the file.")

    digest = hashlib.sha256()
    with Path(source).open("rb") as incoming:
        number = 0
        while chunk := incoming.read(CHUNK):
            exchange(number, DATA, chunk)
            digest.update(chunk)
            number += 1
        exchange(number, FINISH, digest.digest())


def receive_file(destination, size, token: UUID, key, send, inbox):
    """Receive into a temporary file, then publish under a locally chosen name."""
    destination = Path(destination)
    if not 0 <= size <= (2**32 - 1) * CHUNK:
        raise ValueError("Unsupported file size")
    if destination.exists():
        raise FileExistsError(destination)
    descriptor, name = tempfile.mkstemp(prefix=".views-", dir=destination.parent)
    staged = Path(name)
    digest = hashlib.sha256()
    count = 0
    expected = 0
    published = False
    deadline = time.monotonic() + 6
    try:
        with os.fdopen(descriptor, "wb") as outgoing:
            while time.monotonic() < deadline:
                try:
                    raw = inbox.get(timeout=max(0, deadline - time.monotonic()))
                except queue.Empty:
                    break
                decoded = decode(key, token, raw)
                if decoded is None:
                    continue
                number, kind, payload = decoded
                if number < expected or (published and number == expected and kind == FINISH):
                    send(packet(key, token, number, ACK))
                    continue
                if published or number != expected:
                    continue
                if kind == DATA:
                    if not payload or count + len(payload) > size:
                        raise ValueError("File data exceeds the advertised size")
                    outgoing.write(payload)
                    digest.update(payload)
                    count += len(payload)
                    expected += 1
                elif kind == FINISH:
                    if count != size or not hmac.compare_digest(digest.digest(), payload):
                        raise ValueError("The received file did not pass its integrity check")
                    outgoing.flush()
                    os.fsync(outgoing.fileno())
                    outgoing.close()
                    # Hard-link publication fails if another file already has this name.
                    os.link(staged, destination)
                    published = True
                else:
                    continue
                deadline = time.monotonic() + (2.6 if published else 6)
                send(packet(key, token, number, ACK))
        if not published:
            raise TimeoutError("The file transfer stopped before completion.")
        return destination
    finally:
        staged.unlink(missing_ok=True)
