import glob, os

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CAPS = sorted(glob.glob(os.path.join(BASE_DIR, 'captures', 'cap*.bin')))
BASE_FRAME = bytes.fromhex('52aec31ae5f609f807ff004db25aa5ff007f80')

def lsb_bits(b):
    return [(b >> i) & 1 for i in range(8)]

def frame_bits(fr):
    return [bit for b in fr for bit in lsb_bits(b)]

FB = frame_bits(BASE_FRAME)

def runs_of(d):
    runs = []; cur = None; t = 0
    for b in d:
        pol = 1 if (b & 0x80) else 0
        mag = b & 0x7f
        if pol == cur: t += mag
        else:
            if cur is not None: runs.append((cur, t))
            cur, t = pol, mag
    if cur is not None: runs.append((cur, t))
    return runs

def pattern_of(runs):
    # data bit spaces only: skip tiny(<18) noise and long(>95) header/gap spaces
    vals = [(t) for pol, t in runs if pol == 0 and 18 <= t <= 95]
    # classify: 0 = short (~400us=25t), 1 = long (~1200us=75t)
    P = []
    for t in vals:
        if 20 <= t <= 42: P.append('0')
        elif 62 <= t <= 90: P.append('1')
        else: P.append('?')
    return P, vals

def describe(raw):
    b = bytes(raw)
    modes = {0xF6:'cool',0xF3:'heat',0xF5:'dry',0xF4:'fan_only',0xF7:'heat_cool'}
    fans = {0xFF:'auto',0xFE:'very_low',0xFD:'low',0xFC:'medium',0xFB:'high'}
    mode_code = b[5] & ~0x08
    power = not bool((b[5] >> 3) & 1)
    temp = (b[8] & 0xF) + 17
    pairs = [f"{b[i]^b[i+1]==0xFF}" for i in range(5, 18, 2)]
    return (f"frame={b.hex()} mode={modes.get(mode_code,hex(mode_code))} power={'ON' if power else 'OFF'} "
            f"temp={temp}C fan={fans.get(b[9],hex(b[9]))} ud=0x{b[11]:02X} lr=0x{b[13]:02X} "
            f"preset=0x{b[15]:02X} unit=0x{b[17]:02X} invPairs={pairs}")

for fn in CAPS:
    data = open(fn, 'rb').read()
    runs = runs_of(data)
    P, vals = pattern_of(runs)
    print(f"\n=== {os.path.basename(fn)}: {len(data)}B, {len(runs)} runs, {len(P)} bit-spaces ===")
    print("ticks:", vals)
    print("P    :", ''.join(P))
    # drop last space (post-trailer gap, tick~19-21)
    P = P[:-1]; vals = vals[:-1]
    n = len(P)
    off = len(FB) - n
    if off < 0:
        print("  too many bits", n); continue
    seg = FB[off:]
    known = [(i, P[i], seg[i]) for i in range(n) if P[i] != '?']
    mism = [(i, P[i], seg[i]) for i, a, b in known if a != str(b)]
    print(f"  suffix align base[{off}:152], known={len(known)}, mismatches={len(mism)}")
    print("  P (no gap):", ''.join(P))
    print("  base     :", ''.join(str(x) for x in seg))
    print("  diff     :", ''.join('^' if P[i] != '?' and P[i] != str(seg[i]) else ' ' for i in range(n)))
    # reconstruct: known observed bits override base
    full = list(FB)
    for i in range(n):
        if P[i] != '?':
            full[off+i] = int(P[i])
    raw = [sum(full[b*8+k] << k for k in range(8)) for b in range(19)]
    print(" ", describe(raw))
