#!/usr/bin/python3.14
"""Translate Samsung Smart Control REL_MISC buttons to actions.

Netflix (243)       -> open YouTube in Chrome
Samsung TV+ (180)   -> toggle light/dark mode
Disney+ (223)       -> toggle redshift (3200K)
Mic (160)           -> lock screen
Prime Video (244)   -> disabled
Vol+ / Vol- (7/11)  -> monitor brightness up / down
Ch+ / Ch- (18/16)   -> monitor contrast up / down

CLI:
    samsung-remote-remap.py pair <monitor-ip> [port]
    samsung-remote-remap.py get
    samsung-remote-remap.py set <brightness|contrast> <value>
    samsung-remote-remap.py adjust <brightness|contrast> <delta>
"""
import hashlib
import http.client
import json
import os
import select
import ssl
import subprocess
import sys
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

VOL_UP = 7
VOL_DOWN = 11
CH_UP = 18
CH_DOWN = 16

VALUE_MIN = 0
VALUE_MAX = 50
BRIGHTNESS_STEP = 1
CONTRAST_STEP = 1
CACHE_TTL = 5.0

REDSHIFT_STATE = os.path.join(
    os.environ.get("XDG_RUNTIME_DIR", "/tmp"),
    "samsung-remote-redshift.on",
)
IPCONTROL_CONFIG = os.path.join(
    os.environ.get("XDG_CONFIG_HOME", os.path.expanduser("~/.config")),
    "samsung-remote",
    "ipcontrol.json",
)
PICTURE_STATE = os.path.join(
    os.path.expanduser("~"),
    ".cache",
    "samsung-remote",
    "picture.json",
)


class PinnedHTTPSConnection(http.client.HTTPSConnection):
    def __init__(self, host, port, context, expected_fingerprint, timeout=5):
        super().__init__(host, port, context=context, timeout=timeout)
        self.expected_fingerprint = expected_fingerprint
        self.fingerprint = None

    def connect(self):
        super().connect()
        cert = self.sock.getpeercert(binary_form=True)
        if not cert:
            raise RuntimeError("monitor did not present a TLS certificate")
        self.fingerprint = hashlib.sha256(cert).hexdigest()
        if (
            self.expected_fingerprint
            and self.fingerprint != self.expected_fingerprint
        ):
            self.close()
            raise RuntimeError("monitor TLS certificate fingerprint changed")


class MonitorControl:
    def __init__(self, config_path=IPCONTROL_CONFIG):
        self.config_path = config_path
        self.cache = {}
        self.cache_time = {}

    def load_config(self):
        with open(self.config_path, encoding="utf-8") as handle:
            return json.load(handle)

    def save_config(self, config):
        directory = os.path.dirname(self.config_path)
        os.makedirs(directory, mode=0o700, exist_ok=True)
        temp_path = self.config_path + ".tmp"
        fd = os.open(
            temp_path,
            os.O_WRONLY | os.O_CREAT | os.O_TRUNC,
            0o600,
        )
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(config, handle)
        os.chmod(temp_path, 0o600)
        os.replace(temp_path, self.config_path)

    def _request(self, host, port, method, params, expected_fingerprint, timeout=5):
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        context.check_hostname = False
        context.verify_mode = ssl.CERT_NONE
        connection = PinnedHTTPSConnection(
            host,
            int(port),
            context,
            expected_fingerprint,
            timeout,
        )
        payload = {"jsonrpc": "2.0", "id": "1", "method": method}
        if params is not None:
            payload["params"] = params
        body = json.dumps(payload)
        try:
            connection.request(
                "POST",
                "/",
                body,
                {
                    "Content-Type": "application/json",
                    "Accept": "application/json",
                },
            )
            response = connection.getresponse()
            status = response.status
            data = response.read().decode("utf-8", "replace")
            fingerprint = connection.fingerprint
        finally:
            connection.close()
        if status != 200:
            raise RuntimeError(f"HTTP {status}: {data[:200]}")
        try:
            message = json.loads(data)
        except ValueError as exc:
            raise RuntimeError(f"invalid JSON: {data[:200]}") from exc
        if isinstance(message, dict) and isinstance(message.get("error"), dict):
            error = message["error"]
            raise RuntimeError(f"{error.get('code')}: {error.get('message')}")
        if isinstance(message, dict) and "code" in message:
            raise RuntimeError(f"{message.get('code')}: {message.get('message')}")
        if not isinstance(message, dict) or "result" not in message:
            raise RuntimeError(f"unexpected response: {data[:200]}")
        return message["result"], fingerprint

    def _call(self, config, method, params):
        return self._request(
            config["host"],
            config.get("port", 1516),
            method,
            params,
            config.get("fingerprint"),
        )

    def pair(self, host, port=1516):
        result, fingerprint = self._request(
            host,
            int(port),
            "createAccessToken",
            None,
            None,
            timeout=70,
        )
        token = result.get("AccessToken")
        if not token:
            raise RuntimeError(f"no AccessToken in response: {result}")
        config = {
            "host": host,
            "port": int(port),
            "token": token,
            "fingerprint": fingerprint,
        }
        self.save_config(config)
        print(f"paired with {host}:{port}", flush=True)
        return config

    @staticmethod
    def _field(field):
        if field == "brightness":
            return "backlightControl", "backlight"
        if field == "contrast":
            return "contrastControl", "contrast"
        raise ValueError(f"unknown field: {field}")

    def _write_state(self):
        directory = os.path.dirname(PICTURE_STATE)
        os.makedirs(directory, mode=0o700, exist_ok=True)
        state = {}
        try:
            with open(PICTURE_STATE, encoding="utf-8") as handle:
                existing = json.load(handle)
            if isinstance(existing, dict):
                state.update(existing)
        except (OSError, ValueError):
            pass
        for field in ("brightness", "contrast"):
            if field in self.cache:
                state[field] = self.cache[field]
        if "brightness" not in state or "contrast" not in state:
            return
        temp_path = f"{PICTURE_STATE}.{os.getpid()}.tmp"
        fd = os.open(
            temp_path,
            os.O_WRONLY | os.O_CREAT | os.O_TRUNC,
            0o600,
        )
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(state, handle)
        os.replace(temp_path, PICTURE_STATE)

    def get_value(self, field):
        config = self.load_config()
        method, param = self._field(field)
        result, _ = self._call(
            config,
            method,
            {"AccessToken": config["token"]},
        )
        return int(result[param])

    def set_value(self, field, value):
        config = self.load_config()
        method, param = self._field(field)
        target = max(VALUE_MIN, min(VALUE_MAX, int(value)))
        result, _ = self._call(
            config,
            method,
            {"AccessToken": config["token"], param: target},
        )
        new_value = int(result.get(param, target))
        self.cache[field] = new_value
        self.cache_time[field] = time.monotonic()
        self._write_state()
        return new_value

    def adjust(self, field, delta):
        config = self.load_config()
        method, param = self._field(field)
        now = time.monotonic()
        stale = (
            field not in self.cache
            or now - self.cache_time.get(field, 0.0) > CACHE_TTL
        )
        if stale:
            current_result, _ = self._call(
                config,
                method,
                {"AccessToken": config["token"]},
            )
            current = int(current_result[param])
            self.cache[field] = current
            self.cache_time[field] = now
        else:
            current = self.cache[field]
        target = max(VALUE_MIN, min(VALUE_MAX, current + delta))
        if target == current:
            self._write_state()
            return current
        result, _ = self._call(
            config,
            method,
            {"AccessToken": config["token"], param: target},
        )
        new_value = int(result.get(param, target))
        self.cache[field] = new_value
        self.cache_time[field] = time.monotonic()
        self._write_state()
        print(f"monitor: {field} {current} -> {new_value}", flush=True)
        return new_value

    def get_states(self):
        config = self.load_config()
        token = config["token"]
        states = {}
        for method in (
            "getVideoStates",
            "backlightControl",
            "contrastControl",
        ):
            result, _ = self._call(config, method, {"AccessToken": token})
            states[method] = result
        return states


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


def cli(argv):
    monitor = MonitorControl()
    if argv[0] == "pair":
        if len(argv) < 2:
            raise SystemExit("usage: pair <monitor-ip> [port]")
        port = int(argv[2]) if len(argv) > 2 else 1516
        monitor.pair(argv[1], port)
        return 0
    if argv[0] == "get":
        print(json.dumps(monitor.get_states(), indent=2))
        return 0
    if argv[0] == "set":
        if len(argv) != 3:
            raise SystemExit("usage: set <brightness|contrast> <value>")
        value = monitor.set_value(argv[1], argv[2])
        print(f"monitor: {argv[1]} -> {value}")
        return 0
    if argv[0] == "adjust":
        if len(argv) != 3:
            raise SystemExit("usage: adjust <brightness|contrast> <delta>")
        monitor.adjust(argv[1], int(argv[2]))
        return 0
    raise SystemExit(f"unknown command: {argv[0]}")


def main():
    if len(sys.argv) > 1:
        raise SystemExit(cli(sys.argv[1:]))

    last_seen = {}
    handled = (
        NETFLIX,
        TV_PLUS,
        DISNEY,
        MIC,
        VOL_UP,
        VOL_DOWN,
        CH_UP,
        CH_DOWN,
    )
    display_actions = {
        VOL_UP: ("brightness", BRIGHTNESS_STEP),
        VOL_DOWN: ("brightness", -BRIGHTNESS_STEP),
        CH_UP: ("contrast", CONTRAST_STEP),
        CH_DOWN: ("contrast", -CONTRAST_STEP),
    }
    monitor = MonitorControl()

    while True:
        dev = find_remote()
        if dev is None:
            time.sleep(2)
            continue

        print(f"listening on {dev.path}", flush=True)
        try:
            while True:
                readable, _, _ = select.select([dev], [], [], 0.5)
                if not readable:
                    continue
                try:
                    events = list(dev.read())
                except BlockingIOError:
                    continue

                brightness_delta = 0
                contrast_delta = 0
                now = time.monotonic()
                for ev in events:
                    if ev.type != e.EV_REL or ev.code != e.REL_MISC:
                        continue
                    if ev.value not in handled:
                        continue
                    if ev.value in display_actions:
                        field, delta = display_actions[ev.value]
                        if field == "brightness":
                            brightness_delta += delta
                        else:
                            contrast_delta += delta
                        continue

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

                for field, delta in (
                    ("brightness", brightness_delta),
                    ("contrast", contrast_delta),
                ):
                    if delta == 0:
                        continue
                    try:
                        monitor.adjust(field, delta)
                    except Exception as exc:
                        print(f"monitor adjust failed: {exc}", flush=True)
        except OSError as exc:
            print(f"remote disconnected: {exc}", flush=True)
            dev.close()
            time.sleep(1)


if __name__ == "__main__":
    main()
