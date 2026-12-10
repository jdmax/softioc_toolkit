# J. Maxwell 2023
from softioc import softioc, builder, asyncio_dispatcher
import asyncio
import yaml
import argparse
import importlib
import logging
import os
import sys
import datetime
from devices.base_device import add_limit_severities


async def main():
    """
    Run an IOC: load settings, create dispatcher, set name, do boilerplate,
    loop on device coroutine and start interactive interface
    Device to be set up comes from command line argument choosing option from settings file
    """
    logging.basicConfig(   # Set up logging
        stream=sys.stdout,
        level=logging.INFO,
        format='%(asctime)s %(levelname)s %(message)s',
        datefmt='%Y-%m-%d %H:%M:%S',
        force=True,
    )
    ioc, settings = load_settings()

    if 'None' not in settings['general']['epics_addr_list']:
        os.environ['EPICS_CA_ADDR_LIST'] = settings['general']['epics_addr_list']
        os.environ['EPICS_CA_AUTO_ADDR_LIST'] = 'NO'

    dispatcher = asyncio_dispatcher.AsyncioDispatcher()
    device_name = settings['general']['prefix']
    builder.SetDeviceName(device_name)

    d = DeviceIOC(device_name, ioc, settings)
    builder.LoadDatabase()
    softioc.iocInit(dispatcher)

    async def loop():
        while True:
            await d.loop()

    dispatcher(loop)  # put functions to loop in here
    softioc.interactive_ioc(globals())


class DeviceIOC():
    """Set up PVs for a given device IOC, run thread to interact with device
    """

    def __init__(self, device_name, ioc, settings):
        '''
        Arguments:
            device_name: name of device for PV prefix
            settings: dict of device settings
            records: dict of record settings
        '''
        # Import the device module
        self.module = importlib.import_module(settings[ioc]['module'])
        self.delay = settings[ioc]['delay']
        self.now = datetime.datetime.now()
        ioc_settings = settings[ioc]
        records = ioc_settings.get('records', {}) # sets records from settings file, if they exist

        # Create device instance
        self.device = self.module.Device(device_name, ioc_settings)
        self.device.connect()

        # Create timestamp PV
        self.pv_time = builder.aIn(f"MAN:{ioc}_time")
        self.pv_time.set(datetime.datetime.now().timestamp())

        # Apply record settings, if they exist for the PV. Alarm limits get their
        # default severity unless the settings give one; PVs without limits don't alarm.
        for name, entry in self.device.pvs.items():
            if name in records:
                for field, value in add_limit_severities(records[name]).items():
                    setattr(self.device.pvs[name], field, value)

    async def loop(self):
        """Read indicator PVS from controller channels.
        """
        await asyncio.sleep(self.delay)
        if await self.device.do_reads():   # get new readings from device and set into PVs
            self.pv_time.set(datetime.datetime.now().timestamp())   # set time of last successful update

def load_settings():
    """Load device settings from the deployment's settings.yaml.
    Run from the deployment folder, or give it with '-s'. '-i' tells which IOC to run."""

    parser = argparse.ArgumentParser()
    parser.add_argument("-s", help="Deployment folder holding settings.yaml, default is the current folder.")
    parser.add_argument("-i", help="Name of IOC to start")
    args = parser.parse_args()
    folder = args.s if args.s else '.'

    # The toolkit folder (holding devices/) is already on sys.path as the script's folder.
    # Add the deployment folder after it, so the deployment's own local_devices/ can be imported.
    sys.path.insert(1, os.path.abspath(folder))

    with open(f'{folder}/settings.yaml') as f:  # Load settings from YAML files
        settings = yaml.load(f, Loader=yaml.FullLoader)
    logging.info(f"Loaded device settings from {folder}/settings.yaml.")

    ioc_list = list(settings.keys())
    ioc_list.remove('general')

    if args.i:
        ioc = args.i
    else:
        logging.error("Select IOC to run from these entries in settings file using -i flag:\n" +
                      "\n".join(f"  {x}" for x in ioc_list))
        sys.exit(1)
    if ioc not in ioc_list:
        logging.error("Given IOC not in settings file. Select from these:\n" +
                      "\n".join(f"  {x}" for x in ioc_list))
        sys.exit(1)

    return ioc, settings

if __name__ == "__main__":
    asyncio.run(main())