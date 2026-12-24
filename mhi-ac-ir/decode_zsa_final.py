"""Decode Tiqiaa Tview captures of an MHI ZSA-series (RLA502A720) AC frame.

Protocol (per mattbyte/MHI-IR-Climate ir_protocol.py):
  19-byte frame, 152 bits, LSB-first per byte.
  short space (~400us, ~25 ticks) = 0, long space (~1200us, ~75 ticks) = 1.
  1 tick = 16us. Captures are space-run RLE bytes from the Tiqiaa receive mode.
"""
import glob, os

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CAPS = sorted(glob.glob(os.path.join(BASE_DIR, 'captures', 'cap*.bin')))
BASE_FRAME = bytes.fromhex('52aec31ae5f609f807ff004db25aa5ff007f80')
# Reconstructed from cap2 (bytes 6..14) + cap4/cap1 (bytes 12..18); all
# inverted-byte pairs check out.
RECOVERED_FRAME = bytes.fromhex('52aec31ae5f609f807fe01ff00f708ff007f80')

def frame_bits(fr):
    return ''.join(str((b >> i) & 1) for b in fr for i in range(8))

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

def reliable_suffix(ticks):
    def rel(t): return 20 <= t <= 35 or 65 <= t <= 85
    i = len(ticks)
    while i > 0 and rel(ticks[i-1]):
        i -= 1
    return ''.join('1' if t >= 65 else '0' for t in ticks[i:])

def find_best(P, frame):
    fb = frame_bits(frame)
    if len(P) > len(fb): return None
    best = None
    for off in range(0, len(fb) - len(P) + 1):
        mism = sum(a != b for a, b in zip(P, fb[off:off+len(P)]))
        if best is None or mism < best[0]:
            best = (mism, off)
    return best

def decode_fields(b):
    modes = {0xF6: 'cool', 0xF3: 'heat', 0xF5: 'dry', 0xF4: 'fan_only', 0xF7: 'heat_cool'}
    fans = {0xFF: 'auto', 0xFE: 'very_low', 0xFD: 'low', 0x7C & 0xFC: 'medium', 0xFB: 'high'}
    mode_code = b[5] & ~0x08
    power = not bool((b[5] >> 3) & 1)
    temp = (b[8] & 0xF) + 17
    pairs = all((b[i] ^ b[i+1]) == 0xFF for i in range(5, 18, 2))
    return (f"mode={modes.get(mode_code, hex(mode_code))} power={'ON' if power else 'OFF'} "
            f"temp={temp}C fan={fans.get(b[9], hex(b[9]))} "
            f"ud={b[11]:02X}/{b[12]:02X} lr={b[13]:02X}/{b[14]:02X} "
            f"preset={b[15]:02X}/{b[16]:02X} unit={b[17]:02X}/{b[18]:02X} "
            f"invertedPairs={pairs}")

if __name__ == '__main__':
    for fn in CAPS:
        data = open(fn, 'rb').read()
        ticks = [t for pol, t in runs_of(data) if pol == 0 and 18 <= t <= 95]
        if ticks and ticks[-1] <= 22: ticks = ticks[:-1]  # post-trailer gap
        P = reliable_suffix(ticks)
        print(f"\n{os.path.basename(fn)}: {len(data)}B, {len(ticks)} bit-spaces, reliable suffix {len(P)} bits")
        if not P:
            print("  (no reliable bit suffix - weak/noisy fragment)"); continue
        for name, frame in (('base', BASE_FRAME), ('recovered', RECOVERED_FRAME)):
            r = find_best(P, frame)
            if r:
                mism, off = r
                print(f"  best match vs {name:9s} frame: frame bits [{off}:{off+len(P)}], mismatches={mism}")
    print("\nRecovered 19-byte frame:", RECOVERED_FRAME.hex())
    print("State:", decode_fields(RECOVERED_FRAME))
