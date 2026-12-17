# CHANGELOG

## Unreleased

### Fixed

- `ITLA13` (the default `ITLA()` class) loaded the 1.2 register file, so 1.3
  features (`set_frequency`, `get_frequency`, `set_channel`, `get_channel`,
  `set_grid`, `get_grid`, frequency thresholds) raised `AttributeError`.
- `set_grid` encoded every spacing below 100 GHz (and above 999.9 GHz) wrongly,
  e.g. `set_grid(50)` set 500 GHz.
- `get_grid_min` raised `UnboundLocalError` instead of the real error.
- `get_temp` reported negative temperatures as large positive values.
- 1.3 frequency thresholds added the MHz part 10x too large.
- `with ITLA(...) as laser:` bound `laser` to `None`.
- `disconnect()` failed before `connect()`, and left the port open if
  disabling the laser raised.
- No response from the laser raised `IndexError`; it now raises
  `CommunicationError` with a hint.
- `wait()` could return while the laser still reported pending operations in
  the NOP pending flags.
- Register files outside the package could not be loaded, so the documented
  way of adding vendor registers did not work.
- Generated register methods leaked between laser classes.
- Pure Photonics: `cleanjump_calibration` crashed while polling and its log
  messages failed to format.
- Each error now raises a new exception object, so tracebacks no longer
  accumulate earlier failures.
- The `set_fcf` out-of-range log message showed the wrong frequency.

### Changed

- String getters (`get_manufacturer`, `get_model`, `get_serialnumber`, ...)
  return the text without the trailing null byte(s).
- `nop()` returns the NOP register value instead of `None`.
- `wait()` takes an optional `timeout` (seconds).
- Checksum and register-mismatch errors raise `CommunicationError`
  (a subclass of `Exception`, so existing handlers still work).
- `disconnect()` does not raise if the disable command is answered with
  "command pending".
- `dither_disable()` keeps the waveform setting.
- `upgrade_firmware()` raises `NotImplementedError` instead of `Warning`.
- `PPLaser.set_mode` validates its argument; `PPLaser` accepts `timeout`.
- Replaced the deprecated `pkg_resources` with a path relative to the package.

### Added

- Test suite (`pytest`) running against a simulated laser
  (`tests/fake_laser.py`); no hardware needed. `pip install -e ".[dev]"`.
- GitHub Actions CI on Linux (Python 3.8-3.13), Windows and macOS.
- Raw register access for GenCfg, IOCap, DLConfig and DLStatus on both 1.2
  and 1.3 (`get_general_module_configuration`, `get_iocap`, ...), replacing
  `NotImplementedError` stubs.
- `PPLaser.get_cleansweep_offset`.
- `EXTENDING.md`: guide for adding a laser.

## v0.2.0

- f3fora: reformatted code
- f3fora: (feat)replaced print statements with logger.debug
- alexrkaufman: (feat) added a wait function
- f3fora: (feat) fixed set frequency to disable ftf and only set first frequency
- f3fora: (feat) added fine tuning range functions
- alexrkaufman: fixed typo errors in sleep_time
- alexrkaufman: removed set_wavelength and other wavelength functions
- f3fora: (feat) refactored reset function to use IntFlag
- f3fora: (feat) added wait_until_enabled and wait_until_disabled
- alexrkaufman: updated readme for clarity
- f3fora: (feat) added mode data type for controling pplaser
- f3fora: (feat) corrected float to integer rounding operations
- alexrkaufman: removed star imports
- alexrkaufman: (feat) adding logger to pplaser
- alexrkaufman: (feat) implement waveform setting in dither_enable
- alexrkaufman: updated documentation in itla 12 to include references to OIF MSA sections
