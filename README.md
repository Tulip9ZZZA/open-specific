<p align="center">
  <img src="./assets/logo.svg" alt="SpecificCut — Surgical YouTube Clip Extraction for AI Agents" width="800" />
</p>

# SpecificCut

**SpecificCut cuts surgical, high-bitrate MP4 clips out of YouTube videos, with your AI agent burning almost zero tokens doing it.** Unlike opinionated auto-editors like OpenShorts that burn in captions and force crops, SpecificCut extracts raw, high-bitrate .mp4 segments using deterministic Python scripts so your agent burns almost zero tokens.

<p align="center">
  <a href="./LICENSE"><img alt="License: MIT" src="https://img.shields.io/badge/license-MIT-black.svg"></a>
  <img alt="Python 3.9+" src="https://img.shields.io/badge/python-3.9%2B-black.svg">
  <img alt="Harnesses" src="https://img.shields.io/badge/Claude%20Code%20%7C%20Cursor%20%7C%20Antigravity%20%7C%20OpenCode%20%7C%20Codex-ready-black.svg">
  <img alt="Powered by yt-dlp and ffmpeg" src="https://img.shields.io/badge/yt--dlp%20%2B%20ffmpeg-keyframe--accurate-black.svg">
</p>

```bash
npx skills add <your-github-username>/specific-cut
```

<!-- Replace <your-github-username> above with the account you publish this repo under. -->

<details>
<summary>Table of contents</summary>

- [Why SpecificCut](#why-specificcut)
- [When to reach for it](#when-to-reach-for-it)
- [SpecificCut vs. the alternatives](#specificcut-vs-the-alternatives)
- [30-second install](#30-second-install)
- [How it works](#how-it-works)
- [The manifest contract](#the-manifest-contract)
- [Repository map](#repository-map)
- [Verification gates](#verification-gates)
- [Troubleshooting](#troubleshooting)
- [Roadmap](#roadmap)
- [Contributing](#contributing)
- [License](#license)
- [Acknowledgements](#acknowledgements)

</details>

## Why SpecificCut

Give your agent a YouTube URL and it does one of two jobs. In **viral discovery mode** it reads a token-compressed transcript, scores every candidate moment against a three-rule rubric, and returns the top N self-contained clips. In **surgical mode** it finds the exact boundaries of "the part about X" — or honors timestamps you dictate — and cuts them out. Both jobs end the same way: ffprobe-verified, keyframe-accurate `.mp4` files on disk and a one-table report in chat.

The defining constraint is token discipline. Every artifact travels through files under `/tmp/`: the transcript is compressed to `[HH:MM:SS] text` lines (roughly 70% smaller than the raw VTT), the cut plan is a tiny `manifest.json`, and the agent relays only the result table. The heavy lifting — subtitle fetching, rolling-duplicate stripping, keyframe-accurate slicing, portrait cropping, output validation — runs in standard-library Python that behaves identically on every run. The agent makes exactly one creative decision: which timestamps to cut.

## When to reach for it

Load the skill and type any of these in your agent:

| You type | Mode | What you get |
| --- | --- | --- |
| "Pull the top 5 clips from \<URL\>" | Viral discovery | 5 ranked 35–95 s clips with hooks |
| "Best moments of this podcast: \<URL\>" | Viral discovery | Ranked highlights, strongest first |
| "Cut the part about pricing from \<URL\>" | Surgical topic | One clip, boundaries snapped to the speech |
| "From 10:00 to 12:00 of \<URL\>, make it a Short" | Surgical + `--aspect 9:16` | Portrait crop, ready for Shorts |

## SpecificCut vs. the alternatives

| | SpecificCut | OpenShorts | Manual yt-dlp |
| --- | --- | --- | --- |
| Output | Raw high-bitrate `.mp4` | Re-encoded short with burned-in captions | `.mp4` if you write the flags yourself |
| Captions | None (clean footage) | Burned in, opinionated styling | None |
| Crop | Optional `9:16`, even-safe | Forced crop | Manual `-vf` filter math |
| Tokens per job | Transcript lines + a tiny manifest | Varies by harness | Full transcript in chat, usually |
| Cut accuracy | Keyframe-forced, ffprobe-verified ± 3 s | Internal | Only with `--force-keyframes-at-cuts` |
| Determinism | Same input, same commands, every run | Model-dependent | Depends on you remembering every flag |
| Dependencies | yt-dlp, ffmpeg, Python 3.9+ | Node toolchain | yt-dlp, ffmpeg |

## 30-second install

Prerequisites: **Python 3.9+**, **yt-dlp**, and **ffmpeg** (ffprobe ships with it).

```bash
pip install yt-dlp
sudo apt install ffmpeg      # macOS: brew install ffmpeg · Windows: winget install Gyan.FFmpeg

# one command, every harness:
git clone https://github.com/<your-github-username>/specific-cut
cd specific-cut && ./scripts/install.sh          # or: npx skills add <your-github-username>/specific-cut
```

`install.sh` links the skill into `~/.claude/skills` (Claude Code), `~/.cursor/skills` (Cursor), `~/.gemini/antigravity/skills` (Antigravity), `~/.agents/skills` (OpenCode), and `~/.codex/skills` (Codex CLI). Target one harness with `--claude`, `--cursor`, `--antigravity`, `--opencode`, or `--codex`. Restart your agent afterward so it re-scans its skill directory.

Then, in any connected agent:

```text
> Pull the top 3 clips from https://www.youtube.com/watch?v=dQw4w9WgXcQ
> Cut the part about the launch window from 12:40 to 14:10, make it a Short
```

## How it works

Three deterministic scripts carry the whole engine; the agent only writes a manifest between them.

| Script | Job |
| --- | --- |
| [`fetch_transcript.py`](./skills/specific-cut/scripts/fetch_transcript.py) | yt-dlp downloads English subs into a temp dir, the parser strips tags/entities and rolling duplicates, and one `[HH:MM:SS] text` line per phrase lands in the output file (~70% smaller than raw VTT). Falls back to the Android player client when YouTube rate-limits the default one. |
| [`cut_clips.py`](./skills/specific-cut/scripts/cut_clips.py) | yt-dlp downloads **only** the manifest slices (`--download-sections` + `--force-keyframes-at-cuts`), crops `9:16` when asked, and ffprobe-verifies every file: video+audio streams, > 200 KB, duration within ± 3 s, retrying with the ffmpeg downloader. Accepts a local file path for fully offline cuts. |
| [`utils.py`](./skills/specific-cut/scripts/utils.py) | `--check` gates the environment (yt-dlp, ffmpeg, ffprobe) with exact per-OS install commands, plus timestamp math and slug helpers shared by the other two. |

The skill instructions that drive them live in [`skills/specific-cut/SKILL.md`](./skills/specific-cut/SKILL.md) — lean, imperative, with the viral-moment rubric lazy-loaded from [`references/SCORING.md`](./skills/specific-cut/references/SCORING.md) only when the agent is actually picking clips.

## The manifest contract

The agent's entire output for a job is one JSON array — the schema, field rules, and a filled example are in [`references/SCORING.md`](./skills/specific-cut/references/SCORING.md#manifest-schema):

```json
[
  { "rank": 1, "title": "the arresting line", "start": "00:04:12", "end": "00:05:31", "hook": "why it earns a share" }
]
```

Filenames come out as `<rank>-<slug>.mp4` (e.g. `01-the-arresting-line.mp4`) in your `--out-dir`.

## Repository map

```text
specific-cut/
├── .claude-plugin/plugin.json     # Claude Code plugin manifest
├── assets/logo.svg                # this repo's vector banner
├── skills/specific-cut/
│   ├── SKILL.md                   # lean agent instructions (< 120 lines)
│   ├── agents/openai.yaml         # Codex / OpenAI harness metadata
│   ├── references/SCORING.md      # lazy-loaded viral rubric + manifest schema
│   └── scripts/                   # utils.py · fetch_transcript.py · cut_clips.py
├── scripts/
│   ├── check-frontmatter.py       # CI lint for SKILL.md frontmatter
│   └── install.sh                 # symlink installer for all five harnesses
├── LICENSE                        # MIT
└── README.md
```

## Verification gates

Every gate exits 0 on a healthy checkout; run them after any change.

```bash
python3 -m py_compile skills/specific-cut/scripts/*.py     # engine compiles
python3 skills/specific-cut/scripts/utils.py --check       # deps present
python3 scripts/check-frontmatter.py                       # SKILL.md valid
bash -n scripts/install.sh && ./scripts/install.sh --help  # installer sound
python3 -c "import xml.etree.ElementTree as ET; ET.parse('assets/logo.svg')"  # logo parses
```

## Troubleshooting

- **`utils.py --check` fails** — install the tool with the exact command the script prints for your OS, then re-run.
- **"no English subtitles"** — the video has captions disabled or region-locked; the script already tried the default and Android clients. Surgical mode can still cut it if you supply explicit timestamps via the manifest.
- **Rate-limit errors in yt-dlp** — the transcript fetcher retries automatically with `youtube:player_client=android`; persistent throttling usually clears on retry or from a different network.
- **A clip fails duration verification** — keyframe drift beyond ± 3 s; widen the window by a second or two in the manifest and re-run `cut_clips.py`.

## Roadmap

- Batch playlists: one manifest per video from a single `--url` pointing at a playlist.
- Whisper fallback: transcript generation for caption-less videos.
- Optional burned-in caption pass for teams that want OpenShorts-style output behind a flag.

## Contributing

PRs are welcome. Keep `SKILL.md` under 120 lines, push detail into `references/`, and make every behavioral change pass the [verification gates](#verification-gates) — including a real end-to-end cut.

## License

[MIT](./LICENSE) — © 2026 SpecificCut Contributors.

## Acknowledgements

- [Matt Pocock's skills](https://github.com/mattpocock/skills) — the writing-for-agents, SKILL-MECHANICS, and perfect-docs architecture this repo is engineered against.
- OpenShorts — the opinionated auto-editor (burned-in captions, forced crops) that motivated the raw, surgical alternative.
- [yt-dlp](https://github.com/yt-dlp/yt-dlp) and [ffmpeg](https://ffmpeg.org) — the deterministic engine underneath everything.
- [Best-README-Template](https://github.com/othneildrew/Best-README-Template) — the README skeleton this page grew from.
