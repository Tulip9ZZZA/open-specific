#!/usr/bin/env python3
"""Fetch a YouTube transcript and compress it into token-cheap lines.

Output contract: one ``[HH:MM:SS] spoken text`` line per phrase. VTT
headers, ``<c>`` tags, HTML entities, and YouTube's rolling-subtitle
duplicates are stripped, so the agent loads a file roughly 70% smaller
than the raw VTT and never touches subtitle markup.
"""

from __future__ import annotations

import argparse
import html
import re
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from utils import ensure_dependencies, format_timestamp  # noqa: E402

TAG_RE = re.compile(r"<[^>]+>")
CUE_TIME_RE = re.compile(
    r"(\d{1,2}:)?\d{1,2}:\d{2}[.,]\d{3}\s*-->\s*(\d{1,2}:)?\d{1,2}:\d{2}[.,]\d{3}"
)

# yt-dlp writes manual subs as "<name>.en.vtt" and auto subs as
# "<name>.en-orig.vtt"; manual beats auto, .vtt beats .srt.
SUB_GLOB_ORDER = ("*.vtt", "*.srt")


def normalize_line(line: str) -> str:
    """Strip tags, inline timestamps, entities, and collapse whitespace."""
    line = TAG_RE.sub("", line)
    line = html.unescape(line)
    line = line.replace("\ufeff", "").strip()
    return re.sub(r"\s+", " ", line)


def cue_start_seconds(timing_line: str) -> float:
    """Parse the start side of a VTT/SRT timing line into float seconds."""
    start_text = timing_line.split("-->")[0].strip().replace(",", ".")
    parts = start_text.split(":")
    parts_float = [float(p) for p in parts]
    while len(parts_float) < 3:
        parts_float.insert(0, 0.0)
    hours, minutes, seconds = parts_float[-3:]
    return hours * 3600 + minutes * 60 + seconds


def parse_subtitle_file(path: Path) -> list[tuple[float, str]]:
    """Extract (start, last-line) cues from a VTT or SRT file.

    YouTube auto-captions roll: each cue block repeats the previous phrase
    and appends the new one, so the newest line is the block's last line.
    Taking the last non-empty line per block removes the roll at the source.
    """
    raw_blocks = path.read_text(encoding="utf-8", errors="replace").split("\n\n")
    cues: list[tuple[float, str]] = []
    for block in raw_blocks:
        lines = [ln for ln in (normalize_line(l) for l in block.splitlines()) if ln]
        timing_idx = next(
            (i for i, ln in enumerate(lines) if "-->" in ln and CUE_TIME_RE.search(ln)),
            None,
        )
        if timing_idx is None or timing_idx + 1 >= len(lines):
            continue
        start = cue_start_seconds(lines[timing_idx])
        text = lines[-1]  # newest line of the rolling window
        cues.append((start, text))
    cues.sort(key=lambda c: c[0])
    return cues


def dedupe_cues(cues: list[tuple[float, str]]) -> list[tuple[float, str]]:
    """Collapse remaining rolling duplicates with word-boundary-aware prefix cuts.

    A cue that extends the previous cue contributes only its tail ("welcome"
    followed by "welcome back" yields "welcome", then "back"); a cue contained
    in the previous one is dropped entirely.
    """
    out: list[tuple[float, str]] = []
    prev = ""
    for start, text in cues:
        if not text or text == prev:
            continue
        if prev and text.startswith(prev) and len(text) > len(prev):
            tail = text[len(prev) :].strip() if text[len(prev)] == " " else ""
            if tail:
                out.append((start, tail))
        elif prev and text.startswith(prev):
            pass  # identical to previous after normalization
        else:
            out.append((start, text))
        prev = text
    return out


def _yt_dlp_cmd(url: str, out_template: Path, android_fallback: bool) -> list[str]:
    cmd = [
        "yt-dlp",
        "--skip-download",
        "--write-sub",
        "--write-auto-sub",
        "--sub-lang",
        "en",
        "--sub-format",
        "vtt/srt/best",
        "-o",
        str(out_template),
    ]
    if android_fallback:
        cmd += ["--extractor-args", "youtube:player_client=android"]
    cmd.append(url)
    return cmd


def _fetch_sub_file(url: str, tmp: Path) -> Path | None:
    """Run yt-dlp (default client, then android fallback) and return a sub file."""
    last_stderr = ""
    for attempt, android in enumerate((False, True)):
        proc = subprocess.run(
            _yt_dlp_cmd(url, tmp / "sub", android),
            capture_output=True,
            text=True,
            timeout=300,
        )
        sub_file = _pick_sub_file(tmp)
        if sub_file is not None:
            return sub_file
        last_stderr = (proc.stderr or proc.stdout or "").strip()[-500:]
        print(
            f"fetch attempt {attempt + 1}/2 failed"
            + (" (android client)" if android else ""),
            file=sys.stderr,
        )
        if last_stderr:
            print(last_stderr, file=sys.stderr)
    return None


def _pick_sub_file(tmp: Path) -> Path | None:
    """Pick the best subtitle file yt-dlp produced: manual > auto, vtt > srt."""
    candidates = [p for pattern in SUB_GLOB_ORDER for p in tmp.glob(pattern)]
    if not candidates:
        return None

    def score(p: Path) -> tuple[int, int, int]:
        manual = 0 if p.stem.endswith(".en") else 1  # ".en.vtt" vs ".en-orig.vtt"
        vtt = 0 if p.suffix == ".vtt" else 1
        return (manual, vtt, -p.stat().st_size)

    return sorted(candidates, key=score)[0]


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Download a YouTube transcript as compact [HH:MM:SS] lines"
    )
    parser.add_argument("--url", required=True, help="YouTube video URL")
    parser.add_argument("--out", required=True, help="path of the transcript .txt to write")
    args = parser.parse_args()

    ensure_dependencies()
    out_path = Path(args.out).expanduser()
    out_path.parent.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(prefix="specific_cut_subs_") as tmp_dir:
        sub_file = _fetch_sub_file(args.url, Path(tmp_dir))
        if sub_file is None:
            print(
                "error: yt-dlp produced no English subtitles "
                "(video may have captions disabled or be unavailable)",
                file=sys.stderr,
            )
            return 1
        cues = dedupe_cues(parse_subtitle_file(sub_file))

    lines = [f"[{format_timestamp(start)}] {text}" for start, text in cues]
    out_path.write_text("\n".join(lines) + ("\n" if lines else ""), encoding="utf-8")
    chars = sum(len(line) for line in lines)
    print(f"wrote {len(lines)} lines ({chars} chars) -> {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
