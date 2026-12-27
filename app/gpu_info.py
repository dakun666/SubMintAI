"""Local hardware hints. Only the inference engine can confirm actual acceleration."""
import ctypes
import platform
from pathlib import Path
import re
import sys

VENDORS = {'10de': 'nvidia', '1002': 'amd'}


def _windows_ids():
    class DisplayDevice(ctypes.Structure):
        _fields_ = [('size', ctypes.c_uint32), ('name', ctypes.c_wchar * 32),
                    ('description', ctypes.c_wchar * 128), ('flags', ctypes.c_uint32),
                    ('device_id', ctypes.c_wchar * 128), ('key', ctypes.c_wchar * 128)]

    device = DisplayDevice()
    device.size = ctypes.sizeof(device)
    index = 0
    while ctypes.windll.user32.EnumDisplayDevicesW(None, index, ctypes.byref(device), 0):
        match = re.search(r'VEN_([0-9a-f]{4})', device.device_id, re.I)
        if match:
            yield match[1].lower()
        index += 1


def _linux_ids(root=Path('/sys/bus/pci/devices')):
    for device in root.glob('*'):
        try:
            if (device/'class').read_text().startswith('0x03'):
                yield (device/'vendor').read_text().strip().removeprefix('0x')
        except OSError:
            continue


def detect() -> list[str]:
    if sys.platform == 'darwin':
        return ['apple'] if platform.machine() == 'arm64' else []
    try:
        ids = set(_windows_ids() if sys.platform == 'win32' else _linux_ids())
    except OSError:
        return []
    return [name for vendor, name in VENDORS.items() if vendor in ids]
