"""Connecting, disconnecting and context manager behaviour."""

import gc

import pytest

import itla
from itla.itla_errors import ExecutionError
from itla.itla_status import Resena

RESENA = 0x32


def test_context_manager_returns_laser(fake_serial):
    with itla.ITLA("/dev/fake", 9600) as laser:
        assert isinstance(laser, itla.itla.ITLABase)
        fake = fake_serial[-1]
        laser.enable()
        assert fake.registers[RESENA] == Resena.SENA
    assert fake.registers[RESENA] == 0
    assert not fake.is_open


def test_disconnect_before_connect_is_harmless(fake_serial):
    laser = itla.ITLA("/dev/fake", 9600)
    laser.disconnect()


def test_disconnect_twice(any_laser):
    laser, _ = any_laser
    laser.disconnect()
    laser.disconnect()


def test_port_closed_even_if_disable_fails(any_laser):
    laser, fake = any_laser
    fake.errors[RESENA] = 0x08  # EXF
    with pytest.raises(ExecutionError):
        laser.disconnect()
    assert not fake.is_open


def test_pending_disable_on_disconnect_is_not_an_error(any_laser):
    laser, fake = any_laser
    fake.pending[RESENA] = 1
    fake.pending_via_status = True
    laser.disconnect()
    assert fake.registers[RESENA] == 0
    assert not fake.is_open


def test_garbage_collection_disables_laser(fake_serial):
    laser = itla.ITLA("/dev/fake", 9600)
    laser.connect()
    fake = fake_serial[-1]
    laser.enable()
    del laser
    gc.collect()
    assert fake.registers[RESENA] == 0
    assert not fake.is_open
