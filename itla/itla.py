import os

import serial
import yaml
from serial.serialutil import SerialException

from . import logger
from .itla_errors import (
    AEAException,
    CIEError,
    CIIError,
    CIPError,
    CommunicationError,
    CPException,
    EREError,
    EROError,
    ExecutionError,
    EXFError,
    IVCError,
    NOPException,
    RNIError,
    RNWError,
    RVEError,
    VSEError,
)
from .utils import compute_checksum


def _fresh(error):
    """Return a new exception of the same type and message as ``error``.

    The error tables hold template instances. Raising those directly would
    reuse one object for every failure, so each raise would carry the
    traceback and context of all earlier ones.
    """
    return type(error)(*error.args)


REGISTER_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "registers")


def resolve_register_file(register_file):
    """Return the path of a register yaml file.

    Paths to existing files (absolute, or relative to the current working
    directory) are used as given. Bare names such as ``"registers_itla.yaml"``
    are looked up in the register files that ship with pytla.
    """
    if os.path.isfile(register_file):
        return register_file
    bundled = os.path.join(REGISTER_DIR, register_file)
    if os.path.isfile(bundled):
        return bundled
    raise FileNotFoundError(
        f"Register file {register_file!r} not found as a path or in {REGISTER_DIR}"
    )


class ITLABase:
    """
    A class that represents the an ITLA
    and exposes a user friendly API for controlling functionality.

    Things to figure out

      * What should be exposed to the user?
      * Can we abstract away the concept of registers and stuff
        in here so you don't have to deal with it.

    There are some functions that could be implemented like set_fatalstatus.
    I think this is probably a bad idea even though it isnt write only.

    set_frequency is my platonic ideal for the higher level functions.
    """

    _nop_errors = {
        0x00: "OK: No errors.",
        0x01: RNIError("RNI: Register not implemented."),
        0x02: RNWError("RNW: Register not writable"),
        0x03: RVEError("RVE: Register Value range Error."),
        0x04: CIPError("CIP: Command Ignored due to Pending operation"),
        0x05: CIIError("CII: Command Ignored Initializing"),
        0x06: EREError("ERE: Extended address Range Error (address invalid)"),
        0x07: EROError("ERO: Extended address is read only"),
        0x08: EXFError("EXF: Execution general failure"),
        0x09: CIEError("CIE: Command ignored while module's optical output is enabled"),
        0x0A: IVCError("IVC: Invalid configuration command ignored."),
        0x0B: NOPException(),
        0x0C: NOPException(),
        0x0D: NOPException(),
        0x0E: NOPException(),
        0x0F: VSEError("VSE: Vendor specific error"),
    }

    _response_status = {
        0x00: "OK",
        0x01: ExecutionError("Command returned execution error."),
        0x02: AEAException(
            "AEA: automatic extended addressing " + "being returned or ready to write."
        ),
        0x03: CPException("CP: Command not complete, pending."),
    }

    def __init__(self, serial_port, baudrate, timeout=0.5, register_files=None):
        """Set up the laser object and generate its register methods.

        No connection is made until `connect` is called (or the object is
        used in a ``with`` block).

        :param serial_port: serial port name, e.g. ``'/dev/ttyUSB0'`` or ``'COM3'``.
        :param baudrate: serial baud rate, typically 9600.
        :param timeout: read timeout in seconds for each response.
        :param register_files: register yaml files to load. Each entry is a
            path to a yaml file or the name of one of the files bundled in
            ``itla/registers``. See EXTENDING.md for the format.
        """
        self._port = serial_port
        self._baudrate = baudrate
        self._timeout = timeout
        self._device = None

        if register_files is None:
            register_files = []

        # this function creates register functions
        def mkfn(*, fnname, register, description, readonly, signed, **_):
            # _ here to absorb unused things. This way the yaml
            # can contain more info without causing errors here.
            if readonly:

                def reg_fun(self):
                    self.send_command(register, signed=signed)
                    return self.get_response(register)

            else:

                def reg_fun(self, data=None):
                    self.send_command(register, data, signed=signed)
                    return self.get_response(register)

            reg_fun.__doc__ = description
            reg_fun.__name__ = fnname
            return reg_fun

        # The generated methods are attached to the class of this object (not
        # to ITLABase) so that e.g. Pure Photonics registers do not leak onto
        # plain ITLA13 objects and 1.3-only registers do not leak onto ITLA12.
        for register_file in register_files:
            with open(resolve_register_file(register_file), "r") as register_yaml:
                register_spec = yaml.safe_load(register_yaml)

            for register_name in register_spec:
                register_data = register_spec[register_name]
                setattr(
                    type(self), "_" + register_data["fnname"], mkfn(**register_data)
                )

    def __enter__(self):
        """Connect to the laser when entering a ``with`` block.

        ``with ITLA(port, baudrate) as laser:`` connects on entry and
        disconnects (disabling the laser output) on exit.

        :returns: this laser object.
        """
        self.connect()
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        """Disconnect from the laser when leaving a ``with`` block.

        The laser output is disabled first; see `disconnect`.
        Exceptions raised inside the block are not suppressed.
        """
        self.disconnect()

    def __del__(self):
        """Disconnect (and disable the laser) when the object is garbage
        collected, if it is still connected.

        Errors are ignored here because the interpreter may be shutting down.
        """
        try:
            if self._device is not None and self._device.is_open:
                self.disconnect()
        except Exception:
            pass

    def connect(self):
        """Establishes a serial connection with the port provided

        **For some reason on Linux opening the serial port causes some
        power output from the laser before it has been activated. This behavior
        does not occur on Windows.**

        """
        try:
            self._device = serial.Serial(
                self._port, self._baudrate, timeout=self._timeout
            )
        except SerialException:
            raise SerialException("Connection to " + self._port + " unsuccessful.")

    def disconnect(self, leave_on=False):
        """Ends the serial connection to the laser.

        By default the laser output is disabled before the port is closed.
        The port is closed even if disabling the laser raises an error
        (the error is then re-raised). A "command pending" answer to the
        disable command is not treated as an error.

        :param leave_on: if True, leave the laser output in its current state.
        :returns: None
        """
        if self._device is None or not self._device.is_open:
            return

        try:
            if not leave_on:
                self.disable()
        except CPException:
            # The disable command was accepted and is still in progress.
            pass
        finally:
            self._device.close()

    def send_command(self, register, data=None, signed=False):
        """Build a 4 byte command packet and write it to the laser.

        Most users should call the register methods (e.g. ``_pwr()``) or the
        high level methods instead, which also read the response.

        :param register: register address (0-255).
        :param data: 16 bit value to write, or None to read the register.
        :param signed: encode ``data`` as a signed 16 bit integer.
        :returns: None
        """

        write = data is not None

        # convert to register to a bytestring
        register_bytes = register.to_bytes(1, "big")

        # convert data to bytestring
        if write:
            data_bytes = data.to_bytes(2, "big", signed=signed)

        else:
            data_bytes = (0).to_bytes(2, "big")

        # compute the checksum
        checksum = compute_checksum(
            (write.to_bytes(1, "big") + register_bytes + data_bytes).hex()
        )

        # compute and convery header to bytestring
        header = checksum * 16 + write
        header_bytes = header.to_bytes(1, "big")

        # form full command and send.
        command = header_bytes + register_bytes + data_bytes
        self._device.write(command)

    def get_response(self, register):
        """Read and check the response to a command sent with `send_command`.

        The checksum, status bits and echoed register are checked. Status
        errors are raised as `ExecutionError` (XE) or `CPException`
        (command pending); AEA responses are followed by reading the
        extended address register with `read_aea`.

        :param register: the register the command was sent to.
        :returns: the 2 data bytes of the response, or the full AEA payload.
        :raises CommunicationError: on a missing/short response, bad checksum
            or register mismatch.
        """
        # read four bytes
        response = self._device.read(4)

        logger.debug(f"response: {response.hex()}")

        if len(response) != 4:
            raise CommunicationError(
                f"Expected a 4 byte response from {self._port} but got "
                f"{len(response)} byte(s) ({response.hex() or 'nothing'}) within "
                f"{self._timeout} s. Check the port, baudrate and that the "
                "laser is powered."
            )

        # get the checksum and ... check it.
        checksum = int(response.hex()[0], 16)
        computed_checksum = compute_checksum(response.hex())

        if computed_checksum != checksum:
            raise CommunicationError(
                f"Communication error expected {checksum} got " + f"{computed_checksum}"
            )

        status = int(f"{response[0]:08b}"[-2:], 2)
        logger.debug(f"status: {status}")

        if status == 0x02:
            # AEA: the data is read through the extended address register.
            return self.read_aea()

        if status != 0x00:
            raise _fresh(self._response_status[status])

        if register != response[1]:
            raise CommunicationError(
                "The returned register does not match "
                + "the register sent to the device. "
                + f"Got {response[1]} expected {register}."
            )

        return response[2:]

    @staticmethod
    def _decode_string(response_bytes):
        """Decode a null terminated string returned through AEA.

        Everything from the first null byte on (terminator and padding)
        is dropped.
        """
        return response_bytes.split(b"\0", 1)[0].decode("utf-8", errors="replace")

    def upgrade_firmware(self, firmware_file):
        """Not implemented: firmware upgrade over the serial link.

        The intended sequence is outlined in the comments below. Firmware
        upgrades are vendor specific in practice; use the vendor's tool.

        :raises NotImplementedError: always.
        """

        # STEPS:
        # 1) release
        # 2) set baudrate to 115200
        # 3) disconnect and reconnect at update baudrate
        # 4) send dlconfig signal
        # 5) ????
        # 6) profit
        raise NotImplementedError("Firmware upgrade is not implemented yet.")


class ITLA:
    """
    The class that users should interface and create ITLA objects from.
    Basically just used to select the appropriate subclass of ITLABase.
    """

    def __new__(cls, *args, version="1.3", **kwargs):
        """
        this function is executed on initialization of an object before
        __init__ here we divert the initialization process to initialize
        one of the subclasses of ITLABase.

        I would love it if there were a way to make everything a
        subclass of ITLA and merge the ITLA and ITLABase classes.
        This would streamline some things and make it easier to do type
        checking since it only makes sense that all ITLA laser objects would
        be subclasses of ITLA not some random arbitrary ITLABase.

        The current issue in doing this is that we end up with a circular
        import I think.
        """
        from .itla12 import ITLA12
        from .itla13 import ITLA13

        class_dict = {
            "1.3": ITLA13,
            "1.2": ITLA12,
        }

        return class_dict[version](*args, **kwargs)
