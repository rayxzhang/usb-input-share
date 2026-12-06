"""Frame small IPv6 UDP datagrams over the Mac USB Ethernet link."""

import ipaddress
import itertools
import struct


def checksum(raw):
    if len(raw) % 2:
        raw += b"\0"
    total = sum(struct.unpack(f"!{len(raw) // 2}H", raw))
    while total >> 16:
        total = (total & 65535) + (total >> 16)
    return (~total) & 65535 or 65535


class UsbDatagrams:
    def __init__(self, transport, mac_ip, mac_address):
        self.transport = transport
        self.local_ip = ipaddress.IPv6Address("fe80::1234").packed
        self.peer_ip = ipaddress.IPv6Address(mac_ip).packed
        self.peer_mac = bytes.fromhex(mac_address.replace(":", ""))
        self.ethernet = self.peer_mac + bytes.fromhex("02000000123486dd")
        self.sequence = itertools.count()

    def send(self, port, payload):
        if len(payload) > 1232:
            raise ValueError("USB datagram exceeds the IPv6 minimum MTU")
        datagram = struct.pack("!HHHH", 45556, port, 8 + len(payload), 0) + payload
        pseudo = self.local_ip + self.peer_ip + struct.pack("!I3xB", len(datagram), 17)
        datagram = datagram[:6] + struct.pack("!H", checksum(pseudo + datagram)) + datagram[8:]
        frame = (self.ethernet + struct.pack("!IHBB", 6 << 28, len(datagram), 17, 64)
                 + self.local_ip + self.peer_ip + datagram)
        ntb = struct.pack("<4sHHHH", b"NCMH", 12, next(self.sequence) & 65535, 28 + len(frame), 12)
        ntb += struct.pack("<4sHHHHHH", b"NCM0", 16, 0, 28, len(frame), 0, 0) + frame
        self.transport.write(ntb)

    def receive(self, port):
        for address, mac, destination, data in receive_packets(self.transport):
            if destination == port and mac == self.peer_mac and address.packed == self.peer_ip:
                yield data


def receive_packets(transport):
    while True:
        for frame in ethernet_frames(transport.receive()):
            if (len(frame) < 62 or frame[12:14] != b"\x86\xdd" or
                    frame[14] >> 4 != 6 or frame[20] != 17):
                continue
            _, destination, length = struct.unpack_from("!HHH", frame, 54)
            if 8 <= length <= len(frame) - 54:
                address = ipaddress.IPv6Address(frame[22:38])
                if address.is_link_local:
                    yield address, frame[6:12], destination, frame[62:54 + length]


def ethernet_frames(block):
    if len(block) < 12 or not block.startswith(b"NCMH"):
        return
    _, _, size, offset = struct.unpack_from("<HHHH", block, 4)
    limit = min(size, len(block))
    seen = set()
    while 0 < offset <= limit - 8 and offset not in seen:
        seen.add(offset)
        signature, length, following = struct.unpack_from("<4sHH", block, offset)
        if signature != b"NCM0" or length < 12 or offset + length > limit:
            return
        for position in range(offset + 8, offset + length - 3, 4):
            start, count = struct.unpack_from("<HH", block, position)
            if not start or not count:
                break
            if start >= 12 and start + count <= limit:
                yield block[start:start + count]
        offset = following
