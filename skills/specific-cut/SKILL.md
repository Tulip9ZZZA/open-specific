---
name: specific-cut
description: Extract raw, high-bitrate MP4 clips from YouTube videos by finding top N viral moments or cutting specific topics/timestamps. Use whenever a user provides a YouTube URL and wants clips, highlights, shorts, or specific segments extracted without auto-captions or bloat.
---

# SpecificCut

Cut surgical MP4 clips out of a YouTube video. Two modes: **viral discovery** (top N self-contained moments) and **surgical extraction** (a named topic or explicit timestamps). The engine is deterministic Python; the only creative decision is which timestamps to cut. Every artifact travels through files under `/tmp/` — scan the transcript there, keep it out of the conversation.

`<skill_dir>` below is the directory containing this SKILL.md.

## Workflow

Run each step to its completion criterion before starting the next.

1. **Check the environment.**
   Run `python3 <skill_dir>/scripts/utils.py --check`.
   Done when: yt-dlp, ffmpeg, and ffprobe all print OK. Install any missing tool with the exact command the script prints, then re-run.

2. **Fetch the transcript.**
   Run `python3 <skill_dir>/scripts/fetch_transcript.py --url "<URL>" --out /tmp/specific_cut_transcript.txt`.
   Done when: the script prints the line count and the file exists. The file holds one `[HH:MM:SS] spoken text` line per phrase; scan it with targeted reads (`grep`, head, ranges), never load it wholesale.

3. **Pick the mode, then the cut points.**
   - Viral mode — the user asks for "top N clips" or "best moments": read `<skill_dir>/references/SCORING.md` now; the hook, arc, and share-trigger rubric lives there, not here. Select N self-contained clips of 35–95 s, each opening on a strong first line.
   - Surgical mode — "cut the part about X" or "from 10:00 to 12:00": locate the exact speaker boundaries in the transcript. For topic cuts, start 0.5 s before the first word of the passage and end 0.5 s after the final word, snapping to the surrounding `[HH:MM:SS]` marks. For explicit timestamps, honor them as given.
   Done when: every clip has a start, an end, a title, and — in viral mode — a one-clause hook stating why it works.

4. **Write the manifest.**
   Write `/tmp/specific_cut_manifest.json`. The schema and a filled example are in `references/SCORING.md`.
   Done when: the file parses as JSON, every timestamp is `HH:MM:SS`, and each `end` is greater than its `start`.

5. **Cut and verify.**
   Run `python3 <skill_dir>/scripts/cut_clips.py --url "<URL>" --manifest /tmp/specific_cut_manifest.json --out-dir ./raw_viral_clips` (add `--aspect 9:16` when the user wants Shorts/portrait).
   The engine downloads only the target slices, crops portrait on request, and ffprobe-verifies streams, size (> 200 KB), and duration (± 3 s), retrying failures.
   Done when: the script exits 0 and every manifest rank appears in its results table.

6. **Report.**
   Output one Markdown table — path · timestamps · duration · hook — and name the output directory. Point the user to `/tmp/specific_cut_transcript.txt` for the transcript; the table plus the files is the deliverable.

## Notes

- `--aspect 9:16` crops to portrait for Shorts; omit it to keep the raw 16:9 frame.
- `--url` also accepts a local video file path; the engine then cuts it directly with ffmpeg, offline.
- Transcript timestamps are subtitle times and can sit ~1–2 s from picture time; the ± 3 s verification window absorbs that drift.
- A clip that fails verification is reported as failed, never guessed: fix the timestamps and re-run step 5.
