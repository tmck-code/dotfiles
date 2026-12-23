#!/usr/bin/python3.14
"""Translate Samsung Smart Control REL_MISC buttons to actions.

Netflix (243)      -> open YouTube in Chrome
Samsung TV+ (180)  -> toggle light/dark mode
Disney+ (223)      -> toggle redshift (3200K)
Mic (160)          -> lock screen
Prime Video (244)  -> disabled
"""
import os
import subprocess
import time

import evdev
from evdev import ecodes as e

REMOTE_NAME = "Smart Control 2016"
DEBOUNCE_SECONDS = 0.8

NETFLIX = 243
TV_PLUS = 180
DISNEY = 223
MIC = 160
PRIME = 244  # disabled for now

REDSHIFT_STATE = os.path.join(
    os.environ.get("XDG_RUNTIME_DIR", "/tmp"),
    "samsung-remote-redshift.on",
)


def run_detached(argv):
    print(f"run: {' '.join(argv)}", flush=True)
    subprocess.Popen(
        argv,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )


def toggle_redshift():
    if os.path.exists(REDSHIFT_STATE):
        print("redshift: off", flush=True)
        run_detached(["redshift", "-x"])
        try:
            os.unlink(REDSHIFT_STATE)
        except FileNotFoundError:
            pass
    else:
        print("redshift: on (3200K)", flush=True)
        run_detached(["redshift", "-PO", "3200K"])
        try:
            with open(REDSHIFT_STATE, "w", encoding="utf-8") as handle:
                handle.write("on\n")
        except OSError:
            pass


def find_remote():
    for path in evdev.list_devices():
        try:
            dev = evdev.InputDevice(path)
        except OSError:
            continue
        caps = dev.capabilities()
        if (
            dev.name == REMOTE_NAME
            and e.EV_REL in caps
            and e.REL_MISC in caps[e.EV_REL]
        ):
            return dev
        dev.close()
    return None


def main():
    last_seen = {}
    handled = (NETFLIX, TV_PLUS, DISNEY, MIC)

    while True:
        dev = find_remote()
        if dev is None:
            time.sleep(2)
            continue

        print(f"listening on {dev.path}", flush=True)
        try:
            for ev in dev.read_loop():
                if ev.type != e.EV_REL or ev.code != e.REL_MISC:
                    continue
                if ev.value not in handled:
                    continue

                now = time.monotonic()
                previous = last_seen.get(ev.value)
                last_seen[ev.value] = now
                if previous is not None and now - previous < DEBOUNCE_SECONDS:
                    continue

                if ev.value == NETFLIX:
                    run_detached(
                        [
                            "google-chrome-stable",
                            "--new-tab",
                            "https://www.youtube.com/",
                        ]
                    )
                elif ev.value == TV_PLUS:
                    run_detached(["/home/freman/bin/ts-os", "switch"])
                elif ev.value == DISNEY:
                    toggle_redshift()
                elif ev.value == MIC:
                    run_detached(["i3lock", "-c", "000000"])
        except OSError as exc:
            print(f"remote disconnected: {exc}", flush=True)
            dev.close()
            time.sleep(1)


if __name__ == "__main__":
    main()
