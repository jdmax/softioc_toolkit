# softioc_toolkit: EPICS IOCs in Python

A Python framework for running EPICS IOCs (Input/Output Controllers) for scientific
instrumentation, built on [pythonSoftIOC](https://diamondlightsource.github.io/pythonSoftIOC/master/index.html).
It is meant for physics labs that need to bring temperature controllers, pressure gauges,
power supplies, flow controllers, motors and similar devices onto EPICS without writing
C or building an EPICS base.

**New to the toolkit?** The [interactive introduction](https://jdmax.github.io/softioc_toolkit/)
runs a simulated lab in the browser: change a setpoint on a Phoebus screen and follow it to
the instrument, edit a `settings.yaml` and see the PVs it makes, and drive the IOC manager
from a terminal. Its source is [`docs/index.html`](docs/index.html).

## Features

- **Driver library**: Modbus TCP, Telnet/serial-over-Ethernet and software drivers for
  about 30 instruments, in [`devices/`](devices/README.md)
- **YAML configuration**: each IOC is one entry in a deployment's `settings.yaml`
- **IOC management**: start, stop and watch IOCs over EPICS (`ioc_manager.py`) or from a
  terminal UI (`tools/ioc_cli.py`)
- **Phoebus/CS-Studio screens**: templates and subpanels for the drivers, plus a generator
  for IOC control panels
- **Optional logic IOCs**: a CSV archiver with a web viewer, and a target state machine

## How it is used

This repository holds the code that every lab shares. Each lab or experiment has its own
**deployment** repository, which holds only its configuration and mounts this toolkit as a
git submodule at `core/`:

```
mylab_epics/                  ← a deployment repository
├── core/                     ← git submodule: this toolkit
├── settings.yaml             ← the lab's IOCs: PV prefix, devices, addresses, alarm limits
├── local_devices/            ← drivers that only make sense for this lab (optional)
├── gui/                      ← the lab's Phoebus screens
├── commander.sh              ← wrappers that run core/ scripts from this folder
└── start_ioc_manager.sh
```

A fix or new driver is made once here, and each deployment picks it up by updating its
`core/` submodule, when it is ready to. Each deployment stays pinned to a known toolkit
commit until then.

[Create a new deployment](#creating-a-new-deployment) from the template in `template/`.

## Repository layout

```
softioc_toolkit/
├── master_ioc.py             ← runs one IOC from settings.yaml (-i <name>)
├── ioc_manager.py            ← manager IOC: starts, stops and resets the other IOCs over EPICS
├── commander.sh              ← runs the Commander terminal UI (tools/ioc_cli.py)
├── start_ioc_manager.sh      ← runs ioc_manager.py in a detached screen session
├── requirements.txt
├── devices/                  ← driver library (see devices/README.md)
│   ├── base_device.py        ← BaseDevice ABC
│   ├── modbus_base.py        ← ModbusDevice + ModbusConnection
│   ├── telnet_base.py        ← TelnetDevice + TelnetConnection
│   ├── instruments/          ← one driver per instrument model
│   │   ├── examples/         ← a settings.yaml entry for every driver
│   │   └── gui/              ← Phoebus templates, subpanels and the IOC panel generator
│   ├── logic/                ← archiver and status IOC
│   └── tests/
├── tools/
│   ├── ioc_cli.py            ← Commander: curses terminal UI for IOCs, PVs and logs
│   ├── archive_viewer/       ← Streamlit viewer for the archiver's CSV files
│   ├── latency_test.py       ← caput → callback round-trip benchmark
│   ├── stress_test.py        ← burst-write throughput benchmark
│   └── vaunix_shim/          ← USB-to-TCP shim for Vaunix Lab Bricks (runs on a Pi)
├── docs/index.html           ← interactive introduction, served by GitHub Pages
└── template/                 ← template for a new deployment repository
```

All scripts work on the deployment in the **current folder**: they read `settings.yaml`
from it, write `logs/` and `archive/` there, and import `local_devices.*` from it. Drivers
are imported from the toolkit, so module paths in `settings.yaml` look like this:

| Driver type | Module path |
|---|---|
| Instrument driver | `devices.instruments.<name>` |
| Toolkit logic IOC (archiver, status) | `devices.logic.<name>` |
| Deployment-specific driver | `local_devices.<name>` |

## Creating a new deployment

You need git, Python 3 and GNU Screen (`sudo apt install screen`) on the machine that
will run the IOCs.

### 1. Create the repository

Create an empty repository on GitHub (no README or license), then clone it:

```bash
git clone https://github.com/<you>/mylab_epics.git
cd mylab_epics
```

For a deployment with no remote yet, use `mkdir mylab_epics && cd mylab_epics && git init -b main` instead.

### 2. Add the toolkit and copy the template

```bash
git submodule add -b main https://github.com/jdmax/softioc_toolkit.git core
cp -r core/template/. .
```

`-b main` makes `git submodule update --remote` follow the toolkit's `main` branch. To
try a development branch instead, give its name.

The template gives you:

| File | What to do with it |
|---|---|
| `settings.yaml` | Edit (step 3) |
| `README.md` | Replace MYLAB with your deployment's name and prefix |
| `commander.sh`, `start_ioc_manager.sh` | Keep as they are |
| `.gitignore` | Keep; it ignores `venv/`, `logs/`, `archive/` and runtime state |
| `local_devices/` | Keep for your own drivers, or delete if you have none |
| `states.yaml` | Only used by the status IOC; delete it if you don't use one |
| `gui/liquifier.bob` | Example operator screen; replace with your own |

### 3. Configure `settings.yaml`

```yaml
general:
  prefix: MYLAB                       # every PV starts with this, e.g. MYLAB:Supply_PI
  log_dir: 'logs'                     # IOC screen logs, relative to the deployment folder
  epics_addr_list: '192.168.1.255'    # broadcast address(es) of the IOC network, or 'None'
  delay: 0.5                          # IOC manager heartbeat period, in seconds
```

With `epics_addr_list: 'None'`, the scripts leave Channel Access address settings to the
environment. Any other value sets `EPICS_CA_ADDR_LIST` to it and turns off
`EPICS_CA_AUTO_ADDR_LIST`.

Then replace the example IOCs with your own, one top-level key per IOC. Every driver has a
ready-to-paste entry in `core/devices/instruments/examples/<driver>.yaml`; the
[examples README](devices/instruments/examples/README.md) explains the keys they share
(`module`, `autostart`, `delay`, `channels`, `records`). A PV only alarms on limits you
give in `records` (`HIHI`/`LOLO` are MAJOR, `HIGH`/`LOW` MINOR). Remove the `status` and `archiver`
entries if you won't use them.

### 4. Install and test

```bash
python -m venv venv
source venv/bin/activate
pip install -r core/requirements.txt
python core/master_ioc.py -i ioc_load      # any IOC name from settings.yaml
```

The IOC starts in the foreground and opens the softioc shell; `softioc.dbl()` lists its PVs.
Exit with `Ctrl+D`.

### 5. Commit and push

```bash
git add .
git commit -m "New deployment from softioc_toolkit"
git push -u origin main
```

To set it up on the lab machine:

```bash
git clone --recurse-submodules https://github.com/<you>/mylab_epics.git
```

Then create the venv as in step 4.

## Updating a deployment

To move a deployment to the newest toolkit on its tracked branch:

```bash
git submodule update --remote core
git add core
git commit -m "Update softioc_toolkit"
git push
```

On the lab machine, `git pull --recurse-submodules` picks up both the deployment change
and the new toolkit commit. Restart the IOCs to load the new code.

To pin a deployment to a particular toolkit commit or tag instead:

```bash
git -C core checkout <commit-or-tag>
git add core
git commit -m "Pin softioc_toolkit to <commit-or-tag>"
```

### Changing the toolkit from a deployment

`core/` is a full clone of this repository, so you can fix a driver where you find the
problem:

```bash
cd core
git switch main                     # submodules start on a detached HEAD
# ...edit, test...
git commit -am "Fix ls336 heater range readback"
git push
cd ..
git add core
git commit -m "Update softioc_toolkit"
```

Other deployments get the fix the next time they update `core/`.

### Converting an older deployment

Deployments made before the toolkit became a submodule have copies of `master_ioc.py`,
`ioc_manager.py` and `tools/`, and a `devices/` submodule pointing at the old
`epics-device-lib` repository. To convert one:

1. Remove the copied framework files and the old submodule:
   `git rm -r master_ioc.py ioc_manager.py commander.sh start_ioc_manager.sh requirements.txt tools devices`
   (and `.gitmodules` if it only listed `devices`).
2. Add the toolkit: `git submodule add -b main https://github.com/jdmax/softioc_toolkit.git core`.
3. Copy `commander.sh`, `start_ioc_manager.sh` and `.gitignore` from `core/template/`.
4. In `settings.yaml`, change `logic_devices.archiver` and `logic_devices.status_ioc` to
   `devices.logic.archiver` and `devices.logic.status_ioc`, if you use them.
   `devices.instruments.*` paths don't change. If you have drivers of your own in
   `logic_devices/`, rename the folder to `local_devices/`
   (`git mv logic_devices local_devices`) and change their paths to `local_devices.<name>`.
5. Recreate the venv from `core/requirements.txt`, and test each IOC with
   `python core/master_ioc.py -i <name>`.

## Running IOCs

Each top-level key in `settings.yaml` (everything but `general`) defines one IOC. Run these
commands from the deployment folder; all three ways end up running
`core/master_ioc.py -i <name>`.

### Directly, in the foreground

```bash
python core/master_ioc.py -i pfeiffer-26x_1
```

The IOC runs in the current terminal and drops into the softioc interactive shell, where
`softioc.dbl()` lists its PVs. Use this to bring up a new device or debug a driver.

### With the IOC manager

`ioc_manager.py` is an IOC whose job is running the other IOCs. It creates a
`<PREFIX>:MAN` device with these PVs for every IOC in `settings.yaml`:

| PV | Type | Meaning |
|---|---|---|
| `<PREFIX>:MAN:<name>_control` | mbbOut | `0` Stop, `1` Run, `2` Reset |
| `<PREFIX>:MAN:<name>_hb` | aOut | Seconds since that IOC last updated its `_time` PV |
| `<PREFIX>:MAN:all` | mbbOut | Applies Stop/Run/Reset to every IOC with `autostart: True` |

Each IOC runs in its own detached GNU Screen session named after its settings key, with
the session log written to `general.log_dir`. The manager reads the IOC's PV names from
that log, and uses the heartbeat PVs to spot IOCs that have stopped updating.

```bash
./start_ioc_manager.sh                     # the manager, in a screen session named "ioc-manager"
caput MYLAB:MAN:all 1                      # start everything marked autostart
caput MYLAB:MAN:pfeiffer-26x_1_control 0   # stop one IOC
screen -r pfeiffer-26x_1                   # attach to a running IOC
```

`core/devices/instruments/gui/ioc/make_ioc_panel.py` generates a Phoebus panel with these
controls for every IOC in a `settings.yaml`.

### With the Commander terminal UI

```bash
./commander.sh
```

Commander is a curses interface to the same screen sessions. It doesn't need the IOC
manager: it can start and stop IOCs itself, and start, stop and restart the manager. The
main view lists every IOC with its run state and heartbeat. From there:

| Key | Action |
|---|---|
| `↑` / `↓` | Select an IOC |
| `Enter` | View that IOC's PVs, with live values and alarm severity; `Enter` again sets a writable PV |
| `p` | View all active PVs across all running IOCs |
| `s` / `x` / `r` | Start / stop / restart the selected IOC |
| `l` | Tail the selected IOC's log |
| `a` | Attach to its screen session (returns to Commander on detach) |
| `S` / `X` | Start all autostart IOCs / stop all running IOCs |
| `m` / `M` / `R` | Start / stop / restart the IOC manager |
| `?` | Help page |
| `q` / `Esc` | Quit, or go back from a sub-view |

Commander reads PV values over Channel Access with `aioca`, so it can watch IOCs from any
machine on the EPICS network. The start and stop keys only work on the machine where the
screen sessions run.

## Drivers

The driver library, its inheritance hierarchy, the telnet transport and the rules for
writing a new driver are documented in [`devices/README.md`](devices/README.md).

To add a driver, put it in `devices/instruments/` here, not in a deployment, so every
deployment can use it. Add a matching `devices/instruments/examples/<driver>.yaml`, and run
the tests (below). Only drivers that make no sense outside one deployment belong in that
deployment's `local_devices/`.

An AI assistant or coding agent can do much of this work. Give it the instrument's manual
and this repository, and it can usually write a working driver by following the existing
ones. Check the commands and units against the manual, and test the driver on the instrument
before relying on it.

## Logic IOCs

Two IOCs in `devices/logic/` don't talk to hardware. Both are optional.

- **Archiver** (`devices.logic.archiver`): for each running IOC, records the PVs listed
  under its `records:` to daily CSV files in `archive_path`. A value is written when it
  changes by more than `deadband` (relative), or when `time_increment` seconds pass. View
  the files with `core/tools/archive_viewer/start_archive_viewer.sh`, run from the
  deployment folder; it needs `streamlit`, `pandas` and `plotly`, which aren't in
  `requirements.txt`. Phoebus screen: `devices/logic/gui/archive.bob`.
- **Status IOC** (`devices.logic.status_ioc`): a state machine for target states (Empty,
  Filling, Full, …). It reads `states.yaml` from the deployment folder, which sets alarm
  limits and values for PVs in each state, and keeps the last state in `last.yaml`.

## Tools

- **`tools/ioc_cli.py`**: the Commander, described above. Run it with `commander.sh`.
- **`tools/archive_viewer/`**: Streamlit web viewer for the archiver's CSV files.
- **`tools/latency_test.py`**: writes random values to a PV and measures the round trip
  to the monitor callback. Set `TARGET_PV` and `ITERATIONS` at the top of the file.
- **`tools/stress_test.py`**: sends a burst of back-to-back writes to a PV and reports the
  latency distribution, to find where an IOC's update loop falls behind.
- **`tools/vaunix_shim/`**: serves a USB Vaunix Lab Brick over TCP for the `vaunix_lms`
  driver. See its README.

## Developing the toolkit

Test changes against the deployment template without making a deployment repository, by
running the toolkit scripts from `template/`:

```bash
cd template
python ../master_ioc.py -i ioc_load
bash ../commander.sh
```

Run the driver tests from the toolkit folder (they need `softioc`, `PyYAML` and `pytest`):

```bash
pytest devices/tests
```

The tests check that every driver has an example settings entry that builds its PVs, and
that every Phoebus file parses and links to files that exist.

The interactive introduction, `docs/index.html`, is one self-contained page that you can
open straight from disk. It doesn't import the toolkit: its simulated deployment and its
settings-to-PV playground copy how a few drivers name their PVs (`tpg_26x`, `ls336`,
`ls218`, `lm500`, `dat8018`, `si9700`, `ioc_load`), along with the IOC manager's PVs and the
Phoebus templates' macros. Update it when you change any of those.

## Author

Written in 2023-2026 by J. Maxwell (https://orcid.org/0000-0003-2710-4646).

## Citation

Further details are available in our paper:

J. Maxwell, "EPICS for small-scale laboratories with Python soft IOCs," *J. Instrum.* **21** P03030 (2026). [https://doi.org/10.1088/1748-0221/21/03/P03030](https://doi.org/10.1088/1748-0221/21/03/P03030)

## License

MIT License - see [LICENSE](LICENSE) file for details.
