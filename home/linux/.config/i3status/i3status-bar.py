#!/usr/bin/python3
"""Supervise i3status-gpu.sh and emit fresh frames when monitor values change."""
import ctypes
import json
import os
import select
import signal
import subprocess
import sys

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
RENDERER = os.path.join(SCRIPT_DIR, "i3status-gpu.sh")
PICTURE_STATE = os.path.join(
    os.path.expanduser("~"),
    ".cache",
    "samsung-remote",
    "picture.json",
)
IN_MOVED_TO = 0x80
IN_CLOSE_WRITE = 0x8
IN_CREATE = 0x100
IN_NONBLOCK = 0x800
IN_CLOEXEC = 0x80000


def setup_inotify():
    directory = os.path.dirname(PICTURE_STATE)
    os.makedirs(directory, mode=0o700, exist_ok=True)
    libc = ctypes.CDLL("libc.so.6", use_errno=True)
    libc.inotify_init1.argtypes = [ctypes.c_int]
    libc.inotify_init1.restype = ctypes.c_int
    libc.inotify_add_watch.argtypes = [
        ctypes.c_int,
        ctypes.c_char_p,
        ctypes.c_uint32,
    ]
    libc.inotify_add_watch.restype = ctypes.c_int
    fd = libc.inotify_init1(IN_NONBLOCK | IN_CLOEXEC)
    if fd < 0:
        raise OSError(ctypes.get_errno(), "inotify_init1 failed")
    watch = libc.inotify_add_watch(
        fd,
        directory.encode(),
        IN_MOVED_TO | IN_CLOSE_WRITE | IN_CREATE,
    )
    if watch < 0:
        os.close(fd)
        raise OSError(ctypes.get_errno(), "inotify_add_watch failed")
    return fd


def read_state():
    try:
        with open(PICTURE_STATE, encoding="utf-8") as handle:
            data = json.load(handle)
        brightness = data.get("brightness")
        contrast = data.get("contrast")
        return (
            None if brightness is None else int(brightness),
            None if contrast is None else int(contrast),
        )
    except (OSError, ValueError, TypeError, AttributeError):
        return None


def format_text(state):
    if state is None:
        return "󰃟 ?  󰆕 ?"
    brightness, contrast = state
    b = "?" if brightness is None else str(brightness)
    c = "?" if contrast is None else str(contrast)
    return f"󰃟 {b}  󰆕 {c}"


def apply_monitor(frame, text):
    for item in frame:
        if isinstance(item, dict) and item.get("name") == "monitor_picture":
            item["full_text"] = text
            return True
    return False


class Output:
    def __init__(self):
        self.first_frame = True

    def write(self, data):
        try:
            sys.stdout.buffer.write(data)
            sys.stdout.buffer.flush()
        except BrokenPipeError:
            raise SystemExit(0)

    def frame(self, frame):
        prefix = "" if self.first_frame else ","
        self.first_frame = False
        payload = (
            prefix
            + json.dumps(frame, ensure_ascii=False, separators=(",", ":"))
        )
        self.write(payload.encode("utf-8") + b"\n")


def main():
    def stop(signum, frame):
        raise SystemExit(0)

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)

    inotify_fd = None
    try:
        inotify_fd = setup_inotify()
    except OSError:
        pass

    renderer = subprocess.Popen(
        [RENDERER],
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        bufsize=0,
        start_new_session=True,
    )
    out = Output()
    last_frame = None
    last_monitor_text = None
    header_done = False
    buffer = b""
    watch = [renderer.stdout]
    if inotify_fd is not None:
        watch.append(inotify_fd)
    timeout = None if inotify_fd is not None else 0.1

    def emit_state_update():
        nonlocal last_monitor_text
        if last_frame is None:
            return
        monitor_text = format_text(read_state())
        if monitor_text == last_monitor_text:
            return
        apply_monitor(last_frame, monitor_text)
        last_monitor_text = monitor_text
        out.frame(last_frame)

    try:
        while True:
            ready, _, _ = select.select(watch, [], [], timeout)
            if renderer.stdout in ready:
                chunk = os.read(renderer.stdout.fileno(), 65536)
                if not chunk:
                    break
                buffer += chunk
                while b"\n" in buffer:
                    raw_line, buffer = buffer.split(b"\n", 1)
                    line = raw_line.decode("utf-8", "replace")
                    if not header_done:
                        out.write(raw_line + b"\n")
                        if line.strip() == "[":
                            header_done = True
                        continue
                    frame_text = line[1:] if line.startswith(",") else line
                    try:
                        frame = json.loads(frame_text)
                    except ValueError:
                        continue
                    monitor_text = format_text(read_state())
                    apply_monitor(frame, monitor_text)
                    last_frame = frame
                    last_monitor_text = monitor_text
                    out.frame(frame)
            if inotify_fd is not None and inotify_fd in ready:
                try:
                    while True:
                        os.read(inotify_fd, 4096)
                except BlockingIOError:
                    pass
                emit_state_update()
            if inotify_fd is None and renderer.stdout not in ready:
                emit_state_update()
    finally:
        try:
            os.killpg(renderer.pid, signal.SIGTERM)
        except OSError:
            pass
        if inotify_fd is not None:
            os.close(inotify_fd)


if __name__ == "__main__":
    main()
