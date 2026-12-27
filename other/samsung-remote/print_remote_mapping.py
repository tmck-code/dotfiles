#!/usr/bin/env python3
"""Print the Samsung Smart Control 2016 button map shaped like the remote.

Every remote button arrives as an EV_REL / REL_MISC event. This script draws
the remote layout with the raw event values and the actions the remapper runs
for the app buttons and the volume/channel picture controls.

Usage:
    python3 print_remote_mapping.py
    python3 print_remote_mapping.py --ascii
    python3 print_remote_mapping.py --no-color
"""

from __future__ import annotations

import argparse
import re
import shutil

RESET = "\033[0m"
SHAPE_COLOR = "\033[36m"    # cyan
LABEL_COLOR = "\033[97m"    # bright white
TITLE_COLOR = "\033[1;35m"  # bold magenta
FRAME_COLOR = "\033[94m"    # bright blue
ACTION_COLOR = "\033[92m"   # bright green
DISABLED_COLOR = "\033[90m"  # dim grey

ANSI_RE = re.compile(r"\x1b\[[0-9;]*m")

ASCII_MAP = str.maketrans({
    "╭": "+",
    "╮": "+",
    "╰": "+",
    "╯": "+",
    "─": "-",
    "│": "|",
    "├": "+",
    "┤": "+",
    "▲": "^",
    "▼": "v",
    "◀": "<",
    "▶": ">",
    "●": "O",
    "·": ".",
    "→": "->",
})


class Canvas:
    def __init__(self, width: int, height: int, colors: bool):
        self.colors = colors
        self.rows = [[" "] * width for _ in range(height)]
        self.cols = [[None] * width for _ in range(height)]

    def put(self, r: int, c: int, text: str, color: str | None = None) -> None:
        for offset, char in enumerate(text):
            if 0 <= r < len(self.rows) and 0 <= c + offset < len(self.rows[r]):
                self.rows[r][c + offset] = char
                self.cols[r][c + offset] = color

    def box(
        self,
        r: int,
        c: int,
        width: int,
        body: list[list[tuple[str, str | None]]],
        border: str = SHAPE_COLOR,
    ) -> None:
        inner = width - 2
        self.put(r, c, "╭" + "─" * inner + "╮", border)
        for index, segments in enumerate(body):
            row = r + 1 + index
            self.put(row, c, "│", border)
            col = c + 2
            used = 0
            for text, color in segments:
                self.put(row, col, text, color or LABEL_COLOR)
                col += len(text)
                used += len(text)
            pad = max(0, (width - 4) - used)
            self.put(row, col, " " * pad)
            self.put(row, c + width - 1, "│", border)
        self.put(r + 1 + len(body), c, "╰" + "─" * inner + "╯", border)

    def render(self) -> list[str]:
        out = []
        for row, colors_row in zip(self.rows, self.cols):
            line = ""
            current = None
            for char, color in zip(row, colors_row):
                if char == " ":
                    line += char
                    current = None
                    continue
                if self.colors and color != current:
                    line += color or LABEL_COLOR
                    current = color
                elif not self.colors and current is not None:
                    current = None
                line += char
            if self.colors and current is not None:
                line += RESET
            out.append(line.rstrip())
        # Trim empty rows at the top and bottom.
        while out and not out[0].strip():
            out.pop(0)
        while out and not out[-1].strip():
            out.pop()
        return out


def label_value(label: str, value: int, width: int) -> list[tuple[str, str | None]]:
    text_value = str(value)
    gap = max(1, (width - 4) - len(label) - len(text_value))
    return [(label, LABEL_COLOR), (" " * gap, None), (text_value, ACTION_COLOR)]


def action_row(
    text: str, color: str = ACTION_COLOR
) -> list[tuple[str, str | None]]:
    return [(text, color)]


def build_lines(colors: bool) -> list[str]:
    width = 80
    canvas = Canvas(width, 40, colors)

    left = 10
    right = 67
    remote_width = right - left + 1
    canvas.put(0, left, "╭" + "─" * (remote_width - 2) + "╮", SHAPE_COLOR)
    for row in range(1, 36):
        canvas.put(row, left, "│", SHAPE_COLOR)
        canvas.put(row, right, "│", SHAPE_COLOR)
    canvas.put(36, left, "╰" + "─" * (remote_width - 2) + "╯", SHAPE_COLOR)

    # Top row: Power, mic hole, Voice/Mic.
    canvas.box(2, 15, 11, [label_value("Power", 2, 11)])
    canvas.put(3, 38, "·", SHAPE_COLOR)
    canvas.box(
        2,
        49,
        17,
        [
            label_value("Mic", 160, 17),
            action_row("→ Lock screen"),
        ],
    )

    # Navigation circle.
    canvas.box(
        6,
        25,
        28,
        [
            [(" " * 9, None), ("▲ 96", LABEL_COLOR)],
            [("◀ 101", LABEL_COLOR), ("  OK 104  ", ACTION_COLOR), ("▶ 98", LABEL_COLOR)],
            [(" " * 9, None), ("▼ 97", LABEL_COLOR)],
        ],
    )

    # Back / Home / Play-Pause row.
    canvas.box(12, 15, 13, [label_value("Back", 88, 13)])
    canvas.box(12, 32, 13, [label_value("Home", 121, 13)])
    canvas.box(12, 49, 13, [label_value("Play", 185, 13)])

    # Volume rocker, centre mute, channel rocker.
    canvas.box(16, 15, 11, [label_value("Vol+", 7, 11), label_value("Vol-", 11, 11)])
    canvas.box(17, 30, 18, [label_value("Mute", 15, 18)])
    canvas.box(16, 52, 11, [label_value("Ch+", 18, 11), label_value("Ch-", 16, 11)])

    # Bottom app buttons in the remote's diamond layout.
    canvas.box(
        22,
        28,
        22,
        [
            label_value("Samsung TV+", 180, 22),
            action_row("→ Light/dark"),
        ],
    )
    canvas.box(
        26,
        14,
        22,
        [
            label_value("Netflix", 243, 22),
            action_row("→ YouTube (Chrome)"),
        ],
    )
    canvas.box(
        26,
        42,
        22,
        [
            label_value("Prime Video", 244, 22),
            action_row("→ disabled", DISABLED_COLOR),
        ],
    )
    canvas.box(
        30,
        28,
        22,
        [
            label_value("Disney+", 223, 22),
            action_row("→ Redshift"),
        ],
    )

    canvas.put(35, 36, "S A M S U N G", FRAME_COLOR)
    canvas.put(
        38,
        21,
        "Vol +/-: brightness   Ch +/-: contrast",
        ACTION_COLOR,
    )
    return canvas.render()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--ascii",
        action="store_true",
        help="use ASCII borders and arrows instead of Unicode",
    )
    parser.add_argument(
        "--no-color",
        action="store_true",
        help="disable ANSI colours",
    )
    args = parser.parse_args()

    colors = not args.no_color
    lines = build_lines(colors)

    if args.ascii:
        lines = [ANSI_RE.sub("", line).translate(ASCII_MAP) for line in lines]
        colors = False

    visible = max(display_width(line) for line in lines)
    columns = shutil.get_terminal_size(fallback=(80, 24)).columns
    margin = " " * max(0, (columns - visible) // 2)
    print("\n".join(margin + line for line in lines))
    return 0


def display_width(text: str) -> int:
    return len(ANSI_RE.sub("", text))


if __name__ == "__main__":
    raise SystemExit(main())
