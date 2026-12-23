#!/usr/bin/env python3
"""Stand-in for the PumpDesk 2.0 core executable (issue #271 spike).

The real core will be a proved Rattle executable. This stub only has to
behave like an external OS process that the Elixir host drives through a
Port, so the host's supervision can be tested before the core exists.

Framing: every message, in both directions, is a 4-byte big-endian length
followed by that many bytes (the BEAM's built-in {:packet, 4} framing).
Integers inside a payload are little-endian and unsigned, with no floats,
as in ARCHITECTURE.md section 2.1.

Request payload: one opcode byte, then arguments.
  1 PING              -> status 0, b"pong"
  2 ADD  a:u64 b:u64  -> status 0, sum:u64, or status 1, b"overflow"
  3 CRASH code:u8     -> no reply; the process exits with that code
  4 HANG              -> no reply; the process sleeps and ignores stdin
Reply payload: one status byte (0 ok, 1 error), then the result.

When the host closes the Port, stdin reaches EOF and the stub exits 0, so
no orphan process is left behind. Standard library only.
"""

import os
import struct
import sys
import time

OP_PING = 1
OP_ADD = 2
OP_CRASH = 3
OP_HANG = 4
U64_MAX = (1 << 64) - 1

STDIN = sys.stdin.buffer
STDOUT = sys.stdout.buffer


def read_exact(n):
    buf = b""
    while len(buf) < n:
        chunk = STDIN.read(n - len(buf))
        if not chunk:
            return None
        buf += chunk
    return buf


def send(payload):
    STDOUT.write(struct.pack(">I", len(payload)) + payload)
    STDOUT.flush()


def handle(body):
    op = body[0]
    if op == OP_PING and len(body) == 1:
        send(b"\x00pong")
    elif op == OP_ADD and len(body) == 17:
        a, b = struct.unpack("<QQ", body[1:])
        total = a + b
        if total > U64_MAX:
            send(b"\x01overflow")
        else:
            send(b"\x00" + struct.pack("<Q", total))
    elif op == OP_CRASH and len(body) == 2:
        # Exit at once, without flushing or cleanup, like a core that dies.
        os._exit(body[1])
    elif op == OP_HANG and len(body) == 1:
        # A core that stops answering and never reads stdin again.
        while True:
            time.sleep(3600)
    else:
        send(b"\x01bad_request")


def main():
    while True:
        header = read_exact(4)
        if header is None:
            return 0  # host closed the port
        (length,) = struct.unpack(">I", header)
        if length == 0:
            send(b"\x01bad_request")
            continue
        body = read_exact(length)
        if body is None:
            return 2  # truncated frame
        handle(body)


if __name__ == "__main__":
    sys.exit(main())
