#!/usr/bin/env python3
"""Build and optionally send an MHI ZSA aircon frame through the Tiqiaa Tview dongle.

Dry run (default, no USB access needed):
  python3 .scratch/ac_send.py --temp 25 --fan auto

Send:
  termux-usb -E -e "/data/data/com.termux/files/usr/bin/python $PWD/.scratch/ac_send.py --send --temp 25 --fan auto" /dev/bus/usb/001/002

Safety: waits for the dongle's physical-emission acknowledgement after the IR
frame before sending anything else, per the Tiqiaa protocol.
"""
import argparse, os, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import mhi_zsa

def parse_args(argv=None):
    p = argparse.ArgumentParser(description='MHI ZSA AC frame builder / Tiqiaa sender')
    p.add_argument('--send', action='store_true', help='actually transmit (needs TERMUX_USB_FD)')
    p.add_argument('--mode', choices=sorted(mhi_zsa.MODE_CODES), default='cool')
    p.add_argument('--temp', type=int, default=24, help='target temperature 18..30 C (default 24)')
    p.add_argument('--fan', choices=sorted(mhi_zsa.FAN_CODES), default='very_low')
    p.add_argument('--power', choices=['on', 'off'], default='on')
    p.add_argument('--preset', choices=sorted(mhi_zsa.PRESET_CODES), default='none')
    p.add_argument('--ud', default=None, help='vertical swing code (optional)')
    p.add_argument('--lr', default=None, help='horizontal swing code (optional)')
    p.add_argument('--led', choices=['dim', 'normal', 'off'], default=None)
    p.add_argument('--auto-clean', choices=['on', 'off'], default=None)
    p.add_argument('--install-position', choices=['left', 'right', 'centre'], default=None)
    p.add_argument('--base-frame', default=None, help='19-byte hex base frame')
    p.add_argument('--gap-ms', type=float, default=20.0, help='post-frame gap in ms (default 20)')
    p.add_argument('--freq-index', type=int, default=mhi_zsa.DEFAULT_FREQ_INDEX)
    p.add_argument('--ack-timeout-ms', type=int, default=3000)
    return p.parse_args(argv)

def main(argv=None):
    a = parse_args(argv)
    auto_clean = None if a.auto_clean is None else (a.auto_clean == 'on')
    frame = mhi_zsa.build_frame(
        base_frame=a.base_frame, mode=a.mode, temp=a.temp, power_on=(a.power == 'on'),
        fan=a.fan, preset=a.preset, swing_ud=a.ud, swing_lr=a.lr, led=a.led,
        auto_clean=auto_clean, install_position=a.install_position)
    errs = mhi_zsa.check_frame(frame)
    if errs:
        print('FRAME INVALID:', '; '.join(errs)); return 2
    gap_us = int(a.gap_ms * 1000)
    rle = mhi_zsa.frame_to_rle(frame, gap_us=gap_us)
    # Self-check round trip.
    if mhi_zsa.rle_to_pulses(rle) != mhi_zsa.frame_to_pulses(frame, gap_us=gap_us):
        print('RLE round-trip check failed'); return 2
    print('Planned command:', mhi_zsa.describe_frame(frame))
    print(f'RLE: {len(rle)} bytes, ~{sum(abs(x) for x in mhi_zsa.frame_to_pulses(frame, gap_us))} us including gap')
    if not a.send:
        print('DRY RUN - nothing sent. Re-run with --send (under termux-usb) to transmit.')
        return 0

    import tiq  # claims interface via TERMUX_USB_FD
    ok = False
    try:
        print('=== query state (V) ===', flush=True)
        p, st = tiq.cmd_wait('V', 800)
        print('state =', st, flush=True)
        if st is None:
            print('ERROR: no reply to V; aborting before any IR transmission.', flush=True)
            return 1
        if st != 9:
            print('=== enter send mode (S) ===', flush=True)
            p, st = tiq.cmd_wait('S', 800)
            print('state =', st, flush=True)
            if st != 9:
                print(f'ERROR: device did not enter send mode (state={st}); aborting.', flush=True)
                return 1
        cmd_id = tiq.next_cmdid()
        payload = b'ST' + bytes([cmd_id, ord('D'), a.freq_index & 0xFF]) + rle + b'EN'
        frags = (len(payload) + 55) // 56
        print(f'=== transmit IR (cmdId={cmd_id}, payload={len(payload)}B, fragments={frags}) ===', flush=True)
        tiq.send_report2(payload)
        p, st = tiq.recv_reply('O', cmd_id, timeout=a.ack_timeout_ms)
        if p is None:
            print('ERROR: no IR completion reply. Not sending anything else; if the dongle stops '
                  'responding, replug it.', flush=True)
            return 1
        print(f'IR transmission acknowledged (state={st}).', flush=True)
        ok = True
        print('=== return to idle (L) ===', flush=True)
        p2, st2 = tiq.cmd_wait('L', 800)
        print('state =', st2, flush=True)
        return 0
    finally:
        tiq.release()

if __name__ == '__main__':
    sys.exit(main())
