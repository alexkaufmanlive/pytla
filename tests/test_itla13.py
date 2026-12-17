"""Features that only exist in OIF-ITLA-MSA-01.3."""

import pytest

CHANNEL, CHANNELH = 0x30, 0x65
FCF1, FCF2, FCF3 = 0x35, 0x36, 0x67
LF1, LF2, LF3 = 0x40, 0x41, 0x68


def test_has_13_registers(laser13):
    laser, _ = laser13
    for name in ("_fcf3", "_lf3", "_channelh", "_grid2", "_lgrid2", "_ffreqth2"):
        assert hasattr(laser, name), name


def test_set_frequency_mhz_resolution(laser13):
    laser, fake = laser13
    laser.set_frequency(193.561234)
    assert fake.registers[FCF1] == 193
    assert fake.registers[FCF2] == 5612
    assert fake.registers[FCF3] == 34
    assert fake.registers[CHANNEL] == 1
    assert fake.registers.get(CHANNELH, 0) == 0
    assert laser.get_fcf() == pytest.approx(193.561234)


def test_get_frequency(laser13):
    laser, fake = laser13
    fake.registers.update({LF1: 191, LF2: 2500, LF3: 7})
    assert laser.get_frequency() == pytest.approx(191.250007)


def test_frequency_limits(laser13):
    laser, fake = laser13
    fake.registers.update({0x52: 191, 0x53: 5000, 0x69: 1})
    fake.registers.update({0x54: 196, 0x55: 2500, 0x6A: 99})
    assert laser.get_frequency_min() == pytest.approx(191.500001)
    assert laser.get_frequency_max() == pytest.approx(196.250099)


def test_32_bit_channel(laser13):
    laser, fake = laser13
    laser.set_channel(0x12345)
    assert fake.registers[CHANNEL] == 0x2345
    assert fake.registers[CHANNELH] == 0x1
    assert laser.get_channel() == 0x12345


def test_channel_range(laser13):
    laser, _ = laser13
    with pytest.raises(ValueError):
        laser.set_channel(0x1_0000_0000)
