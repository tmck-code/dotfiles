#!/usr/bin/env bash
# Wraps i3status (i3bar JSON), inserts a GPU entry after "cpu_temperature"
# and a monitor brightness/contrast entry after the CPU/GPU section,
# drops entries with empty text, removes the colour from the wireless and
# ethernet entries, removes the leading zero from cpu_usage,
# removes the unit after the used memory value and the decimals from its percentage,
# rounds the disk sizes and percentages to whole numbers ("505.6 GB" -> "506G"),
# puts "|" separators after the ethernet and each disk entry and either side of
# the CPU/GPU and monitor entries, and puts "  /  " between the CPU and GPU entries and
# between the wireless and ethernet entries (or "|" after wireless when
# ethernet is absent). Gaps next to a "|" are SECTION_GAP pixels wide,
# other gaps are ITEM_GAP pixels wide. A blank SECTION_GAP-wide entry is
# appended so the last entry has the same space on its right as on its left.
SECTION_GAP=80
ITEM_GAP=12
i3status --config "$HOME/.config/i3status/i3status.conf" | {
    read -r line; echo "$line"   # {"version":1} header
    read -r line; echo "$line"   # [
    while read -r line; do
        prefix=""
        [[ $line == ,* ]] && prefix="," && line=${line#,}
        IFS=, read -r temp util < <(nvidia-smi --query-gpu=temperature.gpu,utilization.gpu --format=csv,noheader,nounits 2>/dev/null | head -n1 | tr -d ' ')
        if [[ $temp =~ ^[0-9]+$ ]]; then text="󰹑 ${util}% ${temp}°C"; else text="󰹑 ?"; temp=0; fi
        monitor=$(timeout 2 "$HOME/.config/i3status/i3status-monitor.py" 2>/dev/null || true)
        [[ -z $monitor ]] && monitor="󰃟 ?  󰆕 ?"
        echo "$prefix$(jq -c --arg text "$text" --argjson t "$temp" --arg monitor "$monitor" \
            --argjson section_gap "$SECTION_GAP" --argjson item_gap "$ITEM_GAP" '
            ({name: "gpu_temperature", full_text: $text, min_width: "󰹑 100% 100°C", align: "left"} + (if $t >= 80 then {color: "#FF0000"} else {} end)) as $gpu
            | {name: "section_separator", full_text: "|", color: "#888888"} as $sep
            | {name: "slash_separator", full_text: "  /  ", color: "#888888"} as $slash
            | {name: "monitor_picture", full_text: $monitor, min_width: "󰃟 50  󰆕 50", align: "right"} as $monitor
            | map(select(.full_text != ""))
            | map(if .name == "wireless" or .name == "ethernet" then del(.color) else . end)
            | map(if .name == "cpu_usage" then .full_text |= sub(" 0(?=[0-9])"; " ") else . end)
            | map(if .name == "disk_info" then .full_text |= (
                gsub("(?<n>[0-9.]+) (?<u>[KMGT])B"; "\(.n | tonumber | round)\(.u)")
                | gsub("(?<n>[0-9.]+)%"; "\(.n | tonumber | round)%")) else . end)
            | map(if .name == "memory" then .full_text |= (sub(" GiB(?= \\()"; "") | sub("\\.[0-9]+%"; "%")) else . end)
            | (if any(.name == "ethernet") then $slash else $sep end) as $net_sep
            | (map(.name == "wireless") | index(true)) as $w
            | (if $w == null then . else .[:$w + 1] + [$net_sep] + .[$w + 1:] end)
            | map(if .name == "ethernet" or .name == "disk_info" then ., $sep else . end)
            | (map(.name == "cpu_usage") | index(true)) as $c
            | (if $c == null then . else .[:$c] + [$sep] + .[$c:] end)
            | (map(.name == "cpu_temperature") | index(true)) as $i
            | (if $i == null then . + [$gpu, $sep] else .[:$i + 1] + [$slash, $gpu, $sep] + .[$i + 1:] end)
            | (map(.name == "gpu_temperature") | index(true)) as $g
            | (if $g == null then . + [$monitor, $sep] else .[:$g + 2] + [$monitor, $sep] + .[$g + 2:] end)
            | . + [{name: "end_padding", full_text: " ", min_width: $section_gap}]
            | . as $a
            | [range(length) as $k | $a[$k] + {separator_block_width:
                (if $a[$k].name == "slash_separator" or $a[$k + 1].name == "slash_separator"
                    or $a[$k + 1].name == "end_padding" then 0
                 elif $a[$k].name == "section_separator" or $a[$k + 1].name == "section_separator" then $section_gap
                 else $item_gap end)}]' <<<"$line")"
    done
}
