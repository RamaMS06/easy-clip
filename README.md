# easy-clip

Turn a long video (podcast, vlog, livestream VOD, YouTube link) into vertical shorts for TikTok, Reels and YouTube Shorts.

For each clip you get:
- a 9:16 video with:
  - a hook on screen for the first 4 s
  - word-by-word captions
  - dead air cut out
  - zoom changes on every cut
  - optional B-roll from the same video or another one
- a thumbnail
- a `metadata.md` with title, description and hashtags

It runs as a [Claude Code](https://claude.com/claude-code) skill (`.claude/skills/viral-clipper/`). The two Python scripts also work on their own.

## Setup (once)

1. Install these and make sure each runs from a terminal:
   - **Python 3**
   - **ffmpeg**
   - **yt-dlp**, only needed for YouTube links
2. Install the Python libraries:
   ```
   pip install faster-whisper Pillow
   ```
   The first transcription downloads the Whisper `small` model (~480 MB).
3. Clone the repo:
   ```
   git clone https://github.com/RamaMS06/easy-clip.git
   ```

## Use it with Claude Code

Open the `easy-clip` folder in Claude Code and ask for clips:

> make clips from https://www.youtube.com/watch?v=...

> buat klip dari video ini: C:\Users\me\Downloads\video.mp4

Claude follows `SKILL.md`:
1. Checks the video and asks before downloading anything.
2. Transcribes it locally.
3. Scores the moments and tells you how many are worth making.
4. Writes a spec.
5. Renders the clips.
6. Checks the frames.

Results land in `output/<video-name>/<clip-id>/`.

## Use the scripts directly

```
python .claude/skills/viral-clipper/scripts/transcribe.py VIDEO footage/NAME
python .claude/skills/viral-clipper/scripts/render_clip.py VIDEO footage/NAME/transcript.json specs/NAME.json output/NAME
```

You write the spec (`specs/NAME.json`) yourself. It sets:
- the time ranges for each clip
- the hook
- the title and description
- the thumbnail
- any B-roll

See `specs/trade-50.json` for a full example and `SKILL.md` for every option.

Useful flags:
- `--only ID` renders one clip.
- `--thumb-only` redoes only thumbnails.
- `--meta-only` redoes only titles and descriptions.

## Folders

| Folder | What | In git? |
|---|---|---|
| `.claude/skills/viral-clipper/` | the skill and scripts | yes |
| `specs/` | one spec per source video | yes |
| `footage/<name>/` | source video + transcript | no (too big) |
| `output/<name>/` | rendered clips | no |

## Limits

- **Thumbnails need Windows fonts** (Impact, Arial Black, Segoe UI Emoji) from `C:/Windows/Fonts`. On macOS or Linux, clips and captions render, but thumbnails fail.
- **The zoom is centred.** There is no face tracking. Set `crop_x` per clip so the speaker stays in frame.
- **Nobody can hear the audio for you.** Watch each clip once before posting.
- **A score is a ranking, not a promise of views.**

## Rights

Only clip videos you are allowed to use: your own content, a creator's clipping program, or permitted licenses. Every description gets a credit line to the original creator.
