"""MHI ZSA-series (RLA502A720) IR frame builder + Tiqiaa 16us RLE encoder.

Frame spec from mattbyte/MHI-IR-Climate ir_protocol.py + our own captures:
  19 bytes / 152 bits, LSB-first per byte.
  1 tick = 16 us.
  Header: 3200us mark, 1600us space.
  Bit: 400us mark, then 400us space (0) or 1200us space (1).
  Trailer: 400us mark, then gap.
  Inverted byte pairs from byte 5 onward (byte5/6, 7/8, 9/10, ..., 17/18 -> xor 0xFF).
"""

CAPTURED_BASE_FRAME = bytes.fromhex('52aec31ae5f609f807fe01ff00f708ff007f80')
INTEGRATION_BASE_FRAME = bytes.fromhex('52aec31ae5f609f807ff004db25aa5ff007f80')

FRAME_LEN = 19
TICK_US = 16
HEADER_MARK_US = 3200
HEADER_SPACE_US = 1600
BIT_MARK_US = 400
ZERO_SPACE_US = 400
ONE_SPACE_US = 1200
TRAILER_MARK_US = 400
DEFAULT_GAP_US = 20000
DEFAULT_FREQ_INDEX = 0  # 38000 Hz in the Tiqiaa frequency table

MODE_CODES = {'cool': 0xF6, 'heat': 0xF3, 'dry': 0xF5, 'fan_only': 0xF4, 'heat_cool': 0xF7}
FAN_CODES = {'auto': 0xFF, 'very_low': 0xFE, 'low': 0xFD, 'medium': 0xFC, 'high': 0xFB}
PRESET_CODES = {'none': 0xFF, 'boost': 0xFF, 'silent': 0x7F, 'night_setback': 0xBF}
PRESET_ECO_FAN = 0xF9
BOOST_FAN_MASK = 0x08
POWER_BITS = (43, 51)

UD_CODES = {'3d_auto': 0x2D, '3d': 0x2D, 'stop': 0x3F, '0': 0xDF, '30': 0xBF,
            '45': 0x9F, '60': 0x7F, '90': 0x5F, 'moving': 0xFF}
LR_CODES = {'stop': 0x37, 'hard_left': 0x3E, 'left': 0x3D, 'straight': 0x3C,
            'right': 0x3B, 'hard_right': 0x3A, 'wide': 0x38, 'narrow': 0x39,
            'moving': 0x3F}
LED_DIM_LR_MASK = 0x10
LED_OFF_BYTE = 17
LED_OFF_MASK = 0x01
AUTO_CLEAN_MASK = 0x04
INSTALL_POSITION_MASK = 0x60
INSTALL_POSITION_CODES = {'left': 0x00, 'right': 0x20, 'centre': 0x40, 'center': 0x40}


def _set_bit(buf, idx, value):
    b, bit = divmod(idx, 8)
    if value:
        buf[b] |= 1 << bit
    else:
        buf[b] &= ~(1 << bit)


def build_frame(base_frame=None, mode='cool', temp=24, power_on=True, fan='very_low',
                preset='none', swing_ud=None, swing_lr=None, led=None,
                auto_clean=None, install_position=None):
    base = bytes.fromhex(base_frame) if isinstance(base_frame, str) else bytes(base_frame or CAPTURED_BASE_FRAME)
    if len(base) != FRAME_LEN:
        raise ValueError(f'base frame must be {FRAME_LEN} bytes')
    if mode not in MODE_CODES:
        raise ValueError(f'mode must be one of {sorted(MODE_CODES)}')
    if not 18 <= temp <= 30:
        raise ValueError('temp must be 18..30')
    if fan not in FAN_CODES:
        raise ValueError(f'fan must be one of {sorted(FAN_CODES)}')
    if preset not in PRESET_CODES:
        raise ValueError(f'preset must be one of {sorted(PRESET_CODES)}')

    frame = bytearray(base)

    # Mode + power bit (bit 3 of bytes 5/6, i.e. bits 43 and 51).
    mode_code = MODE_CODES[mode]
    frame[5] = mode_code
    frame[6] = mode_code ^ 0xFF
    if not power_on:
        for bit_index in POWER_BITS:
            frame[bit_index // 8] ^= 1 << (bit_index % 8)

    # Temperature: low nibble of byte 8 = temp-17 (LSB-first bits 64..67);
    # low nibble of byte 7 = 15 - that.
    temp_code = temp - 17
    frame[8] = (frame[8] & 0xF0) | (temp_code & 0x0F)
    frame[7] = (frame[7] & 0xF0) | ((15 - temp_code) & 0x0F)

    # Fan + preset.
    fan_code = FAN_CODES[fan]
    if preset == 'boost':
        fan_code &= ~BOOST_FAN_MASK
    elif preset == 'eco':
        fan_code = PRESET_ECO_FAN
    frame[9] = fan_code
    frame[10] = fan_code ^ 0xFF
    preset_code = PRESET_CODES[preset]
    frame[15] = preset_code
    frame[16] = preset_code ^ 0xFF

    # Swing: only touch these bytes when explicitly requested; otherwise keep
    # whatever the base frame (the captured remote state) had.
    if swing_ud is not None or swing_lr is not None:
        if swing_ud is None:
            ud_code = UD_CODES['stop']
        elif swing_ud in UD_CODES:
            ud_code = UD_CODES[swing_ud]
        else:
            raise ValueError(f'ud must be one of {sorted(UD_CODES)}')
        if swing_lr is None:
            lr_code = LR_CODES['stop']
        elif swing_lr in LR_CODES:
            lr_code = LR_CODES[swing_lr]
        else:
            raise ValueError(f'lr must be one of {sorted(LR_CODES)}')
        if led == 'dim':
            lr_code &= ~LED_DIM_LR_MASK
        else:
            lr_code |= LED_DIM_LR_MASK
        frame[11] = ud_code
        frame[12] = ud_code ^ 0xFF
        frame[13] = lr_code
        frame[14] = lr_code ^ 0xFF

    # Unit byte (LED off / auto clean / install position): only touch if asked.
    unit = frame[LED_OFF_BYTE]
    if led == 'off':
        unit &= ~LED_OFF_MASK
    elif led == 'normal':
        unit |= LED_OFF_MASK
    if auto_clean is not None:
        if auto_clean:
            unit &= ~AUTO_CLEAN_MASK
        else:
            unit |= AUTO_CLEAN_MASK
    if install_position is not None:
        key = install_position.lower()
        if key not in INSTALL_POSITION_CODES:
            raise ValueError(f'install_position must be one of {sorted(INSTALL_POSITION_CODES)}')
        unit = (unit & ~INSTALL_POSITION_MASK) | INSTALL_POSITION_CODES[key]
    if led is not None or auto_clean is not None or install_position is not None:
        frame[LED_OFF_BYTE] = unit
        frame[LED_OFF_BYTE + 1] = unit ^ 0xFF

    return bytes(frame)


def frame_to_pulses(frame, gap_us=DEFAULT_GAP_US):
    """Signed durations in us: +mark, -space. MHI ZSA bit order LSB-first."""
    if len(frame) != FRAME_LEN:
        raise ValueError('bad frame length')
    pulses = [HEADER_MARK_US, -HEADER_SPACE_US]
    for byte in frame:
        for i in range(8):
            bit = (byte >> i) & 1
            pulses.append(BIT_MARK_US)
            pulses.append(-(ONE_SPACE_US if bit else ZERO_SPACE_US))
    pulses.append(TRAILER_MARK_US)
    if gap_us:
        pulses.append(-gap_us)
    return pulses


def pulses_to_rle(pulses):
    """Tiqiaa IR RLE: one byte per run; MSB 1=mark,0=space; low7 ticks of 16us;
    0x7f chunks continue the same polarity; runs alternate mark/space."""
    out = bytearray()
    for v in pulses:
        is_mark = v > 0
        ticks = max(1, int(round(abs(v) / TICK_US)))
        flag = 0x80 if is_mark else 0x00
        while ticks > 0:
            chunk = min(127, ticks)
            out.append(flag | chunk)
            ticks -= chunk
    return bytes(out)


def rle_to_pulses(rle):
    runs = []
    cur = None
    t = 0
    for b in rle:
        pol = 1 if (b & 0x80) else 0
        mag = b & 0x7F
        if pol == cur:
            t += mag
        else:
            if cur is not None:
                runs.append(t if cur else -t)
            cur, t = pol, mag
    if cur is not None:
        runs.append(t if cur else -t)
    return [x * TICK_US for x in runs]


def frame_to_rle(frame, gap_us=DEFAULT_GAP_US):
    return pulses_to_rle(frame_to_pulses(frame, gap_us))


def check_frame(frame):
    errs = []
    if len(frame) != FRAME_LEN:
        return ['wrong length']
    if frame[:5] != b'\x52\xae\xc3\x1a\xe5':
        errs.append('unexpected signature')
    for i in range(5, 18, 2):
        if frame[i] ^ frame[i + 1] != 0xFF:
            errs.append(f'inverted pair mismatch at bytes {i}/{i+1}: '
                        f'{frame[i]:02X}/{frame[i+1]:02X}')
    return errs


def describe_frame(frame):
    modes = {v: k for k, v in MODE_CODES.items()}
    fans = {v: k for k, v in FAN_CODES.items()}
    power = not bool((frame[5] >> 3) & 1)
    mode = modes.get(frame[5] & ~0x08, f'0x{frame[5] & ~0x08:02X}')
    temp = (frame[8] & 0x0F) + 17
    fan = fans.get(frame[9], f'0x{frame[9]:02X}')
    errs = check_frame(frame)
    return (f"mode={mode} power={'ON' if power else 'OFF'} temp={temp}C fan={fan} "
            f"bytes={frame.hex()} valid={'YES' if not errs else 'NO: ' + '; '.join(errs)}")


if __name__ == '__main__':
    # Self-test: rebuilding the captured state must reproduce the captured frame.
    f = build_frame(CAPTURED_BASE_FRAME, mode='cool', temp=24, power_on=True, fan='very_low')
    assert f == CAPTURED_BASE_FRAME, f.hex()
    f2 = build_frame(INTEGRATION_BASE_FRAME, mode='cool', temp=24, power_on=True, fan='auto')
    assert f2 == INTEGRATION_BASE_FRAME, f2.hex()
    rle = frame_to_rle(f)
    pulses = rle_to_pulses(rle)
    assert pulses == frame_to_pulses(f)
    print('self-test OK')
    print(describe_frame(f))
    print('RLE bytes:', len(rle))
