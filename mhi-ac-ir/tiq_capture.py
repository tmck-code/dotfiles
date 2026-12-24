import sys, os, time
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import tiq

DURATION = float(sys.argv[1]) if len(sys.argv) > 1 else 180.0
LOGFILE = sys.argv[2] if len(sys.argv) > 2 else os.path.join(HERE, 'ir_capture.log')
OUTDIR = os.path.join(HERE, 'captures')
os.makedirs(OUTDIR, exist_ok=True)

def log(msg):
    line = f"{time.strftime('%H:%M:%S')} {msg}"
    print(line, flush=True)
    with open(LOGFILE, 'a') as f:
        f.write(line + '\n')

def decode(payload):
    # payload: ST cmdId 'D' <rle bytes> EN
    data = payload[4:-2]
    pulses = []
    cur_mark = None
    cur_ticks = 0
    for b in data:
        is_mark = (b & 0x80) != 0
        ticks = b & 0x7F
        if cur_mark is None:
            cur_mark, cur_ticks = is_mark, ticks
        elif is_mark == cur_mark:
            cur_ticks += ticks
        else:
            pulses.append(cur_ticks * 16 if cur_mark else -(cur_ticks * 16))
            cur_mark, cur_ticks = is_mark, ticks
    if cur_mark is not None:
        pulses.append(cur_ticks * 16 if cur_mark else -(cur_ticks * 16))
    return pulses

def wait_cmd(cmd, timeout=800):
    p, st = tiq.cmd_wait(cmd, timeout)
    log(f"{cmd}: reply={p.hex() if p else None} state={st}")
    return st

def arm():
    cid = tiq.send_cmd('O')
    log(f"O armed raw (cmdId={cid}), waiting for capture...")

log("=== capture session start ===")
try:
    wait_cmd('L')
    wait_cmd('S')
    st = wait_cmd('R')
    if st != 19:
        log(f"ERROR: R did not enter recv mode (state={st})")
        raise SystemExit(1)
    wait_cmd('C')
    arm()
    end = time.time() + DURATION
    ncap = 0
    while time.time() < end:
        remaining = max(1, int((end - time.time()) * 1000))
        p = tiq.read_packet(min(remaining, 1000))
        if p is None:
            continue
        if isinstance(p, tuple):
            log(f"nonstandard packet: {p[0]} {p[1].hex()}")
            continue
        ts = time.strftime('%H:%M:%S')
        if len(p) >= 5 and p[:2] == b'ST' and p[-2:] == b'EN':
            cmd_type = chr(p[3])
            log(f"<- packet cmdId={p[2]} type={cmd_type!r} len={len(p)}: {p.hex()}")
            if cmd_type == 'D':
                data = p[4:-2]
                pulses = decode(p)
                ncap += 1
                fn = os.path.join(OUTDIR, f"cap{ncap}_{time.strftime('%H%M%S')}.bin")
                open(fn, 'wb').write(data)
                log(f"CAPTURE #{ncap}: {len(data)} rle bytes, {len(pulses)} pulses, total={sum(abs(x) for x in pulses)}us -> {fn}")
                log(f"  first20 pulses(us): {pulses[:20]}")
                # re-arm for the next signal
                arm()
            elif cmd_type == 'O':
                log("  (O state reply)")
        else:
            log(f"<- odd payload: {p.hex()}")
finally:
    try:
        wait_cmd('C', 500)
        wait_cmd('L', 500)
    except Exception as e:
        log(f"cleanup error: {e!r}")
    log(f"=== capture session end, {ncap} capture(s) ===")
