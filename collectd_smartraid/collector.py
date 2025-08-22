import subprocess
import re
from dataclasses import dataclass, field

@dataclass
class PhysicalDrive:
    ref: str
    size: str
    state: str
    type: str

    def is_ok(self):
        return self.state == 'ok'
    
@dataclass
class LogicalDrive:
    drive: int
    size: str
    mode: str
    state: str
    physicaldrives: list[PhysicalDrive] = field(default_factory=list)

    def add_physical_drive(self, drive: PhysicalDrive):
        self.physicaldrives.append(drive)

    def is_ok(self): 
        return self.state == 'ok'

    def show(self):
        print(" Logical Drive {} Size:{} Mode: {} State: {}".format(self.drive, self.size, self.mode, self.state))
        for drive in self.physicaldrives:
            print("   - Drive {}, {}, {} State: {}".format(drive.ref, drive.size, drive.type, drive.state))

@dataclass
class Slot:
    slot: int
    model: str
    drives: list[LogicalDrive] = field(default_factory=list)

    def add_drive(self, drive: LogicalDrive):
        self.drives.append(drive)
    
    def show(self):
        print("Slot {} Model {}".format(self.slot, self.model))
        for drive in self.drives:
            drive.show()


def build_collectd_metrics(slots: list[Slot], store):
    """
        Build collectd metrics from collected info 
        store: func(key, value, plugin_instance)
    """
    for slot in slots:
        for logical_drive in slot.drives:
            key = 'logical_drive_state'
            instance = 'c{}_d{}'.format(slot.slot, logical_drive.drive)
            store(key, int(logical_drive.is_ok()), instance)
            for physical in logical_drive.physicaldrives:
                key = 'physical_drive_state'
                ref = physical.ref.replace(':','_')
                instance = 'c{}_d{}_{}'.format(slot.slot, logical_drive.drive, ref)
                store(key, int(physical.is_ok()), instance)

def clean_lower(s:str):
    return s.strip().lower()

def clean(s: str):
    return s.strip()

class Fetcher:

    def __init__(self, storcli_bin=None):
        if storcli_bin is None:
            self.storcli_bin = "/usr/sbin/ssacli"
        else:
            self.storcli_bin = storcli_bin

    def fetch(self, args):
        p = subprocess.run(args, capture_output=True, text=True)
        return p.stdout

    def read_show_config(self, controller='all'):
        opts = 'ctrl {}'.format(controller)
        cmd = [self.storcli_bin, opts, 'show', 'config']
        data = self.fetch(cmd)
        lines = data.split("\n")
        logical_drive = None
        slot = None

        slots = []

        for index, line in enumerate(lines):
            if line == "":
                continue
            r = re.search(r'(?P<model>.*) in Slot (?P<slot>\d)', line)
            if r:
                slot = Slot(slot=r['slot'], model=r['model'])
                slots.append(slot)
                continue
            r = re.search(r'logicaldrive\s+(?P<drive>\d+)\s+\((?P<size>.+),\s*(?P<mode>.+),\s*(?P<state>.+)\)', line)
            if r:
                if slot is None:
                    raise Error("Slot line not found before logical drive")
                logical_drive = LogicalDrive(drive=r['drive'],  size=clean(r['size']), mode=clean(r['mode']), state=clean_lower(r['state']))
                slot.add_drive(logical_drive)
                continue
            r = re.search(r'physicaldrive\s+(?P<ref>.+)\s+\(([^,]+),\s*(?P<type>.+)\s*,\s*(?P<size>.+)\s*,\s*(?P<state>.*)\)', line)
            if r:
                if logical_drive is None:
                    raise Error("Logical drive not found before physical drive")
                drive = PhysicalDrive(ref=clean(r['ref']), type=clean(r['type']), size=clean(r['size']), state=clean_lower(r['state']))
                logical_drive.add_physical_drive(drive)

        return slots

def print_store(key, value, instance):
    print("{} : {}={}".format(instance, key, value))

if __name__ == "__main__":
    fetcher = Fetcher()
    slots = fetcher.read_show_config()
    for slot in slots:
        slot.show()
    build_collectd_metrics(slots, print_store)