# pytla

[![tests](https://github.com/alexrkaufman/pytla/actions/workflows/tests.yml/badge.svg)](https://github.com/alexrkaufman/pytla/actions/workflows/tests.yml)

*pytla* the Python (Integrable) Tunable Laser Assembly library!

This is meant to be an open source and relatively user friendly way to interact
with Integrable Tunable Laser Assembly lasers.
The pytla package provides a base class `ITLA` that can be extended for specific
manufacturer requirements with another yaml register file to specify the new registers.


## Current Specs Followed

* [OIF-ITLA-MSA-01.3](https://www.oiforum.com/wp-content/uploads/2019/01/OIF-ITLA-MSA-01.3.pdf).
  * This communication scheme supports microITLA 1.1 devices as well.
* [OIF-ITLA-MSA-01.2](https://www.oiforum.com/wp-content/uploads/2019/01/OIF-ITLA-MSA-01.2.pdf).
  * Some older devices still adhere to the 1.2 standard. These can be accessed
    by setting `version='1.2` parameter on ITLA object initialization. Example below.
  * If you are receiving unexpected execution errors on register functions like
    `_fcf3` it is likely you need to use `version='1.2'`.

## Status

pytla is in active use at SpectrumLab to control ITLA lasers. The API may
still change before 1.0, and features are added as hardware becomes
available to test them. Bug reports and feature requests are welcome in the
[issue tracker](https://github.com/alexrkaufman/pytla/issues).

The protocol layer and the high-level API are covered by an automated test
suite that runs against a simulated laser, so no hardware is needed to run
it (see [Development](#development)). Behaviour that depends on a specific
module's timing still needs checking on real hardware.

Hidden functions for each register (names the same as each register but in lowercase)
are available. Some registers still don't have user friendly functions defined
for them.

## Examples

### default use (with MSA-01.3 lasers)

```python3
import itla
from itla.itla_errors import CPException

# initialize and connect to the laser
laser = itla.ITLA('/dev/ttyUSB0', 9600)
laser.connect()

# Set the frequency to 193.560 THz
laser.set_frequency(193.560)

# Set the power to 10 dBm
laser.set_power(10)

# Enabling takes some time, so the laser answers with "command pending"
# and a CPException is raised. Wait for the pending operation to finish
# before continuing.
try:
    laser.enable()
except CPException:
    laser.wait()

print(laser.get_frequency(), laser.get_power_output())

# disconnect() disables the laser output unless leave_on=True
laser.disconnect()
```

You can also use the laser as a context manager. The output is disabled and
the port closed when the block ends:

```python3
with itla.ITLA('/dev/ttyUSB0', 9600) as laser:
    laser.set_frequency(193.560)
    ...
```

More info about features available currently can be found in [pytla docs](https://alexrkaufman.github.io/pytla).

### version selection

You can also select the 1.2 spec if your laser does not yet support 1.3.
This is as simple as setting `version` in initialization of your `ITLA` object.

```python3
import itla

laser = itla.ITLA('/dev/ttyUSB0', 9600, version='1.2')
laser.connect()
laser.set_frequency(193.560)
```

#### Currently supported options under version

- [x] `version='1.3'` (OIF-ITLA-MSA-01.3)
- [x] `version='1.2'` (OIF-ITLA-MSA-01.2)

### Pure Photonics

We have also implemented a class for PurePhotonics lasers as an example of how
easy it can be for manufacturers to extend this library to control their own
ITLA based lasers.

```python3
import itla
from itla.itla_errors import CPException

pplaser = itla.PPLaser('/dev/ttyUSB0')
pplaser.connect()

pplaser.set_frequency(193.560)
pplaser.set_power(10)

try:
    pplaser.enable()
except CPException:
    pplaser.wait()

pplaser.whispermode()
```


## Paradigm

The basic paradigm we have used for implementing this library is one in which
functions are created for all registers based on a yaml file specifying and
describing each register. These are all implemented as hidden functions with a
single underscore.

For simplicity all ITLA register functions are named as follows: assuming
we have some register named `REGISTER` in the ITLA documentation the
corresponding function would be `_register()`.

## For Manufacturers

If you would like to have a specific class available for your particular type of
laser please create a yaml file as specified below and submit it for inclusion.
Please also provide any details for the order of operations required to enable
or activate your features.

**See [EXTENDING.md](EXTENDING.md) for a step-by-step guide**, using the Pure
Photonics class as a worked example. In short, describe each additional
register in a yaml file:

```yaml
REGISTERNAME:
  register: 0xFF
  fnname: registername
  description: >
    Here we provide a description of this particular register for documentation
    purposes. It is best to format this the same way you would a docstring as it
    will be read as a docstring.
  readonly: [true/false]
  AEA: [true/false]
  signed: [true/false]
```

and pass it to a subclass of `ITLA13` (or `ITLA12`):

```python3
import os

from itla.itla13 import ITLA13

HERE = os.path.dirname(os.path.abspath(__file__))


class MyLaser(ITLA13):

    def __init__(self, port, baudrate=9600):
        register_files = [os.path.join(HERE, 'myregisters.yaml')]
        super().__init__(port, baudrate, register_files=register_files)

    def myfunction(self):
        """Read REGISTERNAME and return it as an integer."""
        response = self._registername()
        return int.from_bytes(response, 'big')
```

Realistically, unless you are OIF and you are defining a 1.4 or 2.0 spec,
you should not need to write a class that depends directly on `ITLABase`.
Instead, you are likely adding functionality to the 1.3 (or older) standard.

## Development

```bash
pip install -e ".[dev]"
pytest
```

The tests use `tests/fake_laser.py`, a simulated serial device that speaks the
ITLA packet protocol, so they run without a laser. They run automatically on
every push and pull request (Linux, Windows and macOS).

## Acknowlegements

This work was done as a part of projects for

* Montana State University
* Spectrum Lab
