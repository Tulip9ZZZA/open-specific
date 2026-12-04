#!/usr/bin/env python3
"""Shared helpers for SpecificCut: dependency checks, timestamp math, slugs.

Standard library only. Every other script imports from here, so the
dependency contract lives in exactly one place.
"""

from __future__ import annotations

import argparse
import re
import shutil
import sys

# Tools the engine depends on, with per-OS install commands.
REQUIRED_TOOLS = ("yt-dlp", "ffmpeg", "ffprobe")

INSTALL_COMMANDS = {
    "yt-dlp": {
        "linux": "pip install yt-dlp",
        "macos": "brew install yt-dlp",
        "windows": "pip install yt-dlp",
    },
    "ffmpeg": {
        "linux": "sudo apt install ffmpeg",
        "macos": "brew install ffmpeg",
        "windows": "winget install Gyan.FFmpeg",
    },
    # ffprobe ships inside the ffmpeg package on every OS.
    "ffprobe": {
        "linux": "sudo apt install ffmpeg",
        "macos": "brew install ffmpeg",
        "windows": "winget install Gyan.FFmpeg",
    },
}

_SLUG_RE = re.compile(r"[^a-z0-9]+")
_NUMERIC_RE = re.compile(r"\d+(?:\.\d+)?")


def platform_key() -> str:
    """Map sys.platform onto the INSTALL_COMMANDS keys."""
    if sys.platform.startswith("win"):
        return "windows"
    if sys.platform == "darwin":
        return "macos"
    return "linux"


def missing_tools() -> list[str]:
    """Return the subset of REQUIRED_TOOLS that is not on PATH."""
    return [tool for tool in REQUIRED_TOOLS if shutil.which(tool) is None]


def ensure_dependencies() -> None:
    """Exit with exact install commands when a required tool is missing."""
    missing = missing_tools()
    if not missing:
        return
    os_key = platform_key()
    print("Missing required tools:", ", ".join(missing), file=sys.stderr)
    for tool in missing:
        print(f"  {tool} ({os_key})  ->  {INSTALL_COMMANDS[tool][os_key]}", file=sys.stderr)
    print("Install the tools above, then re-run.", file=sys.stderr)
    raise SystemExit(2)


def parse_timestamp(value: str | int | float) -> float:
    """Parse `HH:MM:SS(.ms)`, `MM:SS`, or bare seconds into float seconds.

    Raises ValueError with a human-readable message on malformed input.
    """
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        seconds = float(value)
        if seconds < 0:
            raise ValueError(f"timestamp must be >= 0, got {value}")
        return seconds

    text = str(value).strip()
    parts = text.split(":")
    if 1 <= len(parts) <= 3 and all(_NUMERIC_RE.fullmatch(p) for p in parts):
        total = 0.0
        for part in parts:
            total = total * 60 + float(part)
        return total
    raise ValueError(
        f"malformed timestamp {value!r}: use HH:MM:SS, MM:SS, or seconds"
    )


def format_timestamp(seconds: float) -> str:
    """Format float seconds as `HH:MM:SS` (hours always shown, floor)."""
    seconds = max(0, int(seconds))
    hours, rem = divmod(seconds, 3600)
    minutes, secs = divmod(rem, 60)
    return f"{hours:02d}:{minutes:02d}:{secs:02d}"


def slugify_title(title: str, max_length: int = 48) -> str:
    """Lowercase alphanumeric-and-hyphen slug, safe for output filenames."""
    slug = _SLUG_RE.sub("-", title.strip().lower()).strip("-")
    slug = slug[:max_length].rstrip("-")
    return slug or "clip"


def _self_check() -> int:
    """`utils.py --check`: verify yt-dlp, ffmpeg, ffprobe are on PATH."""
    os_key = platform_key()
    missing: list[str] = []
    for tool in REQUIRED_TOOLS:
        found = shutil.which(tool)
        if found:
            print(f"OK       {tool:8s} ({found})")
        else:
            missing.append(tool)
            print(f"MISSING  {tool:8s} install with: {INSTALL_COMMANDS[tool][os_key]}")
    if missing:
        print(f"\n{len(missing)} tool(s) missing on {os_key}. Install, then re-run.", file=sys.stderr)
        return 1
    print("\nAll dependencies present.")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="SpecificCut shared helpers")
    parser.add_argument(
        "--check",
        action="store_true",
        help="verify yt-dlp, ffmpeg, ffprobe exist on PATH and exit",
    )
    args = parser.parse_args()
    if args.check:
        return _self_check()
    parser.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
