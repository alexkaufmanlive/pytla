"""Unit conversions in read-back methods."""

import pytest

CTEMP = 0x43


@pytest.mark.parametrize("raw, celsius", [(2512, 25.12), (-500, -5.0)])
def test_get_temp(any_laser, raw, celsius):
    laser, fake = any_laser
    fake.set_signed(CTEMP, raw)
    assert laser.get_temp() == pytest.approx(celsius)


def test_freq_thresholds_12(laser12):
    laser, fake = laser12
    fake.registers.update({0x24: 25, 0x25: 12})
    assert laser.get_fatal_freq_thresh() == pytest.approx(2.5)
    assert laser.get_warning_freq_thresh() == pytest.approx(1.2)


def test_freq_thresholds_13_include_mhz_part(laser13):
    laser, fake = laser13
    # 2.5 GHz + 37 MHz and 1.2 GHz + 5 MHz
    fake.registers.update({0x24: 25, 0x63: 37, 0x25: 12, 0x64: 5})
    assert laser.get_fatal_freq_thresh() == pytest.approx(2.537)
    assert laser.get_warning_freq_thresh() == pytest.approx(1.205)


def test_power_and_thermal_thresholds(any_laser):
    laser, fake = any_laser
    fake.registers.update({0x22: 300, 0x23: 150, 0x26: 250, 0x27: 100})
    assert laser.get_fatal_power_thresh() == 3.0
    assert laser.get_warning_power_thresh() == 1.5
    assert laser.get_fatal_therm_thresh() == 2.5
    assert laser.get_warning_therm_thresh() == 1.0
