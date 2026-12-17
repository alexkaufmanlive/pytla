"""Unit conversions in read-back methods."""

import pytest

CTEMP = 0x43


@pytest.mark.parametrize("raw, celsius", [(2512, 25.12), (-500, -5.0)])
def test_get_temp(any_laser, raw, celsius):
    laser, fake = any_laser
    fake.set_signed(CTEMP, raw)
    assert laser.get_temp() == pytest.approx(celsius)
