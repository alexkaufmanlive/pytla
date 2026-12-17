"""The YAML driven register method generation in ITLABase."""

import pytest
import yaml

import itla
from itla.itla import REGISTER_DIR, resolve_register_file
from itla.itla12 import ITLA12
from itla.itla13 import ITLA13
from itla.itla_errors import RNIError


@pytest.mark.parametrize(
    "filename", ["registers_itla.yaml", "registers_itla12.yaml", "registers_pp.yaml"]
)
def test_bundled_register_files_are_valid(filename):
    with open(resolve_register_file(filename)) as f:
        spec = yaml.safe_load(f)
    addresses = set()
    for name, entry in spec.items():
        for key in ("register", "fnname", "description", "readonly", "signed"):
            assert key in entry, f"{filename}:{name} missing {key}"
        assert 0 <= entry["register"] <= 0xFF
        assert entry["fnname"].isidentifier()
        assert entry["register"] not in addresses, f"duplicate address in {name}"
        addresses.add(entry["register"])


def test_every_register_gets_a_method(fake_serial):
    laser = ITLA13("/dev/fake", 9600)
    with open(resolve_register_file("registers_itla.yaml")) as f:
        spec = yaml.safe_load(f)
    for entry in spec.values():
        method = getattr(laser, "_" + entry["fnname"])
        assert method.__doc__ == entry["description"]


def test_read_only_register_takes_no_data(laser13):
    laser, _ = laser13
    with pytest.raises(TypeError):
        laser._lf1(5)  # LF1 is read only


def test_read_write_register(laser13):
    laser, fake = laser13
    assert laser._pwr(1000) == b"\x03\xe8"
    assert fake.log[-1] == (True, 0x31, 1000)
    assert laser._pwr() == b"\x03\xe8"
    assert fake.log[-1] == (False, 0x31, 0)


def test_signed_register_accepts_negative_values(laser13):
    laser, fake = laser13
    laser._ftf(-5)
    assert fake.registers[0x62] == 0xFFFB


def test_unsigned_register_rejects_negative_values(laser13):
    laser, _ = laser13
    with pytest.raises(OverflowError):
        laser._channel(-1)


def test_versions_do_not_share_registers(fake_serial):
    itla.ITLA("/dev/fake", 9600, version="1.3")
    itla.PPLaser("/dev/fake")
    laser12 = itla.ITLA("/dev/fake", 9600, version="1.2")
    laser13 = itla.ITLA("/dev/fake", 9600, version="1.3")
    assert not hasattr(laser12, "_fcf3")
    assert not hasattr(laser13, "_mode")
    assert hasattr(laser13, "_fcf3")


def test_custom_register_file_from_path(tmp_path, fake_serial):
    regfile = tmp_path / "myregisters.yaml"
    regfile.write_text(
        "MYREG:\n"
        "  register: 0xC0\n"
        "  fnname: myreg\n"
        "  description: A vendor register.\n"
        "  readonly: false\n"
        "  signed: false\n"
    )

    class MyLaser(ITLA13):
        def __init__(self, port):
            super().__init__(port, 9600, register_files=[str(regfile)])

    laser = MyLaser("/dev/fake")
    laser.connect()
    fake = fake_serial[-1]
    laser._myreg(7)
    assert fake.registers[0xC0] == 7
    assert laser._myreg.__doc__ == "A vendor register."
    assert not hasattr(ITLA13("/dev/fake", 9600), "_myreg")
    laser.disconnect()


def test_missing_register_file(fake_serial):
    with pytest.raises(FileNotFoundError):
        ITLA12("/dev/fake", 9600, register_files=["nope.yaml"])


def test_register_dir_is_inside_package():
    assert REGISTER_DIR.endswith("registers")


def test_unimplemented_register_reports_rni(laser13):
    laser, fake = laser13
    fake.errors[0x5A] = 0x01
    with pytest.raises(Exception):
        laser._ditherr(10)
    fake.errors.clear()
    fake.registers[0x00] = 0x01
    with pytest.raises(RNIError):
        laser.nop()
