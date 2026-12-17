"""Grid spacing conversions (Grid 0x34, Grid2 0x66, LGrid 0x56, LGrid2 0x6B)."""

import pytest

from itla.itla_errors import ExecutionError

GRID, GRID2 = 0x34, 0x66
LGRID, LGRID2 = 0x56, 0x6B


@pytest.mark.parametrize(
    "ghz, raw", [(100, 1000), (50, 500), (25, 250), (12.5, 125), (0.1, 1), (-50, -500)]
)
def test_set_grid_12(laser12, ghz, raw):
    laser, fake = laser12
    laser.set_grid(ghz)
    assert fake.registers[GRID] == raw & 0xFFFF
    assert laser.get_grid() == pytest.approx(ghz)


@pytest.mark.parametrize(
    "ghz, grid, grid2",
    [
        (100, 1000, 0),
        (50, 500, 0),
        (12.5, 125, 0),
        (6.25, 62, 50),
        (0.001, 0, 1),
        (-6.25, -62, -50),
    ],
)
def test_set_grid_13(laser13, ghz, grid, grid2):
    laser, fake = laser13
    laser.set_grid(ghz)
    assert fake.registers[GRID] == grid & 0xFFFF
    assert fake.registers[GRID2] == grid2 & 0xFFFF
    assert laser.get_grid() == pytest.approx(ghz)


def test_grid_min_12(laser12):
    laser, fake = laser12
    fake.registers[LGRID] = 125
    assert laser.get_grid_min() == pytest.approx(12.5)


def test_grid_min_13(laser13):
    laser, fake = laser13
    fake.registers.update({LGRID: 62, LGRID2: 50})
    assert laser.get_grid_min() == pytest.approx(6.25)


def test_grid_min_error_is_raised_not_swallowed(any_laser):
    # Used to fail with UnboundLocalError when LGrid returned XE.
    laser, fake = any_laser
    fake.read_errors[LGRID] = 0x01
    with pytest.raises(ExecutionError):
        laser.get_grid_min()
