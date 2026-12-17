"""Packet framing, checksums and response status handling in ITLABase."""

import pytest
from fake_laser import STATUS_CP, STATUS_XE, make_packet

from itla.itla_errors import (
    CIEError,
    CIIError,
    CIPError,
    CommunicationError,
    CPException,
    EREError,
    EROError,
    ExecutionError,
    EXFError,
    IVCError,
    NOPException,
    RNIError,
    RNWError,
    RVEError,
    VSEError,
)
from itla.utils import compute_checksum


class TestChecksum:
    def test_all_zero_packet(self):
        assert compute_checksum("00000000") == 0

    def test_known_enable_command(self):
        # The well known "laser on" command: write 0x0008 to ResEna (0x32).
        assert compute_checksum("01320008") == 0x8

    def test_checksum_nibble_is_ignored(self):
        # The top nibble of byte 0 holds the checksum itself and must not
        # take part in the calculation.
        assert compute_checksum("81320008") == compute_checksum("01320008")

    @pytest.mark.parametrize("byte", range(4))
    @pytest.mark.parametrize("bit", range(8))
    def test_single_bit_flip_is_detected(self, byte, bit):
        if byte == 0 and bit >= 4:
            pytest.skip("checksum nibble")
        packet = bytearray.fromhex("01320008")
        reference = compute_checksum(packet.hex())
        packet[byte] ^= 1 << bit
        assert compute_checksum(packet.hex()) != reference


class TestSendCommand:
    def test_enable_packet_bytes(self, laser12):
        laser, fake = laser12
        laser.send_command(0x32, 0x0008)
        # the fake decodes (and checksum-checks) every packet it receives
        assert fake.log[-1] == (True, 0x32, 0x0008)

    def test_raw_bytes_of_enable_command(self, laser12):
        laser, fake = laser12
        sent = []
        real_write = fake.write
        fake.write = lambda packet: sent.append(packet) or real_write(packet)
        laser.send_command(0x32, 0x0008)
        assert sent == [bytes.fromhex("81320008")]

    def test_read_command_has_write_bit_clear(self, laser12):
        laser, fake = laser12
        laser.send_command(0x31)
        assert fake.log[-1] == (False, 0x31, 0)

    def test_signed_data(self, laser12):
        laser, fake = laser12
        laser.send_command(0x31, -100, signed=True)
        assert fake.log[-1] == (True, 0x31, (-100) & 0xFFFF)

    def test_unsigned_overflow_raises(self, laser12):
        laser, _ = laser12
        with pytest.raises(OverflowError):
            laser.send_command(0x31, 0x10000)


class TestGetResponse:
    def test_returns_data_bytes(self, laser12):
        laser, fake = laser12
        fake.registers[0x31] = 0x1234
        laser.send_command(0x31)
        assert laser.get_response(0x31) == b"\x12\x34"

    def test_bad_checksum_raises(self, laser12):
        laser, fake = laser12
        good = make_packet(0, 0x31, 0x1234)
        fake.raw_responses.append(bytes([good[0] ^ 0x10]) + good[1:])
        laser.send_command(0x31)
        with pytest.raises(CommunicationError, match="Communication error"):
            laser.get_response(0x31)

    def test_register_mismatch_raises(self, laser12):
        laser, fake = laser12
        fake.raw_responses.append(make_packet(0, 0x30, 0x0000))
        laser.send_command(0x31)
        with pytest.raises(CommunicationError, match="does not match"):
            laser.get_response(0x31)

    @pytest.mark.parametrize("raw", [b"", b"\x00\x31"])
    def test_missing_or_short_response(self, laser12, raw):
        laser, fake = laser12
        fake.raw_responses.append(raw)
        laser.send_command(0x31)
        with pytest.raises(CommunicationError, match="4 byte response"):
            laser.get_response(0x31)

    def test_execution_error_status(self, laser12):
        laser, fake = laser12
        fake.raw_responses.append(make_packet(STATUS_XE, 0x31, 0))
        laser.send_command(0x31, 5)
        with pytest.raises(ExecutionError):
            laser.get_response(0x31)

    def test_command_pending_status(self, laser12):
        laser, fake = laser12
        fake.raw_responses.append(make_packet(STATUS_CP, 0x31, 0))
        laser.send_command(0x31, 5)
        with pytest.raises(CPException):
            laser.get_response(0x31)

    def test_aea_string_is_read_in_full(self, laser12):
        laser, fake = laser12
        fake.aea[0x02] = b"ACME Lasers\0"
        assert laser.get_manufacturer() == "ACME Lasers"
        # the AEA-EAR register was polled until the module reported ERE
        assert sum(1 for _, reg, _ in fake.log if reg == 0x0B) == 7


NOP_ERRORS = [
    (0x01, RNIError),
    (0x02, RNWError),
    (0x03, RVEError),
    (0x04, CIPError),
    (0x05, CIIError),
    (0x06, EREError),
    (0x07, EROError),
    (0x08, EXFError),
    (0x09, CIEError),
    (0x0A, IVCError),
    (0x0F, VSEError),
]


@pytest.mark.parametrize("code, error", NOP_ERRORS)
def test_nop_error_codes(any_laser, code, error):
    laser, fake = any_laser
    fake.registers[0x00] = code
    with pytest.raises(error):
        laser.nop()


@pytest.mark.parametrize("code", [0x0B, 0x0C, 0x0D, 0x0E])
def test_reserved_nop_error_codes(any_laser, code):
    laser, fake = any_laser
    fake.registers[0x00] = code
    with pytest.raises(NOPException):
        laser.nop()


def test_nop_without_error(any_laser):
    laser, _ = any_laser
    laser.nop()


def test_nop_errors_are_all_nop_exceptions():
    for _, error in NOP_ERRORS:
        assert issubclass(error, NOPException)


def test_each_error_is_a_new_exception(any_laser):
    laser, fake = any_laser
    errors = []
    for _ in range(2):
        fake.registers[0x00] = 0x03
        try:
            laser.nop()
        except RVEError as error:
            errors.append(error)
    assert errors[0] is not errors[1]
    assert str(errors[1]) == "RVE: Register Value range Error."
