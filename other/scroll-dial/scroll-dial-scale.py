#!/usr/bin/python3
"""Speed up the scroll dial's hi-res wheel without touching other mice.

Grabs the dial exclusively, multiplies its hi-res wheel values by FACTOR and
re-emits everything through a virtual uinput clone. Low-res wheel clicks are
regenerated from the scaled hi-res stream so legacy apps speed up too.

Exits 0 when the dial is absent or disconnects (Bluetooth sleep), so the
udev-triggered systemd service just starts again on the next connect.

Usage: sudo ./scroll-dial-scale.py [factor]
"""
import errno
import sys

import evdev
from evdev import ecodes as e

DEVICE_NAME = 'Full Scroll Dial Mouse'
FACTOR = float(sys.argv[1]) if len(sys.argv) > 1 else 3

HI_TO_LO = {e.REL_WHEEL_HI_RES: e.REL_WHEEL, e.REL_HWHEEL_HI_RES: e.REL_HWHEEL}


def find_device(name):
    for path in evdev.list_devices():
        dev = evdev.InputDevice(path)
        if dev.name == name and e.EV_REL in dev.capabilities():
            return dev
        dev.close()
    return None


def relay(dev, ui):
    acc = dict.fromkeys(HI_TO_LO, 0)
    for ev in dev.read_loop():
        if ev.type == e.EV_REL and ev.code in HI_TO_LO.values():
            continue  # regenerated from the scaled hi-res stream below
        if ev.type == e.EV_REL and ev.code in HI_TO_LO:
            value = round(ev.value * FACTOR)
            ui.write(e.EV_REL, ev.code, value)
            acc[ev.code] += value
            clicks = int(acc[ev.code] / 120)
            if clicks:
                ui.write(e.EV_REL, HI_TO_LO[ev.code], clicks)
                acc[ev.code] -= clicks * 120
            continue
        ui.write(ev.type, ev.code, ev.value)


def main():
    dev = find_device(DEVICE_NAME)
    if dev is None:
        print(f'no input device named {DEVICE_NAME!r} with relative axes found, nothing to do')
        return
    with evdev.UInput.from_device(dev, name=f'{DEVICE_NAME} (scaled)') as ui:
        print(f'scaling {dev.path} ({dev.name}) by {FACTOR}x -> {ui.device.path}', flush=True)
        try:
            with dev.grab_context():
                relay(dev, ui)
        except OSError as exc:
            if exc.errno != errno.ENODEV:
                raise
            print(f'{dev.path} disconnected, exiting')


if __name__ == '__main__':
    try:
        main()
    except KeyboardInterrupt:
        pass
