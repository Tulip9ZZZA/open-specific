# Viral clip scoring

Read this file when selecting clips in **viral mode** ("top N clips", "best moments"), and when writing the manifest. Surgical mode honors the user's timestamps directly and scores nothing.

## The three rules

Score every candidate moment against all three; a clip that fails one rule is not a clip.

1. **Hook** — the first 3 seconds earn the click. The clip opens on the most arresting phrase of the passage: a claim, a number, a contradiction, a question. Never open mid-setup; move the start mark so the arresting line is first.
2. **Self-contained arc** — a stranger who has never seen the video understands it. The clip names its own subject, lands one complete idea, and ends on a beat, not mid-sentence. Context that lives outside the clip ("as I said earlier") disqualifies the boundary: widen or shift the window until the passage stands alone.
3. **High-share trigger** — a reason to send it to someone. Strongest first: contrarian take, specific number or price, emotional story peak, practical how-to with a payoff, a quotable line. A clip that is merely "true" or "interesting" ranks below any of these.

Rank candidates by (hook × arc × trigger), not by any single rule. Prefer 35–95 s: long enough for the arc, short enough to finish.

## Boundary craft

- Start 0.5 s before the first word; end 0.5 s after the last word, snapping to the surrounding `[HH:MM:SS]` marks.
- When two candidates overlap, keep the one with the stronger hook and drop the rest — overlapping clips read as filler.
- N means N: if only 3 moments clear all three rules, deliver 3 and say why the rest fell short.

## Manifest schema

`cut_clips.py` consumes a JSON array. One entry per clip, ranked best-first:

```json
[
  {
    "rank": 1,
    "title": "The arresting line itself, trimmed to a few words",
    "start": "00:04:12",
    "end": "00:05:31",
    "hook": "one clause naming the share trigger, e.g. 'contrarian take on hiring'"
  }
]
```

Field rules:

- `rank` — integer, 1 = strongest clip. Output filenames carry it (`01-...mp4`).
- `title` — becomes the filename slug, so keep it short and distinctive.
- `start` / `end` — `HH:MM:SS` strings, `end > start`, clip within 35–95 s.
- `hook` — optional in surgical mode, required in viral mode; it becomes the hook column of the report table.
