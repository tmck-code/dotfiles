import os, fcntl, ctypes, struct, errno
fd = int(os.environ['TERMUX_USB_FD'])
SUBMITURB = 0x8038550a
CLAIM = 0x8004550f
class Urb(ctypes.Structure):
    _fields_ = [('type', ctypes.c_ubyte), ('endpoint', ctypes.c_ubyte), ('status', ctypes.c_int),
        ('flags', ctypes.c_uint), ('buffer', ctypes.c_void_p), ('buffer_length', ctypes.c_int),
        ('actual_length', ctypes.c_int), ('start_frame', ctypes.c_int), ('number_of_packets', ctypes.c_int),
        ('error_count', ctypes.c_int), ('signr', ctypes.c_uint), ('usercontext', ctypes.c_void_p)]
print("sizeof Urb", ctypes.sizeof(Urb))
ifno = ctypes.c_uint(0)
try:
    fcntl.ioctl(fd, CLAIM, ifno)
    print("claim ok")
except OSError as e:
    print("claim err", e)
buf = ctypes.create_string_buffer(64)
for tp in (1,3):
    for ep in (0x81, 0x01):
        u = Urb()
        u.type=tp; u.endpoint=ep; u.buffer=ctypes.addressof(buf); u.buffer_length=64
        try:
            fcntl.ioctl(fd, SUBMITURB, u)
            print(f"submit type={tp} ep={ep:#x} OK")
        except OSError as e:
            print(f"submit type={tp} ep={ep:#x} err {e.errno} {e.strerror}")
