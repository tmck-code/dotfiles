# MHI ZSA aircon via Tiqiaa USB IR dongle

Status (2026-12-25): working end-to-end; power, mode, temperature and fan encoding verified over IR. Branch: `mhi-ac-ir`.

## Hardware
- AC: Mitsubishi Heavy Industries **SRK50ZSA-W** (R32, 2022), remote **RLA502A720**.
- IR dongle: **Tiqiaa Tview** USB, `10c4:8468`. HID-over-**bulk** (ep `0x01` OUT / `0x81` IN; endpoints are bulk, not interrupt). Accessed from Termux via `termux-usb` (accept Android USB permission prompt once).

## Protocols
### Tiqiaa Tview
- OUT fragments: `02 <len=frag+3> <pktIdx 1..15> <totalFrags> <fragIdx 1..> ` + <=56 bytes.
- Payload: `"ST" <cmdId> <letter> [args] "EN"`. IN replies use report id `01` + same fragment header, and echo cmdId.
- Letters: `V` identity/state, `L` idle(3), `S` send(9), `R` recv(19), `C` cancel, `O` output, `D` IR data. Reply state byte follows the letter (V returns state near the end of its version blob).
- Receive: `L -> S -> R -> C -> O(raw)`, then wait for `D`; re-arm with `O` after each capture. Receiver is very weak/noisy (best ~10 cm); decode only the clean run tail.
- Transmit: `V` -> `S` if state != 9 -> send `D` payload `ST <cmdId> D <freqIdx=0 (38kHz)> <RLE> EN` -> **wait for `O` reply matching cmdId** -> `L`. Never send anything before the O reply: early frames can wedge the firmware (replug fixes it).
- IR RLE: one byte per 16 us run; MSB 1=mark, 0=space; low 7 bits = ticks; `0x7f` continues the same polarity (runs alternate mark/space).

### MHI ZSA AC frame (152-bit / 19 bytes)
- Header 3200 us mark / 1600 us space; bit = 400 us mark + 400 us space (0) or 1200 us space (1); trailer 400 us mark (+20 ms gap used here); **bits LSB-first per byte**.
- Bytes: 0-4 signature `52 ae c3 1a e5`; 5 mode, 6 `^0xFF`; 7/8 temp complement/low nibble (`byte8 & 0xF = temp-17`, `byte7 & 0xF = 15-(temp-17)`); 9 fan, 10 `^0xFF`; 11/12 swing UD; 13/14 swing LR; 15/16 preset; 17/18 unit. Every pair from byte 5 onward is inverted (`b[i] ^ b[i+1] == 0xFF`). Power OFF = flip bit 3 of bytes 5 and 6 (`^= 0x08`).
- Mode codes: cool `F6`, heat `F3`, dry `F5`, fan_only `F4`, heat_cool `F7`. Fan codes: auto `FF`, very_low `FE`, low `FD`, medium `FC`, high `FB`. Temp 18..30 C.
- Captured base frame (remote state: cool ON 24 C, fan very_low): `52aec31ae5f609f807fe01ff00f708ff007f80`.
- Integration default base frame: `52aec31ae5f609f807ff004db25aa5ff007f80`.
- The base frame was recovered from captures `cap1`/`cap2`/`cap4` (each matched a different bit range with 0 errors; remaining bytes are the fixed signature).

## Verified over IR
- Power ON from off: cool 25 C fan auto -> AC turned on; cool 26 C fan auto.
- Power OFF (`52aec31ae5fe01f807ff00ff00f708ff007f80`) -> AC turned off.
- 26 -> 24 and 25 -> 24 (fan auto) transmitted & acknowledged; AC gave double beeps.
- MHI manual: double beep (PipPip) is **normal** when preset temp is 24 C, or AUTO mode, or auto airflow is selected. All sends used fan Auto and/or 24, so double beeps were expected, not an error.
- Confirmed temperature/fan encoding cleanly: cool 26 C **fan Low** -> **single** beep, then cool 24 C **fan Low** -> **double** beep. Matches the MHI manual rule exactly (double/PipPip only when temp=24, AUTO mode, or auto airflow).
- Not yet exercised over IR: heat/dry/fan_only modes, swing (UD/LR), presets, LED/auto-clean. The frame builder supports them; send with matching CLI flags when needed.

## Usage
Dry run (no USB):
```sh
python3 mhi-ac-ir/ac_send.py --mode cool --temp 25 --fan auto
```
Send (Termux; accept USB permission prompt):
```sh
termux-usb -E -e "/data/data/com.termux/files/usr/bin/python $PWD/mhi-ac-ir/ac_send.py --send --mode cool --temp 25 --fan auto" /dev/bus/usb/001/002
```
Options: `--power on|off`, `--mode cool|heat|dry|fan_only|heat_cool`, `--temp 18..30`, `--fan auto|very_low|low|medium|high`, `--preset none|boost|eco|silent|night_setback`, `--ud/--lr`, `--gap-ms`, `--base-frame`. `--send` is required to actually transmit.
Receive capture (run under `termux-usb`): `python tiq_capture.py 180`, then `python decode_zsa_final.py`.

## Files
- `mhi_zsa.py` - frame builder, RLE encode/decode, frame validation/description; `python3 mhi-ac-ir/mhi_zsa.py` runs its self-test.
- `ac_send.py` - CLI builder/sender with safe V -> S -> D -> O-ack -> L sequence.
- `tiq.py` - Termux USB bulk I/O + Tiqiaa protocol helpers; persists cmdId/pkt counters in `tiq_state.json` (runtime, ignored).
- `decode_zsa_final.py` + `captures/` + `ir_capture.log` - raw evidence and decoder for the captured frames.
- `tiq_capture.py` - receive-mode capture script (paths relative to script).
- `experiments/` - earlier exploratory scripts kept for reference; not needed for normal use.

## References
- Tiqiaa protocol: https://github.com/CapraTheBest/tiqiaa-usb-ir (`docs/PROTOCOL.md`), https://gitlab.com/XenRE/tiqiaa-usb-ir (`TiqiaaUsb.cpp/h`), https://github.com/cclairmont/tiqiaa_lirc, https://github.com/rabits/ir-usb
- MHI ZSA frame: https://github.com/mattbyte/MHI-IR-Climate (`custom_components/mhi_ir_climate/ir_protocol.py`), https://github.com/crankyoldgit/IRremoteESP8266 (`src/ir_MitsubishiHeavy.cpp`)
- MHI manual: PipPip double beep when preset temp is 24 C, AUTO mode, or auto airflow is selected.
