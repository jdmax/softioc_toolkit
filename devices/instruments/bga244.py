"""SRS BGA244 / BGA244HP binary gas analyzer, RS-232 via a serial-to-Ethernet adapter.

The adapter must pass raw TCP (not Telnet) and match the analyzer's RS-232
settings: 9600 baud by default, 8 data bits, no parity, 1 stop bit, RTS/CTS
hardware flow control. The BGA244 is wired as a DCE, so a DTE adapter port
takes a straight-through cable. If the adapter can't do RTS/CTS it must hold
RTS asserted, or the analyzer may never answer.

Commands end with LF and replies with CR LF. Every query names its units, so
readings don't change if someone picks other units on the front panel.

Only the everyday controls are exposed. Everything else (REL, limits, heaters,
analog I/O, averaging, ...) stays as set on the front panel or in BGAMon. The
analyzer keeps its own configuration in flash, so the IOC reads mode, gases and
pressure from it at start (and every CONFIG_EVERY reads) and writes them only
when one of the output PVs is changed.

PVs (channel name {ch} taken from settings 'channels', one entry):
    {ch}_RI1        aIn        primary gas concentration, %      (Binary mode)
    {ch}_RI2        aIn        secondary gas concentration, %    (Binary mode)
    {ch}_Purity     aIn        purity, dW/W in %                  (Purity mode)
    {ch}_Unc        aIn        analyzer's accuracy estimate, +/- % (Binary, Purity)
    {ch}_TI         aIn        gas temperature, C
    {ch}_PI         aIn        pressure used for the analysis, psi
    {ch}_SOS        aIn        measured speed of sound, m/s
    {ch}_NSOS       aIn        speed of sound normalized to 20 C, 1 atm, m/s
    {ch}_Status     mbbIn      most important condition in BGA status register 0
    {ch}_PSrc       mbbIn      where the analysis pressure comes from
    {ch}_GasP_Name  stringIn   primary gas name if in GASES, else what the analyzer reports
    {ch}_GasS_Name  stringIn   secondary gas name
    {ch}_Mode       mbbOut     Binary / Purity / Physical
    {ch}_GasP       stringOut  primary gas: CAS number, USER/<name>, or a name in GASES
    {ch}_GasS       stringOut  secondary gas, same forms
    {ch}_PSet       aOut       user-entered pressure, psia; used when _PSrc is User

Concentrations are mole fractions unless the analyzer is set to mass fraction.
Readings that don't apply to the current mode, or that the analyzer reports as
invalid (9.9E37, e.g. no signal), are marked INVALID with their last value kept.
"""
import logging
import math
import re
from softioc import builder, alarm
from ..telnet_base import TelnetDevice, TelnetConnection

# Common gases: CAS number -> (display name, names accepted by _GasP / _GasS).
# Any other gas in the analyzer's table can be set by its CAS number.
GASES = {
    '14762-55-1': ('Helium-3', ['He3', 'He-3', 'Helium-3']),
    '7440-59-7': ('Helium-4', ['He', 'He4', 'He-4', 'Helium', 'Helium-4']),
    '1333-74-0': ('Hydrogen', ['H2', 'Hydrogen']),
    '7782-39-0': ('Deuterium', ['D2', 'Deuterium']),
    '7440-01-9': ('Neon', ['Ne', 'Neon']),
    '7727-37-9': ('Nitrogen', ['N2', 'Nitrogen']),
    '7782-44-7': ('Oxygen', ['O2', 'Oxygen']),
    '7440-37-1': ('Argon', ['Ar', 'Argon']),
    '132259-10-0': ('Air, dry', ['Air']),
    '124-38-9': ('Carbon dioxide', ['CO2', 'Carbon dioxide']),
    '74-82-8': ('Methane', ['CH4', 'Methane']),
    '7732-18-5': ('Water', ['H2O', 'Water']),
    '7439-90-9': ('Krypton', ['Kr', 'Krypton']),
    '7440-63-3': ('Xenon', ['Xe', 'Xenon']),
    '2551-62-4': ('Sulfur hexafluoride', ['SF6']),
}
_ALIASES = {alias.lower(): cas for cas, (_, aliases) in GASES.items() for alias in aliases}
_NAMES = {cas.replace('-', ''): name for cas, (name, _) in GASES.items()}

MODES = ['Binary', 'Purity', 'Physical']                  # MSMD 1, 2, 3
PRESSURE_SOURCES = ['Analog In 1', 'Analog In 2', 'User']  # PRAC 1, 2, 3

# (bit in BG0 status register, label, severity), most important first.
# _Status shows the first one that is set, or OK.
STATUS = [
    (15, 'System fault', 'MAJOR'),
    (5, 'No signal', 'MAJOR'),
    (9, 'Bad pressure', 'MAJOR'),
    (10, 'Condensation', 'MAJOR'),
    (3, 'Below range', 'MAJOR'),
    (4, 'Above range', 'MAJOR'),
    (2, 'Stopped', 'MINOR'),
    (1, 'Degas on', 'MINOR'),
    (7, 'Cell below 0 C', 'MINOR'),
    (8, 'Cell above 70 C', 'MINOR'),
    (6, 'Temp sensor mismatch', 'MINOR'),
    (11, 'Factory safe mode', 'MINOR'),
    (0, 'Two solutions', 'MINOR'),
]

OVERLOAD = 1e37   # the analyzer returns 9.9E37 for an invalid measurement


def resolve_gas(value):
    """Turn what was typed into _GasP/_GasS into what GASP/GASS expect."""
    value = value.strip()
    if value.lower() in _ALIASES:
        return _ALIASES[value.lower()]
    if value.lower().startswith('user/'):
        return 'USER/' + value[5:]
    return value


def gas_name(cas):
    """Display name for a gas as reported by GASP?/GASS?"""
    return _NAMES.get(cas.replace('-', ''), cas)[:39]


class CommandError(Exception):
    """The analyzer is answering but rejected a command (see Error Codes in the manual)."""


class Device(TelnetDevice):
    """PVs and read/set logic for an SRS BGA244 binary gas analyzer"""

    # suffix: (description, units, precision)
    READINGS = {
        'RI1': ('Primary gas concentration', '%', 4),
        'RI2': ('Secondary gas concentration', '%', 4),
        'Purity': ('Purity dW/W', '%', 4),
        'Unc': ('Estimated accuracy', '%', 4),
        'TI': ('Gas temperature', 'C', 3),
        'PI': ('Analysis pressure', 'psi', 2),
        'SOS': ('Speed of sound', 'm/s', 3),
        'NSOS': ('Speed of sound at 20 C, 1 atm', 'm/s', 3),
    }
    CONFIG_EVERY = 10   # reads between refreshes of gases and pressure setup

    def _name(self, suffix):
        return f'{self.ch}_{suffix}'

    def _pv(self, suffix):
        return self.pvs[self._name(suffix)]

    def _create_pvs(self):
        self.ch = self._skip_none_channels()[0]
        self._reads = 0

        for suffix, (desc, egu, prec) in self.READINGS.items():
            name = self._name(suffix)
            self.pvs[name] = builder.aIn(name, DESC=desc, EGU=egu, PREC=prec, **self.sevr)

        status = [('OK', 'NO_ALARM')] + [(label, sevr) for _, label, sevr in STATUS]
        self.pvs[self._name('Status')] = builder.mbbIn(
            self._name('Status'), *status, DESC='Analyzer status')
        self.pvs[self._name('PSrc')] = builder.mbbIn(
            self._name('PSrc'), *PRESSURE_SOURCES, DESC='Analysis pressure source')
        for gas in ('GasP', 'GasS'):
            self.pvs[self._name(gas + '_Name')] = builder.stringIn(self._name(gas + '_Name'))
            self.pvs[self._name(gas)] = builder.stringOut(
                self._name(gas), on_update_name=self.do_sets, always_update=True)

        self.pvs[self._name('Mode')] = builder.mbbOut(
            self._name('Mode'), *MODES, on_update_name=self.do_sets, DESC='Instrument mode')
        self.pvs[self._name('PSet')] = builder.aOut(
            self._name('PSet'), on_update_name=self.do_sets,
            DESC='User pressure', EGU='psia', PREC=2, DRVL=0, DRVH=150)

    def _create_connection(self):
        return DeviceConnection(
            self.settings['ip'],
            self.settings['port'],
            self.settings['timeout'],
        )

    def read_outs(self):
        """Read the analyzer's configuration into the output PVs at the start of the IOC"""
        try:
            self._read_config()
        except (OSError, CommandError) as e:
            logging.error("BGA244 configuration read failed: %s", e)

    def _read_config(self):
        self._set_mode(self.t.read_mode())
        for which in ('P', 'S'):
            gas = self.t.read_gas(which)
            self._pv('Gas' + which).set(gas, process=False)
            self._pv('Gas' + which + '_Name').set(gas_name(gas))
        self._pv('PSet').set(self.t.read_user_pressure(), process=False)
        source = self.t.read_pressure_source()
        if 1 <= source <= len(PRESSURE_SOURCES):
            self._pv('PSrc').set(source - 1)

    def _set_mode(self, mode):
        if 1 <= mode <= len(MODES):
            self._pv('Mode').set(mode - 1, process=False)

    def do_sets(self, new_value, pv):
        """Write a changed output PV to the analyzer, then read the configuration back"""
        suffix = pv.replace(self.device_name + ':', '')[len(self.ch) + 1:]
        try:
            if suffix == 'Mode':
                self.t.set_mode(int(new_value) + 1)
            elif suffix in ('GasP', 'GasS') and new_value.strip():
                self.t.set_gas(suffix[-1], resolve_gas(new_value))
            elif suffix == 'PSet':
                self.t.set_user_pressure(new_value)
        except CommandError as e:
            logging.error("BGA244 %s", e)   # e.g. error 26, unknown gas
        except OSError:
            self.reconnect()
            return
        try:
            self._read_config()   # show what the analyzer actually took
        except (OSError, CommandError) as e:
            logging.error("BGA244 configuration read failed: %s", e)

    async def do_reads(self):
        try:
            mode = self.t.read_mode()
            values = self.t.read_values(mode)
            status = self.t.read_status()
            self._reads += 1
            if self._reads % self.CONFIG_EVERY == 0:
                self._read_config()
        except (OSError, CommandError) as e:
            logging.error("BGA244 read failed: %s", e)
            for suffix in list(self.READINGS) + ['Status']:
                self.set_alarm(self._name(suffix))
            self.reconnect()
            return False

        self._set_mode(mode)
        for suffix in self.READINGS:
            self._set_reading(suffix, values.get(suffix))
        self._pv('Status').set(self._status_index(status))
        return True

    def _set_reading(self, suffix, value):
        pv = self._pv(suffix)
        if value is None or not math.isfinite(value) or abs(value) >= OVERLOAD:
            pv.set(pv.get(), severity=alarm.INVALID_ALARM, alarm=alarm.UDF_ALARM)
        else:
            pv.set(value)

    @staticmethod
    def _status_index(bits):
        for i, (bit, _, _) in enumerate(STATUS):
            if bits >> bit & 1:
                return i + 1
        return 0


class DeviceConnection(TelnetConnection):
    """RS-232 commands to an SRS BGA244 through a serial-to-Ethernet adapter"""

    number = re.compile(r'[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?')

    def __init__(self, host, port, timeout):
        super().__init__(host, port, timeout)
        self._rejected = set()   # commands already logged as rejected, to log each once
        try:
            self.tn.read_until(b'\0', timeout=0.3)   # drain anything left on the adapter
            self._send('*CLS')                        # clear status and the error buffer
        except Exception as e:
            logging.error(f"BGA244 init failed on {self.host}: {e}")

    def _send(self, cmd):
        self.tn.write(bytes(cmd + '\n', 'ascii'))

    def query(self, cmd):
        """Send a query and return its reply.

        Raises CommandError if the analyzer rejects the query (it then still
        answers LERR?), or OSError if it doesn't answer at all.
        """
        try:
            self._send(cmd)
            data = self.tn.read_until(b'\n', timeout=self.timeout)
        except Exception as e:
            raise OSError(f'{cmd!r} on {self.host}: {e}')
        if data.endswith(b'\n') and data.strip():
            return data.decode('ascii', errors='replace').strip()
        if data.strip():
            raise OSError(f'{cmd!r} on {self.host}: partial reply {data!r}')
        raise CommandError(f'rejected {cmd!r}: error {self.last_error()}')

    def last_error(self):
        """Pop the oldest code from the error buffer (0 = none). See Error Codes in the manual."""
        try:
            self._send('LERR?')
            data = self.tn.read_until(b'\n', timeout=self.timeout)
            return int(data.strip())
        except Exception as e:
            raise OSError(f'no response from BGA244 on {self.host}: {e}')

    def value(self, cmd):
        """Numeric reply to a query; CommandError if rejected, OSError if no reply."""
        data = self.query(cmd)
        m = self.number.search(data)
        if not m:
            raise OSError(f'{cmd!r} on {self.host}: cannot parse {data!r}')
        return float(m.group())

    def reading(self, cmd):
        """Like value(), but a rejected query gives None (shown INVALID) instead of failing the read."""
        try:
            value = self.value(cmd)
            self._rejected.discard(cmd)
            return value
        except CommandError as e:
            if cmd not in self._rejected:
                logging.warning("BGA244 %s", e)
                self._rejected.add(cmd)
            return None

    def command(self, cmd):
        """Send a set command; it has no reply, so check the error buffer afterwards."""
        try:
            self._send(cmd)
        except Exception as e:
            raise OSError(f'{cmd!r} on {self.host}: {e}')
        code = self.last_error()
        if code:
            raise CommandError(f'rejected {cmd!r}: error {code}')

    # ------------------------------------------------------------ readings

    def read_mode(self):
        """Instrument mode: 1 Binary, 2 Purity, 3 Physical"""
        return int(self.value('MSMD?'))

    def read_status(self):
        """BGA status register 0, unlatched"""
        return int(self.value('BG0I?'))

    def read_values(self, mode):
        """Readings that apply in this mode, keyed by PV suffix; None if rejected."""
        values = {}
        if mode == 1:
            values['RI1'] = self.reading('RATO? 1 %')
            values['RI2'] = self.reading('RATO? 2 %')
        if mode == 2:
            values['Purity'] = self.reading('PUDL? %')
        if mode in (1, 2):
            values['Unc'] = self.reading('UNCT? %')
        values['TI'] = self.reading('TCEL? C')
        values['PI'] = self.reading('PRES? psi')
        values['SOS'] = self.reading('SSOS? m/s')
        values['NSOS'] = self.reading('NSOS? m/s')
        return values

    # -------------------------------------------------------- configuration

    def read_gas(self, which):
        """CAS number (or USER/<name>) of the primary ('P') or secondary ('S') gas"""
        return self.query(f'GAS{which}?')

    def set_gas(self, which, gas):
        self.command(f'GAS{which} {gas}')

    def set_mode(self, mode):
        self.command(f'MSMD {mode}')

    def read_pressure_source(self):
        """1 Analog In 1, 2 Analog In 2, 3 User entered"""
        return int(self.value('PRAC?'))

    def read_user_pressure(self):
        """User-entered pressure in psia, whether it is stored as absolute or gauge"""
        pressure = self.value('PUSR? psi')
        if int(self.value('PRSU? 3')) == 1:   # stored as gauge: add ambient
            pressure += self.value('PRAM? psi')
        return pressure

    def set_user_pressure(self, psia):
        """Store the user-entered pressure as absolute, in psi"""
        self.command('PRSU 3,0')
        self.command(f'PUSR {psia:g} psi')
