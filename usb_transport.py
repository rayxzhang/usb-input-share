"""CDC-NCM over the local usbipd service."""

import itertools
import queue
import socket
import struct
import threading


class UsbTransport:
    def __init__(self, bus_id):
        with socket.create_connection(("127.0.0.1", 3240), 4) as connection:
            connection.sendall(struct.pack("!HHI32s", 0x111, 0x8003, 0, bus_id.encode("ascii")))
            version, command, status = struct.unpack("!HHI", self._read(connection, 8))
            if (version, command, status) != (0x111, 3, 0):
                raise OSError(f"USB/IP attach failed: {status}")
            bus, device, _ = struct.unpack_from("!III", self._read(connection, 312), 288)
            self.device = (bus << 16) | device
            self.socket = connection.dup()
        self.socket.settimeout(None)
        self._lock = threading.Lock()
        self._pending = {}
        self._sequence = itertools.count(1)
        self._closed = False
        threading.Thread(target=self._read_replies, daemon=True).start()
        try:
            self.control(0, 9, 1, 0)
            self.control(0xA1, 0x80, 0, 0, 28)
            self.control(1, 11, 1, 1)
        except BaseException:
            self.close()
            raise

    @staticmethod
    def _read(connection, length):
        data = bytearray()
        while len(data) < length:
            part = connection.recv(length - len(data))
            if not part:
                raise OSError("USB/IP connection closed")
            data.extend(part)
        return bytes(data)

    def _read_replies(self):
        try:
            while True:
                command, sequence, _, _, _, status, size, *_ = struct.unpack(
                    "!5Ii4I8s", self._read(self.socket, 48))
                with self._lock:
                    pending = self._pending.get(sequence)
                if command != 3 or pending is None:
                    raise OSError("Unexpected USB/IP response")
                read_size, result = pending
                if read_size and size > read_size:
                    raise OSError("Invalid USB/IP response size")
                data = self._read(self.socket, size) if read_size else b""
                with self._lock:
                    if self._pending.pop(sequence, None) is not None:
                        result.put((status, data))
        except OSError:
            self.close()

    def _transfer(self, endpoint, data=b"", read_size=0, setup=b"\0" * 8, timeout=4):
        with self._lock:
            if self._closed:
                raise OSError("USB/IP connection closed")
            sequence = next(self._sequence)
            result = queue.SimpleQueue()
            self._pending[sequence] = (read_size, result)
            self.socket.sendall(struct.pack(
                "!10I8s", 1, sequence, self.device, int(bool(read_size)), endpoint, 0,
                read_size or len(data), 0, 0, 0, setup) + data)
        try:
            reply = result.get(timeout=timeout)
        except queue.Empty as error:
            self.close()
            raise OSError("USB/IP request timed out") from error
        if reply is None:
            raise OSError("USB/IP connection closed")
        status, data = reply
        if status:
            raise OSError(f"USB/IP transfer failed: {status}")
        return data

    def control(self, request_type, request, value, index, length=0):
        return self._transfer(0, read_size=length,
                              setup=struct.pack("<BBHHH", request_type, request, value, index, length))

    def write(self, data):
        self._transfer(1, data)

    def receive(self):
        # An idle bulk IN stays pending; OUT replies can still complete independently.
        return self._transfer(1, read_size=32764, timeout=None)

    def close(self):
        with self._lock:
            if self._closed:
                return
            self._closed = True
            try:
                self.socket.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            self.socket.close()
            for _, result in self._pending.values():
                result.put(None)
            self._pending.clear()
