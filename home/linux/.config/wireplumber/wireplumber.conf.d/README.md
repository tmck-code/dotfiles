# Bluetooth headphones (Sennheiser MOMENTUM 4) — "connected but silent"

Symptom: headphones connect, pavucontrol shows the sink running, PipeWire is
sending frames, headset-side volume is non-zero, and there is no sound.

## Real cause (found 2026-10-13)

The MOMENTUM 4 keeps two devices connected at once (multipoint). When the other
device (the NVIDIA Shield downstairs) is the active media source, the headset
accepts the PC's A2DP stream and plays silence. Calls outrank media, so the
HSP/HFP profile still produces (bad) sound, which is the tell-tale sign.

Fix: in the Sennheiser Smart Control app, Connections -> disconnect the other
device, or turn multipoint off (app 3.37.3+). Firmware 2.13.42 is current.

Not the cause (all ruled out that night): codec (AAC, SBC-XQ, aptX HD all
silent), PipeWire transport, headset power cycle, adapter power cycle, which
adapter (ASUS USB-BT500 dongle and the onboard Intel AX200 behaved the same).
The codec change in 51-bluez-no-aptx.conf only "fixed" it on 2026-10-12 because
re-pairing briefly made the PC the active device.

## Two adapters

- hci0 BC:FC:E7:29:B8:D5  ASUS USB-BT500 (Realtek RTL8761BU, USB dongle)
- hci1 50:2F:9B:A6:85:41  Intel AX200 (onboard)

Both are powered and both can pair with the same device, which makes devices
(the Scroll Dial did this) reconnect to whichever adapter answers first.
`bluetoothctl` defaults to the Intel one, so `bluetoothctl info <mac>` says
"not available" for devices paired on the dongle; use busctl with the hci path.
Headphones are now paired on both. Pick one adapter and remove the other's
pairings, or disable one adapter.

## Quick checks

```sh
# per-adapter device list + connected state
for d in $(busctl tree org.bluez --list | grep -E '^/org/bluez/hci[01]/dev_[0-9A-F_]+$'); do
  printf '%s ' $d; busctl get-property org.bluez $d org.bluez.Device1 Connected; done

# is audio actually flowing? (RATE column non-zero while playing)
pw-top -b -n 3 | grep bluez_output

# reconnect the headphones (recreates the transport)
D=/org/bluez/hci1/dev_80_C3_BA_69_F1_63
busctl call org.bluez $D org.bluez.Device1 Disconnect; sleep 3
busctl call org.bluez $D org.bluez.Device1 Connect

# profile stuck on hands-free (sink shows 1ch 8000Hz)?
pactl set-card-profile bluez_card.80_C3_BA_69_F1_63 a2dp-sink
```
