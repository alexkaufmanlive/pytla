"""wait(): polling NOP until pending operations complete."""

import pytest

from itla.itla_errors import CPException

RESENA = 0x32


def nop_polls(fake):
    return [reg for _, reg, _ in fake.log].count(0x00)


@pytest.mark.parametrize("via_status", [True, False])
def test_wait_for_pending_enable(any_laser, via_status):
    laser, fake = any_laser
    fake.pending[RESENA] = 3
    fake.pending_via_status = via_status
    with pytest.raises(CPException):
        laser.enable()
    laser.wait()
    assert nop_polls(fake) == 4


def test_wait_returns_immediately_when_idle(any_laser):
    laser, fake = any_laser
    laser.wait()
    assert nop_polls(fake) == 1


def test_wait_timeout(any_laser):
    laser, fake = any_laser
    fake.pending[RESENA] = 10**6
    with pytest.raises(CPException):
        laser.enable()
    with pytest.raises(TimeoutError):
        laser.wait(timeout=0.01)


def test_nop_returns_register_value(any_laser):
    laser, fake = any_laser
    fake.registers[0x00] = 0x0010
    assert laser.nop() == 0x0010
