import os, sys, time, fcntl, ctypes, signal, errno

fd = int(os.environ['TERMUX_USB_FD'])
DURATION = float(sys.argv[1]) if len(sys.argv) > 1 else 15.0
LOGFILE = sys.argv[2] if len(sys.argv) > 2 else None

# ioctl numbers (from linux/usbdevice_fs.h, 64-bit)
CLAIMINTERFACE      = 0x8004550f
RELEASEINTERFACE    = 0x80045510
SUBMITURB           = 0x8038550a
DISCARDURB          = 0x0000550b
REAPURBNDELAY       = 0x4008550d
URB_TYPE_BULK       = 3

class Urb(ctypes.Structure):
    _fields_ = [
        ('type', ctypes.c_ubyte),
        ('endpoint', ctypes.c_ubyte),
        ('status', ctypes.c_int),
        ('flags', ctypes.c_uint),
        ('buffer', ctypes.c_void_p),
        ('buffer_length', ctypes.c_int),
        ('actual_length', ctypes.c_int),
        ('start_frame', ctypes.c_int),
        ('number_of_packets', ctypes.c_int),
        ('error_count', ctypes.c_int),
        ('signr', ctypes.c_uint),
        ('usercontext', ctypes.c_void_p),
    ]

assert ctypes.sizeof(Urb) == 56, ctypes.sizeof(Urb)

def log(msg):
    line = f"{time.strftime('%H:%M:%S')} {msg}"
    print(line, flush=True)
    if LOGFILE:
        with open(LOGFILE, 'a') as f:
            f.write(line + "\n")

ifno = ctypes.c_uint(0)
fcntl.ioctl(fd, CLAIMINTERFACE, ifno)
log("claimed interface 0")

buf = ctypes.create_string_buffer(64)
urb = Urb()
urb.type = URB_TYPE_BULK
urb.endpoint = 0x81
urb.buffer = ctypes.addressof(buf)
urb.buffer_length = 64

def submit():
    urb.status = 0
    urb.actual_length = 0
    fcntl.ioctl(fd, SUBMITURB, urb)

def discard():
    try:
        fcntl.ioctl(fd, DISCARDURB, urb)
    except OSError:
        pass

submit()
log(f"listening on ep 0x81 for {DURATION:.0f}s (report lengths: id 0x01->60B, 0xfe->8B) ...")

end = time.time() + DURATION
count = 0
p = ctypes.c_void_p()
try:
    while time.time() < end:
        try:
            fcntl.ioctl(fd, REAPURBNDELAY, p)
        except OSError as e:
            if e.errno in (errno.EAGAIN, errno.EWOULDBLOCK):
                time.sleep(0.005)
                continue
            raise
        if p.value == ctypes.addressof(urb):
            n = urb.actual_length
            data = buf.raw[:n]
            count += 1
            log(f"REPORT #{count} status={urb.status} len={n}: {data.hex()}")
            submit()
        else:
            log(f"reaped unexpected urb {p.value:#x}")
            submit()
finally:
    discard()
    fcntl.ioctl(fd, RELEASEINTERFACE, ifno)
    log(f"done, {count} report(s) received")
