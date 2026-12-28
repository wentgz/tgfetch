from __future__ import annotations

import sys


def format_bytes(size: int) -> str:
    value = float(size)
    for unit in ("B", "KiB", "MiB", "GiB", "TiB"):
        if value < 1024 or unit == "TiB":
            return f"{value:.1f} {unit}" if unit != "B" else f"{int(value)} B"
        value /= 1024
    return f"{size} B"


def show_progress(label: str, current: int, total: int, *, done: bool = False) -> None:
    width = 24
    if total > 0:
        fraction = min(max(current / total, 0.0), 1.0)
        percent = round(fraction * 100)
        filled = round(fraction * width)
        bar = "=" * filled + ">" * (filled < width) + " " * max(0, width - filled - 1)
        details = f"{percent:3d}% {format_bytes(current)}/{format_bytes(total)}"
    else:
        bar = " " * width
        details = format_bytes(current)
    ending = "\n" if done else ""
    sys.stderr.write(f"\r{label:<8} [{bar}] {details}{ending}")
    sys.stderr.flush()
