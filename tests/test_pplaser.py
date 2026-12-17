"""Pure Photonics extensions."""

import logging

import pytest

import itla
from itla.itla_errors import RVEError
from itla.pplaser import Mode

MODE = 0x90
CJCALIBRATION = 0xD2
CSRANGE, CSSTART, CSOFFSET = 0xE4, 0xE5, 0xE6
CJTHZ, CJGHZ, CJSTART = 0xEA, 0xEB, 0xED
FCF1, FCF2 = 0x35, 0x36


@pytest.fixture
def pplaser(fake_serial, monkeypatch):
    # PPLaser.connect() reads the frequency range, so preload it.
    from fake_laser import FakeSerial

    def factory(*args, **kwargs):
        device = FakeSerial(*args, **kwargs)
        device.registers.update({0x52: 191, 0x53: 5000, 0x54: 196, 0x55: 2500})
        fake_serial.append(device)
        return device

    monkeypatch.setattr(itla.itla.serial, "Serial", factory)
    laser = itla.PPLaser("/dev/fake", sleep_time=0)
    laser.calibration_poll_time = 0
    laser.connect()
    fake = fake_serial[-1]
    yield laser, fake
    fake.raw_responses.clear()
    laser.disconnect()


def test_has_pp_and_12_registers(pplaser):
    laser, _ = pplaser
    assert hasattr(laser, "_mode")
    assert hasattr(laser, "_fcf1")


def test_connect_reads_frequency_range(pplaser):
    laser, _ = pplaser
    assert laser._frequency_min == pytest.approx(191.5)
    assert laser._frequency_max == pytest.approx(196.25)


@pytest.mark.parametrize("freq", [191.4, 196.3])
def test_set_frequency_out_of_range(pplaser, freq):
    laser, fake = pplaser
    with pytest.raises(RVEError):
        laser.set_frequency(freq)
    assert FCF1 not in fake.registers


def test_set_frequency_in_range(pplaser):
    laser, fake = pplaser
    laser.set_frequency(193.4)
    assert (fake.registers[FCF1], fake.registers[FCF2]) == (193, 4000)


def test_modes(pplaser):
    laser, fake = pplaser
    laser.whispermode()
    assert fake.registers[MODE] == Mode.whisper
    assert laser.get_mode() is Mode.whisper
    laser.nodithermode()
    assert laser.get_mode() is Mode.nodither
    laser.normalmode()
    assert laser.get_mode() is Mode.normal
    laser.set_mode(2)
    assert laser.get_mode() is Mode.whisper
    with pytest.raises(ValueError):
        laser.set_mode(7)


def test_cleansweep_setup(pplaser):
    laser, fake = pplaser
    laser.cleansweep_setup(193.49, 193.51)
    assert fake.registers[CSRANGE] == 20
    assert laser.get_cleansweep_amplitude() == 20
    assert laser.get_fcf() == pytest.approx(193.5)


def test_cleansweep_setup_out_of_range(pplaser):
    laser, _ = pplaser
    with pytest.raises(ValueError):
        laser.cleansweep_setup(190.0, 190.01)


def test_cleansweep_requires_low_noise_mode(pplaser):
    laser, fake = pplaser
    with pytest.raises(Exception, match="normal mode"):
        laser.cleansweep_enable()
    laser.whispermode()
    laser.cleansweep_enable()
    assert fake.registers[CSSTART] == 1
    laser.cleansweep_disable()
    assert fake.registers[CSSTART] == 0


def test_cleansweep_offset(pplaser):
    laser, fake = pplaser
    fake.registers[CSOFFSET] = 2015
    assert laser.get_cleansweep_offset() == pytest.approx(1.5)


def test_cleanjump(pplaser):
    laser, fake = pplaser
    laser.set_cleanjump(195.3452)
    assert (fake.registers[CJTHZ], fake.registers[CJGHZ]) == (195, 3452)
    with pytest.raises(Exception, match="normal mode"):
        laser.cleanjump()
    laser.whispermode()
    laser.cleanjump()
    assert fake.registers[CJSTART] == 1


def test_cleanjump_calibration_polls_until_done(pplaser, caplog):
    laser, fake = pplaser
    original = fake._handle
    polls = {"n": 0}

    def handle(write, register, data):
        if register == CJCALIBRATION and not write:
            polls["n"] += 1
            busy = 0x8000 if polls["n"] < 3 else 0
            return fake._respond(register, busy | 5)
        return original(write, register, data)

    fake._handle = handle
    with caplog.at_level(logging.INFO, logger="pytla"):
        laser.cleanjump_calibration(193.5, 50, 10, 5, confirmation="y")
    assert polls["n"] == 3
    assert fake.writes(CJCALIBRATION) == [5]
    assert "calibrating 5 clean jump setpoints" in caplog.text


def test_cleanjump_calibration_declined(pplaser, caplog):
    laser, fake = pplaser
    with caplog.at_level(logging.INFO, logger="pytla"):
        laser.cleanjump_calibration(193.5, 50, 10, 5, confirmation="n")
    assert CJCALIBRATION not in fake.registers
    assert "will not be performed" in caplog.text
