import pytest

import itla
import itla.itla
from itla.itla12 import ITLA12
from itla.itla13 import ITLA13

from fake_laser import FakeSerial


@pytest.fixture(autouse=True)
def fake_serial(monkeypatch):
    """Replace serial.Serial everywhere the library uses it."""
    created = []

    def factory(*args, **kwargs):
        device = FakeSerial(*args, **kwargs)
        created.append(device)
        return device

    monkeypatch.setattr(itla.itla.serial, "Serial", factory)
    return created


def _connected(laser, fake_serial):
    """Connect ``laser`` to a fake device and clean up afterwards."""
    laser.connect()
    fake = fake_serial[-1]
    yield laser, fake
    # Drop anything a test left unread or scripted so the implicit
    # disable() in disconnect() sees a clean device.
    fake.raw_responses.clear()
    fake.errors.clear()
    fake.read_errors.clear()
    fake.pending.clear()
    fake.read(fake.in_waiting)
    if fake.is_open:
        laser.disconnect()


@pytest.fixture
def laser12(fake_serial):
    yield from _connected(ITLA12("/dev/fake", 9600, sleep_time=0), fake_serial)


@pytest.fixture
def laser13(fake_serial):
    yield from _connected(ITLA13("/dev/fake", 9600, sleep_time=0), fake_serial)


@pytest.fixture(params=["1.2", "1.3"])
def any_laser(request, fake_serial):
    laser = itla.ITLA("/dev/fake", 9600, version=request.param, sleep_time=0)
    yield from _connected(laser, fake_serial)
