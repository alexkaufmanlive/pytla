"""User facing ITLA12 / ITLA13 methods, checked against the fake device."""

import pytest

import itla
from itla.itla12 import ITLA12
from itla.itla13 import ITLA13
from itla.itla_errors import CIEError, CPException, RVEError
from itla.itla_status import FatalError, Resena, Waveform

RESENA = 0x32
PWR = 0x31
CHANNEL = 0x30
FCF1, FCF2 = 0x35, 0x36
LF1, LF2 = 0x40, 0x41
OOP = 0x42
OPSL, OPSH = 0x50, 0x51
FTF = 0x62
STATUSF = 0x20
DITHERE = 0x59


def test_version_selection(fake_serial):
    assert isinstance(itla.ITLA("/dev/fake", 9600), ITLA13)
    assert isinstance(itla.ITLA("/dev/fake", 9600, version="1.3"), ITLA13)
    assert isinstance(itla.ITLA("/dev/fake", 9600, version="1.2"), ITLA12)


def test_connect_uses_port_and_baudrate(any_laser):
    _, fake = any_laser
    assert fake.port == "/dev/fake"
    assert fake.baudrate == 9600


def test_enable_disable(any_laser):
    laser, fake = any_laser
    laser.enable()
    assert fake.registers[RESENA] == Resena.SENA
    laser.disable()
    assert fake.registers[RESENA] == 0


def test_enable_pending_raises_cp(any_laser):
    laser, fake = any_laser
    fake.pending[RESENA] = 3
    fake.pending_via_status = True
    with pytest.raises(CPException):
        laser.enable()
    laser.wait()
    # three pending polls plus the final successful one
    assert [reg for _, reg, _ in fake.log].count(0x00) == 4


def test_resets(any_laser):
    laser, fake = any_laser
    laser.soft_reset()
    assert fake.registers[RESENA] == Resena.SR
    laser.hard_reset()
    assert fake.registers[RESENA] == Resena.MR
    assert laser.get_reset_enable() == Resena.MR


def test_disconnect_disables_by_default(any_laser):
    laser, fake = any_laser
    fake.registers[RESENA] = Resena.SENA
    laser.disconnect()
    assert fake.registers[RESENA] == 0
    assert not fake.is_open


def test_disconnect_leave_on(any_laser):
    laser, fake = any_laser
    fake.registers[RESENA] = Resena.SENA
    laser.disconnect(leave_on=True)
    assert fake.registers[RESENA] == Resena.SENA
    assert not fake.is_open


class TestPower:
    def test_set_power(self, any_laser):
        laser, fake = any_laser
        laser.set_power(10.5)
        assert fake.registers[PWR] == 1050

    def test_set_negative_power(self, any_laser):
        laser, fake = any_laser
        laser.set_power(-3.25)
        assert fake.registers[PWR] == (-325) & 0xFFFF
        assert laser.get_power_setting() == -3.25

    def test_set_power_rounds(self, any_laser):
        laser, fake = any_laser
        laser.set_power(13.456)
        assert fake.registers[PWR] == 1346

    def test_set_power_out_of_range(self, any_laser):
        laser, fake = any_laser
        fake.errors[PWR] = 0x03  # RVE
        with pytest.raises(RVEError):
            laser.set_power(99)

    def test_power_readbacks(self, any_laser):
        laser, fake = any_laser
        fake.set_signed(OOP, 987)
        fake.set_signed(OPSL, -100)
        fake.set_signed(OPSH, 1350)
        assert laser.get_power_output() == 9.87
        assert laser.get_power_min() == -1.0
        assert laser.get_power_max() == 13.5


class TestFrequency12:
    def test_set_frequency(self, laser12):
        laser, fake = laser12
        laser.set_frequency(193.5612)
        assert fake.registers[FCF1] == 193
        assert fake.registers[FCF2] == 5612
        assert fake.registers[CHANNEL] == 1
        assert laser.get_fcf() == pytest.approx(193.5612)

    def test_set_frequency_clears_fine_tuning_first(self, laser12):
        laser, fake = laser12
        fake.set_signed(FTF, -1500)
        laser.set_frequency(194.0)
        regs = [reg for reg, _ in fake.writes()]
        assert regs.index(FTF) < regs.index(FCF1)
        assert fake.registers[FTF] == 0

    def test_set_frequency_while_enabled(self, laser12):
        laser, fake = laser12
        fake.errors[FCF1] = 0x09  # CIE
        with pytest.raises(CIEError):
            laser.set_frequency(194.0)

    def test_get_frequency(self, laser12):
        laser, fake = laser12
        fake.registers[LF1] = 191
        fake.registers[LF2] = 2500
        assert laser.get_frequency() == pytest.approx(191.25)

    def test_frequency_limits(self, laser12):
        laser, fake = laser12
        fake.registers.update({0x52: 191, 0x53: 5000, 0x54: 196, 0x55: 2500})
        assert laser.get_frequency_min() == pytest.approx(191.5)
        assert laser.get_frequency_max() == pytest.approx(196.25)


class TestChannel:
    def test_channel_12(self, laser12):
        laser, fake = laser12
        laser.set_channel(42)
        assert fake.registers[CHANNEL] == 42
        assert laser.get_channel() == 42

    def test_channel_12_range(self, laser12):
        laser, _ = laser12
        with pytest.raises(ValueError):
            laser.set_channel(0x10000)

    @pytest.mark.parametrize("bad, error", [(-1, ValueError), (1.0, TypeError)])
    def test_channel_validation(self, any_laser, bad, error):
        laser, _ = any_laser
        with pytest.raises(error):
            laser.set_channel(bad)


class TestFineTuning:
    def test_set_and_get(self, any_laser):
        laser, fake = any_laser
        laser.set_fine_tuning(-1.234)
        assert fake.registers[FTF] == (-1234) & 0xFFFF
        assert laser.get_fine_tuning() == pytest.approx(-1.234)

    def test_range(self, any_laser):
        laser, fake = any_laser
        fake.registers[0x4F] = 12000
        assert laser.get_ftf_range() == pytest.approx(12.0)


class TestStatus:
    def test_fatal_status(self, any_laser):
        laser, fake = any_laser
        fake.registers[STATUSF] = FatalError.ALM | FatalError.FPWRL
        status = laser.get_error_fatal()
        assert FatalError.ALM in status
        assert FatalError.FPWRL in status
        assert FatalError.FATAL not in status

    def test_fatal_status_reset_clears_latches(self, any_laser):
        laser, fake = any_laser
        laser.get_error_fatal(reset=True)
        assert fake.writes(STATUSF) == [0x00FF]

    def test_currents_and_temps(self, any_laser):
        laser, fake = any_laser
        fake.aea[0x57] = (1234).to_bytes(2, "big") + (-56 & 0xFFFF).to_bytes(2, "big")
        fake.aea[0x58] = (3500).to_bytes(2, "big") + (2512).to_bytes(2, "big")
        assert laser.get_currents() == [123.4, -5.6]
        assert laser.get_temps() == [35.0, 25.12]


    def test_identity_strings(self, any_laser):
        laser, fake = any_laser
        # odd length strings come back padded with an extra null byte
        fake.aea[0x01] = b"CW ITLA\0"
        fake.aea[0x02] = b"ACME\0"
        fake.aea[0x03] = b"Model-X\0"
        fake.aea[0x04] = b"SN0001\0"
        fake.aea[0x05] = b"2024-01-31\0"
        fake.aea[0x06] = b"FW 1.2.3\0"
        fake.aea[0x07] = b"FW 1.0\0"
        assert laser.get_device_type() == "CW ITLA"
        assert laser.get_manufacturer() == "ACME"
        assert laser.get_model() == "Model-X"
        assert laser.get_serialnumber() == "SN0001"
        assert laser.get_manufacturing_date() == "2024-01-31"
        assert laser.get_firmware_release() == "FW 1.2.3"
        assert laser.get_backwardscompatibility() == "FW 1.0"


class TestDither:
    def test_enable_sine(self, any_laser):
        laser, fake = any_laser
        laser.dither_enable()
        assert fake.registers[DITHERE] == 0x02

    def test_enable_triangle(self, any_laser):
        laser, fake = any_laser
        laser.dither_enable(Waveform.TRI)
        assert fake.registers[DITHERE] == 0x12

    def test_disable(self, any_laser):
        laser, fake = any_laser
        laser.dither_enable()
        laser.dither_disable()
        assert fake.registers[DITHERE] == 0

    def test_disable_keeps_waveform(self, any_laser):
        laser, fake = any_laser
        laser.dither_enable(Waveform.TRI)
        laser.dither_disable()
        assert fake.registers[DITHERE] == 0x10


@pytest.mark.parametrize(
    "getter, setter, register",
    [
        ("get_general_module_configuration", "set_general_module_configuration", 0x08),
        ("get_iocap", "set_iocap", 0x0D),
        ("get_download_configuration", "set_download_configuration", 0x14),
    ],
)
def test_raw_configuration_registers(any_laser, getter, setter, register):
    laser, fake = any_laser
    getattr(laser, setter)(0x1234)
    assert fake.registers[register] == 0x1234
    assert getattr(laser, getter)() == 0x1234


def test_download_status(any_laser):
    laser, fake = any_laser
    fake.registers[0x15] = 0x0042
    assert laser.get_download_status() == 0x0042


def test_upgrade_firmware_not_implemented(any_laser):
    laser, _ = any_laser
    with pytest.raises(NotImplementedError):
        laser.upgrade_firmware("fw.bin")

    def test_rate_amplitude_frequency(self, any_laser):
        laser, fake = any_laser
        laser.set_dither_rate(10)
        laser.set_dither_amplitude(15)
        laser.set_dither_frequency(20)
        assert laser.get_dither_rate() == 10
        assert laser.get_dither_amplitude() == 15
        assert laser.get_dither_frequency() == 20


def test_out_of_range_frequency_logs_requested_value(any_laser, caplog):
    laser, fake = any_laser
    fake.errors[FCF1] = 0x03  # RVE
    with pytest.raises(RVEError):
        laser.set_fcf(250.123)
    assert "250.123000 THz is out of bounds" in caplog.text
