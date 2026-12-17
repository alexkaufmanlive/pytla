"""A fake serial device that speaks the OIF-ITLA-MSA 4-byte packet protocol.

It stands in for ``serial.Serial`` so the whole library can be exercised
without hardware. It is intentionally small: it stores 16 bit register
values, checks the checksum of every packet it receives, and builds
correctly checksummed responses. Tests can script special behaviour
(execution errors, pending operations, AEA strings) per register.
"""

from itla.utils import compute_checksum

NOP = 0x00
AEA_EAR = 0x0B

STATUS_OK = 0x00
STATUS_XE = 0x01
STATUS_AEA = 0x02
STATUS_CP = 0x03


def make_packet(first_byte_low_nibble, register, data):
    """Build a 4 byte packet with a correct BIP-4 checksum in the top nibble."""
    body = bytes([first_byte_low_nibble & 0x0F, register]) + data.to_bytes(2, "big")
    checksum = compute_checksum(body.hex())
    return bytes([(checksum << 4) | (first_byte_low_nibble & 0x0F)]) + body[1:]


def decode_command(packet):
    """Split a host -> module packet into (write, register, data).

    Raises AssertionError if the checksum is wrong, so a test fails loudly
    if the library ever sends a malformed packet.
    """
    assert len(packet) == 4, f"commands must be 4 bytes, got {packet!r}"
    checksum = packet[0] >> 4
    assert checksum == compute_checksum(packet.hex()), f"bad checksum in {packet.hex()}"
    write = bool(packet[0] & 0x01)
    register = packet[1]
    data = int.from_bytes(packet[2:], "big")
    return write, register, data


class FakeSerial:
    """Minimal stand-in for ``serial.Serial``."""

    def __init__(self, port=None, baudrate=9600, timeout=None, **_):
        self.port = port
        self.baudrate = baudrate
        self.timeout = timeout
        self.is_open = True

        #: register -> 16 bit value
        self.registers = {}
        #: register -> bytes returned through the AEA mechanism on read
        self.aea = {}
        #: register -> NOP error code to report via XE when the register is written
        self.errors = {}
        #: register -> NOP error code to report via XE when the register is read
        self.read_errors = {}
        #: register -> number of NOP polls that report the operation pending
        self.pending = {}
        #: if True, pending NOP polls use the CP status instead of NOP flag bits
        self.pending_via_status = False
        #: list of (write, register, data) the library sent
        self.log = []
        #: raw responses to return instead of computed ones (FIFO)
        self.raw_responses = []

        self._out = b""
        self._aea_buffer = b""
        self._pending_polls = 0

    # --- serial.Serial API used by the library -------------------------
    def write(self, packet):
        write, register, data = decode_command(packet)
        self.log.append((write, register, data))
        if not self.is_open:
            raise RuntimeError("write to a closed port")
        if self.raw_responses:
            self._out += self.raw_responses.pop(0)
        else:
            self._out += self._handle(write, register, data)
        return len(packet)

    def read(self, size):
        out, self._out = self._out[:size], self._out[size:]
        return out

    @property
    def in_waiting(self):
        return len(self._out)

    def close(self):
        self.is_open = False

    # --- protocol model ------------------------------------------------
    def _respond(self, register, data, status=STATUS_OK):
        return make_packet(status, register, data)

    def _handle(self, write, register, data):
        errors = self.errors if write else self.read_errors
        if register in errors:
            self.registers[NOP] = errors[register]
            return self._respond(register, 0, STATUS_XE)

        if register == NOP:
            return self._handle_nop()

        if register == AEA_EAR and not write:
            if not self._aea_buffer:
                # Reading past the end of the AEA buffer: ERE.
                self.registers[NOP] = 0x06
                return self._respond(register, 0, STATUS_XE)
            chunk, self._aea_buffer = self._aea_buffer[:2], self._aea_buffer[2:]
            return self._respond(register, int.from_bytes(chunk.ljust(2, b"\0"), "big"))

        if not write and register in self.aea:
            self._aea_buffer = self.aea[register]
            return self._respond(register, len(self._aea_buffer), STATUS_AEA)

        if write:
            self.registers[register] = data
            if register in self.pending:
                self._pending_polls = self.pending[register]
                return self._respond(register, data, STATUS_CP)
            return self._respond(register, data)

        return self._respond(register, self.registers.get(register, 0))

    def _handle_nop(self):
        if self._pending_polls:
            self._pending_polls -= 1
            if self.pending_via_status:
                return self._respond(NOP, 0, STATUS_CP)
            # pending operation flags live in bits 15:8 of the NOP data
            return self._respond(NOP, 0x0100)
        value = self.registers.get(NOP, 0)
        # The error field is reported once and then cleared.
        self.registers[NOP] = 0
        return self._respond(NOP, value)

    # --- helpers for tests --------------------------------------------
    def writes(self, register=None):
        """Values written by the library, optionally filtered by register."""
        return [
            (reg, data) if register is None else data
            for write, reg, data in self.log
            if write and (register is None or reg == register)
        ]

    def set_signed(self, register, value):
        self.registers[register] = value & 0xFFFF
