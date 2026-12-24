import glob, os, sys

BASE = os.path.dirname(os.path.abspath(__file__))
CAPS = sorted(glob.glob(os.path.join(BASE, 'captures', 'cap*.bin')))

ZMS_SIG = bytes.fromhex('AD513CE51A')   # Mitsubishi Heavy 152-bit
ZJS_SIG = bytes.fromhex('AD513CD926')   # Mitsubishi Heavy 88-bit

def to_bits(data):
    return ''.join(f'{b:08b}' for b in data)

def runs_of(d):
    runs = []
    cur = None
    t = 0
    for b in d:
        pol = 1 if (b & 0x80) else 0
        mag = b & 0x7f
        if pol == cur:
            t += mag
        else:
            if cur is not None:
                runs.append((cur, t))
            cur, t = pol, mag
    if cur is not None:
        runs.append((cur, t))
    return runs

def space_bits(runs, lo=15, hi=110, split=55):
    """MHI: one_space (short ~26 ticks) => bit 1, zero_space (long ~76) => bit 0."""
    bits = []
    detail = []
    for i, (pol, t) in enumerate(runs):
        if pol == 0 and lo <= t <= hi:
            bits.append('1' if t <= split else '0')
            detail.append(t)
    return ''.join(bits), detail

def find_sig(bits, sig):
    sb = to_bits(sig)
    return [i for i in range(len(bits) - len(sb) + 1) if bits.startswith(sb, i)]

def parse_state(bits, sig, nbits, start):
    chunk = bits[start:start + nbits]
    if len(chunk) < nbits:
        return None
    payload = int(chunk, 2).to_bytes(nbits // 8, 'big')
    return payload

def valid_pairs(raw):
    # MHI: from offset SigLen-2 (3) onward, byte pairs are inverted.
    for i in range(3, len(raw) - 1, 2):
        if raw[i] ^ raw[i+1] != 0xFF:
            return False, i
    return True, None

def decode_ac(raw):
    sig = raw[:5].hex().upper()
    if sig == 'AD513CE51A':
        b = raw
        mode = b[5] & 0x7
        power = (b[5] >> 3) & 1
        clean = (b[5] >> 5) & 1
        filt = (b[5] >> 6) & 1
        temp = (b[7] & 0xF) + 17
        fan = b[9] & 0xF
        swingv = (b[11] >> 4) & 0x7
        three = (b[11] >> 1) & 1
        d = (b[11] >> 4) & 0  # placeholder
        swingh = b[13] & 0xF
        night = (b[15] >> 6) & 1
        silent = (b[15] >> 7) & 1
        modes = {0: 'auto', 1: 'cool', 2: 'dry', 3: 'fan', 4: 'heat'}
        fans = {0: 'auto', 1: 'low', 2: 'med', 3: 'high', 4: 'max', 6: 'econo', 8: 'turbo'}
        sv = {0: 'auto', 1: 'highest', 2: 'high', 3: 'middle', 4: 'low', 5: 'lowest', 6: 'off'}
        sh = {0: 'auto', 1: 'leftMax', 2: 'left', 3: 'middle', 4: 'right', 5: 'rightMax', 6: 'rightLeft', 7: 'leftRight', 8: 'off'}
        return (f"ZMS-152 mode={modes.get(mode, mode)} power={'ON' if power else 'OFF'} temp={temp}C "
                f"fan={fans.get(fan, fan)} swingV={sv.get(swingv, swingv)} swingH={sh.get(swingh, swingh)} "
                f"clean={clean} filter={filt} night={night} silent={silent}")
    if sig == 'AD513CD926':
        b = raw
        mode = b[9] & 0x7
        power = (b[9] >> 3) & 1
        temp = ((b[9] >> 4) & 0xF) + 17
        fan = (b[7] >> 3) & 0x7
        return f"ZJS-88 mode={mode} power={'ON' if power else 'OFF'} temp={temp}C fan={fan}"
    return f"unknown sig={sig}"

for fn in CAPS:
    data = open(fn, 'rb').read()
    runs = runs_of(data)
    bits, detail = space_bits(runs)
    print(f"\n=== {os.path.basename(fn)}: {len(data)} bytes, {len(runs)} runs, {len(bits)} candidate bit-spaces ===")
    print("bits:", bits)
    print("space ticks:", detail)
    for name, sig, nbits in (('ZMS152', ZMS_SIG, 152), ('ZJS88', ZJS_SIG, 88)):
        hits = find_sig(bits, sig)
        if hits:
            for h in hits:
                raw = parse_state(bits, sig, nbits, h)
                ok, bad = valid_pairs(raw) if raw else (False, None)
                print(f"  {name} signature at bit {h}: {raw.hex() if raw else None} invertedPairs={ok} badIdx={bad}")
                if raw:
                    print("   ", decode_ac(raw))
        else:
            print(f"  {name}: no signature")
