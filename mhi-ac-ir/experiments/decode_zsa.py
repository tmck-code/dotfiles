import glob, os, sys

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CAPS = sorted(glob.glob(os.path.join(BASE_DIR, 'captures', 'cap*.bin')))
BASE_FRAME = bytes.fromhex('52aec31ae5f609f807ff004db25aa5ff007f80')

def frame_bits(fr):
    return ''.join(str((b >> i) & 1) for b in fr for i in range(8))

FB = frame_bits(BASE_FRAME)

def runs_of(d):
    runs = []; cur = None; t = 0
    for b in d:
        pol = 1 if (b & 0x80) else 0
        mag = b & 0x7f
        if pol == cur:
            t += mag
        else:
            if cur is not None: runs.append((cur, t))
            cur, t = pol, mag
    if cur is not None: runs.append((cur, t))
    return runs

def pattern_of(runs):
    """Data bits from space runs. ZSA: short space(400us) = 0, long(1200us) = 1.
    Returns string over {0,1,?}; skips tiny noise spaces and header/long gaps."""
    out = []
    ticks = []
    for pol, t in runs:
        if pol != 0:
            continue
        if t < 18:
            continue          # tiny glitch gap, not a bit
        if t > 95:
            continue          # header space / long gap, not a data bit
        ticks.append(t)
        if 20 <= t <= 40:
            out.append('0')
        elif 65 <= t <= 88:
            out.append('1')
        else:
            out.append('?')
    return ''.join(out), ticks

def align(P, R, mismatch=1, gap=3):
    m, n = len(P), len(R)
    INF = 10**9
    dp = [[INF]*(n+1) for _ in range(m+1)]
    bt = [[None]*(n+1) for _ in range(m+1)]
    for j in range(n+1):
        dp[0][j] = 0
        bt[0][j] = ('free', j)
    for i in range(1, m+1):
        dp[i][0] = i*gap
        bt[i][0] = ('gapP', 0)
    for i in range(1, m+1):
        for j in range(1, n+1):
            c = 0 if (P[i-1] == '?' or P[i-1] == R[j-1]) else mismatch
            best = dp[i-1][j-1] + c
            b = ('diag', j-1)
            if dp[i-1][j] + gap < best:
                best = dp[i-1][j] + gap; b = ('gapP', j)
            if dp[i][j-1] + gap < best:
                best = dp[i][j-1] + gap; b = ('gapR', j-1)
            dp[i][j] = best; bt[i][j] = b
    # end anchored at R's end
    i, j = m, n
    ops = []
    while i > 0:
        op, pj = bt[i][j]
        if op == 'free':
            break
        if op == 'diag':
            ops.append(('M', i-1, j-1)); i -= 1; j -= 1
        elif op == 'gapP':   # ref bit not observed
            ops.append(('D', None, j-1)); i -= 1
        else:                # extra observed bit not in ref
            ops.append(('I', i-1, None)); j -= 1
    ops.reverse()
    return dp[m][n], ops

def reconstruct(P, ops):
    frame = list(FB)   # positions not covered by this capture fall back to base frame
    unknown = 0
    for op, pi, rj in ops:
        if op in ('M', 'D') and rj is not None:
            if op == 'M' and P[pi] != '?':
                frame[rj] = P[pi]
            else:
                unknown += 1
    return ''.join(frame), unknown

def bytes_from_bits(bits):
    out = []
    for i in range(0, len(bits), 8):
        chunk = bits[i:i+8]
        if '?' in chunk: out.append(None)
        else: out.append(int(chunk[::-1], 2))
    return out

MODES = {0xF6: 'cool', 0xF3: 'heat', 0xF5: 'dry', 0xF4: 'fan_only', 0xF7: 'heat_cool'}
FANS = {0xFF: 'auto', 0xFE: 'very_low', 0xFD: 'low', 0xFC: 'medium', 0xFB: 'high'}

def describe(raw):
    b = bytes(raw)
    sig = b[:5].hex()
    mode_b = b[5]; power = not bool((b[5] >> 3) & 1)
    mode = MODES.get(b[5] & ~0x08)
    temp = (b[8] & 0xF) + 17
    fan_b = b[9]; fan = FANS.get(fan_b)
    pairs_ok = all((b[i] ^ b[i+1]) == 0xFF for i in range(5, 18, 2))
    return (f"sig={sig} modeByte=0x{mode_b:02X} mode={mode} power={'ON' if power else 'OFF'} "
            f"temp={temp}C fanByte=0x{fan_b:02X} fan={fan} "
            f"ud=0x{b[11]:02X} lr=0x{b[13]:02X} preset=0x{b[15]:02X} unit=0x{b[17]:02X} "
            f"invPairs={pairs_ok}")

for fn in CAPS:
    data = open(fn, 'rb').read()
    runs = runs_of(data)
    P, ticks = pattern_of(runs)
    # drop the trailing post-trailer gap space (~19 ticks) if present
    if ticks and ticks[-1] < 23 and P.endswith('0'):
        P = P[:-1]; ticks = ticks[:-1]
        dropped_gap = True
    else:
        dropped_gap = False
    print(f"\n=== {os.path.basename(fn)}: {len(data)}B {len(runs)} runs, pattern len={len(P)} gap_dropped={dropped_gap} ticks[:12]={ticks[:12]}")
    print("pattern:", P)
    cost, ops = align(P, FB)
    bits, unknown = reconstruct(P, ops)
    raw = bytes_from_bits(bits)
    print(f"align cost={cost} ops={''.join(o for o,_,_ in ops[:20])}... unknown_bits={unknown}")
    print("frame bytes:", ''.join(f"{x:02X}" if x is not None else '??' for x in raw))
    print(" ", describe([int(bits[i:i+8][::-1], 2) for i in range(0, 152, 8)]))
