# MYLAB EPICS IOCs

EPICS soft IOCs for MYLAB, run with
[softioc_toolkit](https://github.com/jdmax/softioc_toolkit), which is mounted
at `core/` as a git submodule. PV prefix: `MYLAB`.

## Setup

```bash
git clone --recurse-submodules <this repo's URL>
cd <this repo>
python -m venv venv
source venv/bin/activate
pip install -r core/requirements.txt
sudo apt install screen          # needed by the IOC manager and Commander
```

## Running

Run everything from this folder.

| Command | What it does |
|---|---|
| `python core/master_ioc.py -i <name>` | Run one IOC in the foreground |
| `./start_ioc_manager.sh` | Start the IOC manager in a screen session |
| `./commander.sh` | Terminal UI to start, stop and watch the IOCs |

IOCs are defined in `settings.yaml`, one top-level key each. Example entries
for every driver are in `core/devices/instruments/examples/`.

## Updating the toolkit

```bash
git submodule update --remote core
git add core
git commit -m "Update softioc_toolkit"
```

On another machine, pull with `git pull --recurse-submodules`.
