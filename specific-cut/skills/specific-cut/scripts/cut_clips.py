#!/usr/bin/env python3
"""Surgically cut manifest clips out of a YouTube video and verify them.

Reads a JSON manifest (see references/SCORING.md for the schema), downloads
only the target slices with yt-dlp, optionally crops to 9:16 for Shorts,
and ffprobe-verifies every output (video+audio streams, size > 200 KB,
duration within +/- 3 s of target) with up to 2 retries. `--url` also
accepts a local video file path, in which case ffmpeg cuts it directly.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from utils import (  # noqa: E402
    ensure_dependencies,
    format_timestamp,
    parse_timestamp,
    slugify_title,
)

MAX_CLIP_SECONDS = 1800  # 30 min hard cap; scoring guidance is 35-95 s
MIN_OUTPUT_BYTES = 200 * 1024
DURATION_TOLERANCE_S = 3.0
PORTRAIT_CROP = "crop=trunc(ih*9/16/2)*2:ih"  # even-safe 9:16 center crop


class ClipError(Exception):
    pass


def load_manifest(path: Path) -> list[dict]:
    """Load and validate the manifest JSON array."""
    try:
        entries = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError) as exc:
        raise ClipError(f"manifest {path} is not readable JSON: {exc}") from exc
    if not isinstance(entries, list) or not entries:
        raise ClipError("manifest must be a non-empty JSON array")

    validated: list[dict] = []
    for i, entry in enumerate(entries):
        try:
            rank = int(entry["rank"])
            title = str(entry["title"]).strip()
            start = parse_timestamp(entry["start"])
            end = parse_timestamp(entry["end"])
        except (KeyError, TypeError, ValueError) as exc:
            raise ClipError(f"manifest entry #{i + 1} invalid: {exc}") from exc
        if not title:
            raise ClipError(f"manifest entry #{i + 1} has an empty title")
        if end <= start:
            raise ClipError(f"manifest entry #{i + 1}: end must be after start")
        if end - start > MAX_CLIP_SECONDS:
            raise ClipError(f"manifest entry #{i + 1}: clip longer than {MAX_CLIP_SECONDS}s")
        validated.append(
            {
                "rank": rank,
                "title": title,
                "hook": str(entry.get("hook", "")).strip(),
                "start": start,
                "end": end,
            }
        )
    return validated


def _run(cmd: list[str], timeout: int = 900) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)


def _download_slice(url: str, start: float, end: float, out_base: Path, aspect: str) -> Path:
    """yt-dlp path: download only the requested section, mp4-first."""
    window = f"*{format_timestamp(start)}-{format_timestamp(end)}"
    cmd = [
        "yt-dlp",
        "--download-sections", window,
        "--force-keyframes-at-cuts",
        "-S", "vcodec:h264,acodec:m4a",
        "--merge-output-format", "mp4",
        "--no-playlist",
        "-o", f"{out_base}.%(ext)s",
    ]
    if aspect == "9:16":
        # Spec post-processor crop; verified portrait below and re-cut by
        # _crop_portrait if the pp-args path did not fire on this format.
        cmd += [
            "--postprocessor-args",
            f"ffmpeg:-vf {PORTRAIT_CROP} -c:v libx264 -crf 18 -preset fast -c:a copy",
        ]
    cmd.append(url)

    attempts = 3  # 1 normal + 2 retries with the ffmpeg downloader
    for attempt in range(1, attempts + 1):
        run_cmd = cmd + (["--downloader", "ffmpeg"] if attempt > 1 else [])
        proc = _run(run_cmd)
        produced = _collect_output(out_base)
        if produced is not None:
            return produced
        stderr_tail = (proc.stderr or "").strip()[-400:]
        print(f"  attempt {attempt}/{attempts} failed for {out_base.name}", file=sys.stderr)
        if stderr_tail:
            print(f"  {stderr_tail}", file=sys.stderr)
    raise ClipError(f"yt-dlp could not download section {window}")


def _collect_output(out_base: Path) -> Path | None:
    """Return the finished media file for this output template, if any."""
    candidates = [p for p in out_base.parent.glob(f"{out_base.name}.*") if p.is_file()]
    media = [p for p in candidates if p.suffix.lower() in (".mp4", ".mkv", ".webm", ".m4a", ".mov")]
    if not media:
        return None
    best = max(media, key=lambda p: (p.suffix.lower() == ".mp4", p.stat().st_size))
    if best.suffix.lower() != ".mp4":
        mp4 = out_base.with_suffix(".mp4")
        remux = _run(["ffmpeg", "-y", "-i", str(best), "-c", "copy", str(mp4)])
        if remux.returncode != 0 or not mp4.exists():
            return None
        best.unlink(missing_ok=True)
        best = mp4
    return best


def _cut_local_file(url: str, start: float, end: float, out: Path, aspect: str) -> Path:
    """Local-file path: ffmpeg cuts the file directly, no network needed."""
    duration = end - start
    cmd = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
           "-ss", f"{start:.3f}", "-t", f"{duration:.3f}", "-i", url]
    if aspect == "9:16":
        cmd += ["-vf", PORTRAIT_CROP, "-c:v", "libx264", "-crf", "18",
                "-preset", "fast", "-c:a", "copy"]
    else:
        cmd += ["-c", "copy"]
    cmd.append(str(out))
    proc = _run(cmd)
    if proc.returncode != 0 or not out.exists():
        # copied audio codec may not sit in mp4; re-encode audio as a fallback
        retry = list(cmd)
        retry[-1] = str(out)
        if "-c:a" not in retry:
            retry.insert(-1, "-c:a")
            retry.insert(-1, "aac")
        proc = _run(retry)
        if proc.returncode != 0 or not out.exists():
            raise ClipError(f"ffmpeg could not cut local file: {proc.stderr[-300:]}")
    return out


def _crop_portrait(src: Path) -> Path:
    """Explicit ffmpeg re-encode to 9:16, used when the pp-args path missed."""
    target = src.with_name(src.stem + "_portrait.mp4")
    cmd = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", str(src),
           "-vf", PORTRAIT_CROP, "-c:v", "libx264", "-crf", "18",
           "-preset", "fast", "-c:a", "copy", str(target)]
    proc = _run(cmd)
    if proc.returncode != 0 or not target.exists():
        # source audio codec may not be copyable here; re-encode audio
        cmd = [c for c in cmd]
        cmd[-2] = "aac"
        proc = _run(cmd)
        if proc.returncode != 0 or not target.exists():
            raise ClipError(f"portrait crop failed: {proc.stderr[-300:]}")
    src.unlink(missing_ok=True)
    return target


def _probe(path: Path) -> dict:
    proc = _run([
        "ffprobe", "-v", "error", "-print_format", "json",
        "-show_streams", "-show_format", str(path),
    ])
    if proc.returncode != 0:
        raise ClipError(f"ffprobe failed on {path.name}: {proc.stderr[-200:]}")
    try:
        return json.loads(proc.stdout)
    except json.JSONDecodeError as exc:
        raise ClipError(f"ffprobe output unparseable for {path.name}: {exc}") from exc


def _validate(path: Path, target_duration: float, aspect: str) -> None:
    """ffprobe gate: streams, size, duration (+/- 3 s), portrait orientation."""
    data = _probe(path)
    streams = data.get("streams", [])
    fmt = data.get("format", {})
    codecs = {s.get("codec_type") for s in streams}
    if "video" not in codecs or "audio" not in codecs:
        raise ClipError(f"{path.name}: missing video or audio stream (found {sorted(codecs)})")
    if os.path.getsize(path) <= MIN_OUTPUT_BYTES:
        raise ClipError(f"{path.name}: file too small ({os.path.getsize(path)} bytes)")
    duration_raw = fmt.get("duration", "N/A")
    if duration_raw in ("N/A", None):
        raise ClipError(f"{path.name}: duration unreadable")
    duration = float(duration_raw)
    if abs(duration - target_duration) > DURATION_TOLERANCE_S:
        raise ClipError(
            f"{path.name}: duration {duration:.1f}s off target {target_duration:.1f}s"
        )
    if aspect == "9:16":
        video = next(s for s in streams if s.get("codec_type") == "video")
        if int(video.get("height", 0)) <= int(video.get("width", 0)):
            raise ClipError(f"{path.name}: not portrait ({video.get('width')}x{video.get('height')})")


def cut_clip(entry: dict, url: str, out_dir: Path, aspect: str) -> dict:
    """Cut one manifest entry end-to-end and return its result row."""
    stem = f"{int(entry['rank']):02d}-{slugify_title(entry['title'])}"
    out_base = out_dir / stem
    out_path = out_base.with_suffix(".mp4")
    target = entry["end"] - entry["start"]

    local_file = Path(url).expanduser()
    if local_file.is_file():
        result_path = _cut_local_file(url, entry["start"], entry["end"], out_path, aspect)
    else:
        result_path = _download_slice(url, entry["start"], entry["end"], out_base, aspect)

    if aspect == "9:16":
        probe = _probe(result_path)
        video = next(s for s in probe.get("streams", []) if s.get("codec_type") == "video")
        if int(video.get("height", 0)) <= int(video.get("width", 0)):
            result_path = _crop_portrait(result_path)

    _validate(result_path, target, aspect)
    return {
        "rank": entry["rank"],
        "title": entry["title"],
        "hook": entry["hook"],
        "path": str(result_path),
        "window": f"{format_timestamp(entry['start'])}-{format_timestamp(entry['end'])}",
        "duration": f"{target:.1f}s",
        "size_kb": os.path.getsize(result_path) // 1024,
    }


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Cut and ffprobe-verify MP4 clips from a YouTube URL or local file"
    )
    parser.add_argument("--url", required=True, help="YouTube URL or local video file path")
    parser.add_argument("--manifest", required=True, help="manifest JSON (see references/SCORING.md)")
    parser.add_argument("--out-dir", required=True, help="directory for the .mp4 outputs")
    parser.add_argument("--aspect", default="16:9", choices=["16:9", "9:16"],
                        help="16:9 raw frame (default) or 9:16 portrait crop")
    args = parser.parse_args()

    ensure_dependencies()
    entries = load_manifest(Path(args.manifest))
    out_dir = Path(args.out_dir).expanduser()
    out_dir.mkdir(parents=True, exist_ok=True)

    results: list[dict] = []
    failures: list[str] = []
    for entry in entries:
        print(f"cutting #{entry['rank']} {entry['title']!r} "
              f"({format_timestamp(entry['start'])}-{format_timestamp(entry['end'])}) ...")
        try:
            results.append(cut_clip(entry, args.url, out_dir, args.aspect))
            print(f"  OK -> {results[-1]['path']} ({results[-1]['size_kb']} KB)")
        except (ClipError, subprocess.TimeoutExpired) as exc:
            failures.append(f"#{entry['rank']} {entry['title']}: {exc}")
            print(f"  FAILED: {exc}", file=sys.stderr)

    if results:
        print("\n| rank | title | path | window | duration | size | hook |")
        print("|---|---|---|---|---|---|---|")
        for r in results:
            print(f"| {r['rank']} | {r['title']} | {r['path']} | {r['window']} "
                  f"| {r['duration']} | {r['size_kb']} KB | {r['hook']} |")

    if failures:
        print(f"\n{len(failures)} clip(s) failed:", file=sys.stderr)
        for line in failures:
            print(f"  {line}", file=sys.stderr)
        return 1
    print(f"\nAll {len(results)} clip(s) verified.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
