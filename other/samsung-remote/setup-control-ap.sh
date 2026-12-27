#!/bin/bash
# Create an isolated Wi-Fi AP for the Samsung G85SB monitor.
#
# The AP has DHCP for the monitor but no internet or home-LAN routing.
# Packet rules make the monitor unable to reach the PC or anything else,
# and stop the PC from advertising hostname/mDNS/SSDP on the AP:
#   - FORWARD from wlp4s0 is dropped (no internet, no home LAN)
#   - INPUT from wlp4s0 is dropped except established replies and DHCP
#   - OUTPUT to wlp4s0 is dropped except DHCP replies and TCP 1516 to the
#     monitor subnet (the IP Control connection the PC initiates)
#   - IPv6 is disabled on wlp4s0 and the AP uses a locally administered MAC
#
# The monitor still sees the AP MAC and source IP (10.42.0.1) because IP
# Control is an IP connection from this PC to the monitor.
#
# Run once as root: sudo bash setup-control-ap.sh
# Monitor setup: connect to SSID "g85sb-control" (password "g85sbcontrol"),
# then enable Settings -> Network -> Expert Settings -> IP Remote.

set -euo pipefail

IFACE=wlp4s0
SSID=g85sb-control
PASSWORD=g85sbcontrol
CONNECTION=G85SB-control
ADDRESS=10.42.0.1/24

if ! command -v dnsmasq >/dev/null 2>&1; then
  pacman -S --needed --noconfirm dnsmasq
fi

cat > /etc/NetworkManager/dispatcher.d/90-g85sb-isolate <<'EOF'
#!/bin/bash
# Isolate the monitor-only Wi-Fi AP from the PC, internet and home LAN.
IFACE=wlp4s0
IPT=/usr/bin/iptables
IPT6=/usr/bin/ip6tables
[ "$1" = "$IFACE" ] || exit 0

clear_rules() {
  for chain in FWD IN OUT; do
    while $IPT -w -C FORWARD -i "$IFACE" -j "G85SB_$chain" 2>/dev/null; do
      $IPT -w -D FORWARD -i "$IFACE" -j "G85SB_$chain"
    done
    while $IPT -w -C INPUT -i "$IFACE" -j "G85SB_$chain" 2>/dev/null; do
      $IPT -w -D INPUT -i "$IFACE" -j "G85SB_$chain"
    done
    while $IPT -w -C OUTPUT -o "$IFACE" -j "G85SB_$chain" 2>/dev/null; do
      $IPT -w -D OUTPUT -o "$IFACE" -j "G85SB_$chain"
    done
    while $IPT6 -w -C FORWARD -i "$IFACE" -j "G85SB6_$chain" 2>/dev/null; do
      $IPT6 -w -D FORWARD -i "$IFACE" -j "G85SB6_$chain"
    done
    while $IPT6 -w -C INPUT -i "$IFACE" -j "G85SB6_$chain" 2>/dev/null; do
      $IPT6 -w -D INPUT -i "$IFACE" -j "G85SB6_$chain"
    done
    while $IPT6 -w -C OUTPUT -o "$IFACE" -j "G85SB6_$chain" 2>/dev/null; do
      $IPT6 -w -D OUTPUT -o "$IFACE" -j "G85SB6_$chain"
    done
    $IPT -w -F "G85SB_$chain" 2>/dev/null || true
    $IPT -w -X "G85SB_$chain" 2>/dev/null || true
    $IPT6 -w -F "G85SB6_$chain" 2>/dev/null || true
    $IPT6 -w -X "G85SB6_$chain" 2>/dev/null || true
  done
}

case "$2" in
  up)
    clear_rules
    sysctl -q -w "net.ipv6.conf.$IFACE.disable_ipv6=1"
    $IPT -w -N G85SB_FWD
    $IPT -w -A G85SB_FWD -j DROP
    $IPT -w -I FORWARD 1 -i "$IFACE" -j G85SB_FWD
    $IPT -w -N G85SB_IN
    $IPT -w -A G85SB_IN -m conntrack --ctstate ESTABLISHED,RELATED -j ACCEPT
    $IPT -w -A G85SB_IN -p udp --sport 68 --dport 67 -j ACCEPT
    $IPT -w -A G85SB_IN -j DROP
    $IPT -w -I INPUT 1 -i "$IFACE" -j G85SB_IN
    $IPT -w -N G85SB_OUT
    $IPT -w -A G85SB_OUT -m conntrack --ctstate ESTABLISHED,RELATED -j ACCEPT
    $IPT -w -A G85SB_OUT -p udp --sport 67 --dport 68 -j ACCEPT
    $IPT -w -A G85SB_OUT -d 10.42.0.0/24 -p tcp --dport 1516 -j ACCEPT
    $IPT -w -A G85SB_OUT -j DROP
    $IPT -w -I OUTPUT 1 -o "$IFACE" -j G85SB_OUT
    for chain in FWD IN OUT; do
      $IPT6 -w -N "G85SB6_$chain" 2>/dev/null || true
      $IPT6 -w -A "G85SB6_$chain" -j DROP 2>/dev/null || true
    done
    $IPT6 -w -I FORWARD 1 -i "$IFACE" -j G85SB6_FWD
    $IPT6 -w -I INPUT 1 -i "$IFACE" -j G85SB6_IN
    $IPT6 -w -I OUTPUT 1 -o "$IFACE" -j G85SB6_OUT
    ;;
  down)
    clear_rules
    ;;
esac
exit 0
EOF
chmod 755 /etc/NetworkManager/dispatcher.d/90-g85sb-isolate
chown root:root /etc/NetworkManager/dispatcher.d/90-g85sb-isolate

mkdir -p /etc/NetworkManager/dnsmasq-shared.d
cat > /etc/NetworkManager/dnsmasq-shared.d/g85sb.conf <<'EOF'
no-resolv
no-hosts
dhcp-host=a0:d7:f3:8e:f1:fe,10.42.0.160
EOF

nmcli connection delete "$CONNECTION" 2>/dev/null || true
nmcli connection add type wifi ifname "$IFACE" con-name "$CONNECTION" ssid "$SSID" \
  802-11-wireless.mode ap \
  802-11-wireless.band bg \
  802-11-wireless.channel 6 \
  802-11-wireless.cloned-mac-address 02:00:00:00:00:01 \
  802-11-wireless-security.key-mgmt wpa-psk \
  802-11-wireless-security.psk "$PASSWORD" \
  ipv4.method shared \
  ipv4.addresses "$ADDRESS" \
  ipv6.method disabled \
  connection.autoconnect yes \
  connection.autoconnect-priority 100

nmcli connection up "$CONNECTION"
/etc/NetworkManager/dispatcher.d/90-g85sb-isolate "$IFACE" up
nmcli -f GENERAL.STATE,GENERAL.CONNECTION,IP4.ADDRESS device show "$IFACE"
/usr/bin/iptables -w -S FORWARD | grep G85SB
/usr/bin/iptables -w -S INPUT | grep G85SB
/usr/bin/iptables -w -S OUTPUT | grep G85SB
sysctl net.ipv6.conf.$IFACE.disable_ipv6
