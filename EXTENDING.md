# Adding support for your laser

This guide is for laser manufacturers (and users) who want pytla to support
vendor-specific features of an ITLA or microITLA. Most of the work is
describing your registers in a YAML file. You only write Python for
behaviour that is more than "read or write a register".

The `PPLaser` class (`itla/pplaser.py` and `itla/registers/registers_pp.yaml`)
is the worked example used throughout.

## 1. Pick a base class

| Your module follows        | Subclass                  |
| -------------------------- | ------------------------- |
| OIF-ITLA-MSA-01.3          | `itla.itla13.ITLA13`      |
| OIF-ITLA-MSA-01.2          | `itla.itla12.ITLA12`      |

The base class already implements the standard registers and the high-level
API (`set_frequency`, `set_power`, `enable`, `wait`, ...). Pure Photonics
lasers follow 1.2, so `PPLaser` subclasses `ITLA12`.

Do not subclass `ITLABase` directly unless you are implementing a new
version of the MSA itself.

## 2. Describe your registers in YAML

Each entry describes one register:

```yaml
MODE:                 # any name; used only for readability
  register: 0x90      # register address, 0x00-0xFF
  fnname: mode        # creates the method laser._mode()
  description: >      # becomes the method's docstring
    Select low-noise mode:
    0: Standard operation.
    1: No-dither operation.
    2: Whisper-mode operation.
  readonly: false     # true: laser._mode() only reads
  signed: false       # true: values written are encoded as signed 16 bit
  AEA: false          # informational; AEA responses are handled automatically
```

When the laser object is created, pytla reads the file and generates one
method per register, named `_` + `fnname`:

```python
laser._mode()      # read: returns the 2 data bytes, e.g. b"\x00\x02"
laser._mode(2)     # write 2, returns the 2 data bytes of the reply
```

Each generated method sends the 4-byte packet, checks the checksum and
status, and raises the same exceptions as the standard registers
(`ExecutionError`, `CPException`, `CommunicationError`). Registers that
answer through the AEA mechanism (strings, arrays) are read in full
automatically.

Guidelines:

- Use lowercase `fnname`s that are valid Python identifiers.
- Do not reuse an address or `fnname` from the MSA register files unless
  you mean to override it.
- Mark registers `readonly: true` when the host must not write them. The
  generated method then takes no argument.
- Put the units and encoding in `description`; it shows up in `help()`
  and in the generated docs.

## 3. Write the class

```python
import os

from itla.itla12 import ITLA12

HERE = os.path.dirname(os.path.abspath(__file__))


class MyLaser(ITLA12):
    def __init__(self, serial_port, baudrate=9600, **kwargs):
        register_files = [os.path.join(HERE, "registers_mylaser.yaml")]
        super().__init__(serial_port, baudrate, register_files=register_files, **kwargs)
```

`register_files` entries can be:

- a path to a YAML file (absolute, or relative to the current working
  directory), or
- the bare name of a file bundled in `itla/registers/` (used for classes
  that ship inside pytla, e.g. `"registers_pp.yaml"`).

Build the path from `__file__` as above so it works no matter where your
users run their scripts.

The generated methods are attached to your class only, so they do not
appear on plain `ITLA12`/`ITLA13` objects.

## 4. Add user-friendly methods

Wrap the raw register methods so users work in physical units and named
modes, not bytes. From `PPLaser`:

```python
class Mode(IntEnum):
    normal = 0
    nodither = 1
    whisper = 2


class PPLaser(ITLA12):
    def get_mode(self):
        """get which low noise mode"""
        return Mode(int.from_bytes(self._mode(), "big"))

    def whispermode(self):
        """Enables whisper mode where all control loops
        are disabled resulting in a lower noise mode."""
        self._mode(Mode.whisper)
```

## 5. Override standard behaviour where your module differs

If your module departs from the MSA, override the affected method and say
why in the docstring. Pure Photonics modules do not report an RVE error for
an out-of-range first channel frequency, so `PPLaser` reads the range on
connect and checks it itself:

```python
    def connect(self):
        super().connect()
        self._frequency_max = self.get_frequency_max()
        self._frequency_min = self.get_frequency_min()

    def set_fcf(self, freq):
        if freq < self._frequency_min or freq > self._frequency_max:
            raise RVEError("The desired frequency is outside of the range for this laser.")
        super().set_fcf(freq)
```

Because `set_frequency` calls `set_fcf`, this fixes both.

## 6. Test without hardware

`tests/fake_laser.py` contains `FakeSerial`, a stand-in for `serial.Serial`
that speaks the ITLA packet protocol. It checks the checksum of every
packet it receives, stores register values, and can be scripted to return
execution errors, pending (CP) responses or AEA strings. `tests/test_pplaser.py`
shows how to test a vendor class with it:

```python
def test_modes(pplaser):
    laser, fake = pplaser
    laser.whispermode()
    assert fake.registers[0x90] == Mode.whisper
    assert laser.get_mode() is Mode.whisper
```

Run the suite with:

```bash
pip install -e ".[dev]"
pytest
```

The fake checks protocol framing and your unit conversions. It does not know
your module's timing or quirks, so also run your class against real
hardware before release, and note in your docstrings anything you have only
verified on the fake.

## 7. Contribute it

Classes for specific lasers are welcome in pytla itself. Open a pull request
with:

- the register YAML in `itla/registers/`,
- the class in `itla/`, exported from `itla/__init__.py`,
- tests using `FakeSerial`,
- any required order of operations (e.g. "set mode before starting a
  sweep") in the docstrings or the README.
