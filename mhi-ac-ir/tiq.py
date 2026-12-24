import os, sys, time, fcntl, ctypes, struct, errno, json

fd = int(os.environ['TERMUX_USB_FD'])
CLAIMINTERFACE   = 0x8004550f
RELEASEINTERFACE = 0x80045510
USBDEVFS_BULK    = 0xc0185502
EP_OUT, EP_IN = 0x01, 0x81
STATE_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'tiq_state.json')

class Bulk(ctypes.Structure):
    _fields_ = [('ep', ctypes.c_uint), ('len', ctypes.c_uint),
                ('timeout', ctypes.c_uint), ('data', ctypes.c_void_p)]
assert ctypes.sizeof(Bulk) == 24

ifno = ctypes.c_uint(0)
fcntl.ioctl(fd, CLAIMINTERFACE, ifno)

def release():
    try:
        fcntl.ioctl(fd, RELEASEINTERFACE, ifno)
    except OSError:
        pass

def bulk_write(data, timeout=1000):
    buf = ctypes.create_string_buffer(bytes(data), len(data))
    b = Bulk(EP_OUT, len(data), timeout, ctypes.addressof(buf))
    return fcntl.ioctl(fd, USBDEVFS_BULK, b)

def bulk_read(maxlen=64, timeout=500):
    buf = ctypes.create_string_buffer(maxlen)
    b = Bulk(EP_IN, maxlen, timeout, ctypes.addressof(buf))
    try:
        n = fcntl.ioctl(fd, USBDEVFS_BULK, b)
        return buf.raw[:n]
    except OSError as e:
        if e.errno in (errno.ETIMEDOUT, errno.EAGAIN):
            return None
        raise

# Counters persist across script runs. Start at a fresh-ish cmdId so we don't
# replay ids the dongle has already retired.
try:
    with open(STATE_FILE) as f:
        state = json.load(f)
except Exception:
    state = {'pkt': 0, 'cmdid': 20}

def _save():
    try:
        tmp = STATE_FILE + '.tmp'
        with open(tmp, 'w') as f:
            json.dump(state, f)
        os.replace(tmp, STATE_FILE)
    except OSError:
        pass

def next_pktidx():
    state['pkt'] = (state['pkt'] % 15) + 1
    _save()
    return state['pkt']

def next_cmdid():
    state['cmdid'] = (state['cmdid'] % 127) + 1
    _save()
    return state['cmdid']

def send_report2(payload):
    chunks = [payload[i:i+56] for i in range(0, len(payload), 56)] or [b'']
    pkt = next_pktidx()
    total = len(chunks)
    for i, ch in enumerate(chunks, 1):
        frag = bytes([0x02, len(ch) + 3, pkt, total, i]) + ch
        bulk_write(frag)

def send_cmd(cmd, cmd_id=None, payload=b''):
    if cmd_id is None:
        cmd_id = next_cmdid()
    pkt = b'ST' + bytes([cmd_id, ord(cmd)]) + payload + b'EN'
    send_report2(pkt)
    return cmd_id

def read_packet(timeout=500):
    """Read one complete report2 packet from IN; return payload (ST..EN) or None on timeout."""
    frag = bulk_read(64, timeout)
    if frag is None:
        return None
    if len(frag) < 5:
        return ('SHORT', frag)
    rid, flen, pkt, total, idx = frag[0], frag[1], frag[2], frag[3], frag[4]
    if rid != 0x01 or idx != 1:
        return ('RAW', frag)
    dsize = max(0, flen - 3)
    data = bytearray(frag[5:5+dsize])
    cur = idx
    while cur < total:
        f = bulk_read(64, timeout)
        if f is None:
            return ('PARTIAL', bytes(data))
        cur = f[4]
        dsize = max(0, f[1] - 3)
        data.extend(f[5:5+dsize])
    return bytes(data)

def recv_reply(cmd, cmd_id, timeout=500, verbose=True):
    end = time.time() + timeout / 1000.0
    while time.time() < end:
        p = read_packet(max(1, int((end - time.time()) * 1000)))
        if p is None:
            break
        if isinstance(p, tuple):
            if verbose: print('  [nonstandard]', p, flush=True)
            continue
        if verbose: print('  <-', p.hex(), p, flush=True)
        if len(p) >= 5 and p[:2] == b'ST' and p[-2:] == b'EN' and p[2] == cmd_id and p[3] == ord(cmd):
            st = p[-3] if cmd == 'V' else p[4]
            return p, st
        if verbose: print('  (ignored, waiting for', cmd, cmd_id, ')', flush=True)
    return None, None

def cmd_wait(cmd, timeout=500, payload=b'', verbose=True):
    cid = send_cmd(cmd, payload=payload)
    p, st = recv_reply(cmd, cid, timeout, verbose=verbose)
    return p, st

if __name__ == "__main__":
    try:
        print('=== V (version) ===', flush=True)
        p, st = cmd_wait('V', 800)
        print('V reply:', p.hex() if p else None, 'state=', st, flush=True)
        print('=== L (idle) ===', flush=True)
        p, st = cmd_wait('L', 800)
        print('L reply:', p.hex() if p else None, 'state=', st, flush=True)
    finally:
        release()
