---
name: viral-clipper
description: Turn a long video (local file or URL: podcast, interview, live-stream VOD, vlog) into vertical short clips with the best viral potential. Transcribes locally, finds and scores candidate moments, counts how many are worth making, then renders each clip (hook text, karaoke captions, dead air cut, punch-in zooms) plus an English thumbnail, title and description. Use when the user gives a video or link and wants shorts/reels/TikTok clips.
---

# viral-clipper

Long video in, ready-to-post shorts out. Keep it simple: transcribe, pick moments, render. Everything the user reads
(hook text, captions, thumbnail text, title, description) is in **English** unless the user says otherwise; talk to
the user in their language (Indonesian by default here).

Scripts live next to this file: `scripts/transcribe.py` and `scripts/render_clip.py`.
Needs `ffmpeg`, `ffprobe`, Python 3, `faster-whisper` and `Pillow` (and `yt-dlp` only for URLs).

## Step 0 - Get the footage
- **Local file:** use the path as given. No download needed.
- **Folders (the user deletes `output/` freely):** source + transcript go in `footage/<slug>/`
  (`source.mp4`, `transcript.json`), specs in `specs/<slug>.json`, renders in `output/<slug>/`. Never keep the only
  copy of a transcript or spec under `output/`.
- **URL (the user's preferred way):** say what you will download (title, channel, resolution, size) and **ask first**. Download with
  `yt-dlp -f "bv*[height<=1080]+ba/b" --merge-output-format mp4 -o "footage/<slug>/source.%(ext)s" <url>`
  (check sizes first with `yt-dlp -F <url>`; always take 1080p when it exists, never settle for 480p).
  If it fails (YouTube changes often), do not hack around it: tell the user and ask them to download the file.
- **Rights:** if the footage is not the user's own, prefer Creative Commons / permitted content, always keep the
  `source_credit` line in the description, and tell the user the clips are for testing unless they have permission.

### Source check (before transcribing) - say these plainly, then let the user decide
Learned the hard way: pure re-uploads of a big creator's vlog got ~0 views. Warn, in one short list, when:
- **No permission.** A plain cut + captions of someone else's video counts as *reused / unoriginal content* on
  YouTube and TikTok and is rarely recommended. A credit line is not permission. Better: a clipping program or a
  creator who allows clips, or add the user's own commentary/voice-over.
- **Low quality.** Source under 720p (check with `ffprobe`) looks blurry once cropped to 9:16. Look for a 1080p copy.
- **Restricted topic.** Crypto / meme coins / "I made $X" trading, drugs or alcohol, health claims, gambling:
  reach is limited, especially on new accounts.
- **Wrong channel.** The clips do not match what the user's channel already posts (language, niche).

## Step 1 - Transcribe (local, once per video)
```
python scripts/transcribe.py <video> <workdir>
```
Writes `<workdir>/transcript.json` (word timestamps) and `transcript.txt`. First run downloads the Whisper model
(`small` ~480 MB): ask before installing `faster-whisper` or downloading a model. Run in the background for long videos.
Do **not** pass `python -I` (it hides user-site packages).

## Step 2 - Analyze: how many clips are worth making
Read `transcript.txt`. Find self-contained moments of **20-45 s** (55 s at most; a story, a confession, a hot take,
a surprising fact, a tight how-to). Score each 0-100 with this rubric (your judgment, not a prediction):

### House format (from the user's own results, Dec 2026)
The one clip that grew had all of these; the ones at 0 views missed some. Apply them to every clip:
1. **Face from frame 1.** The first 3 s show the speaker talking to camera. Never open on a title card, a black
   "rules" graphic, B-roll or the speaker looking away. Check: extract a source frame at the first range start
   (`ffmpeg -ss T -i video -frames:v 1 f.jpg`) and look at it. Prefer moments where the face stays on screen
   (skip or trim stretches that are mostly B-roll).
2. **Concrete hook** = a number + something surprising or a little taboo + the result.
   Model: "A 30-DAY BREAK FROM WEED / MADE HIM MORE MONEY". Not vague ("He Really Said This...").
3. **Hook -> one point -> payoff, 20-45 s.** 0-3 s: the hook line, no greeting or intro. Then ONE point (never
   two lessons in one clip). End the moment the payoff lands (the line that answers the hook): no wind-down, no
   "subscribe", no "next step is...". Go up to ~55 s only for a real story that keeps building.
4. **YouTube title = the hook text**, same words in Title Case ("A 30-Day Weed Break Made Him More Money").
5. **Start on a complete sentence** that makes sense with zero context ("$100,000 for mentorships..." cut
   mid-sentence lost viewers). If the best line starts mid-sentence, use it as a cold open from its true start.
6. **One niche per channel.** Ask which niche the channel is (e.g. trading psychology & discipline, or
   self-transformation stories) and only pick clips inside it; list good off-niche moments as "other channel".

| Dimension | Weight | Question |
|---|---|---|
| Hook | 0.30 | Does the first 3 s create a gap (surprise, stakes, conflict, specific number)? |
| Stands alone | 0.25 | Does it make sense with zero context and have a start and an end? |
| Emotion / tension | 0.20 | Confession, conflict, struggle, humor, awe? |
| Value / quotable | 0.15 | A line worth screenshotting or sending to a friend? |
| Payoff | 0.10 | Does it land? No cliffhanger that needs the full video. |

- **>= 70** render. **60-69** mention as optional. **< 60** skip.
- Typical yield is 3-6 good clips per 10 minutes of talking; fewer for rambling or low-energy footage. Say honestly when
  the footage has only 1-2 strong moments. Never pad the count.
- Be fair to the speaker: keep the original meaning, no clips that invert what they said.
- Write `<outdir>/analysis.md`: a table (id, time range, one-line summary, scores, total, verdict) and the final
  count. A score is a ranking aid, not a promise of views.

## Step 3 - Write `spec.json`
One entry per clip you will render (default: all >= 70, max 5; ask if there are more).
```json
{
  "source_credit": "Channel name - https://link (omit if it is the user's own video)",
  "mask": ["sucks"],
  "clips": [{
    "id": "short-kebab-id",
    "title": "Same words as the hook, Title Case, <= 60 chars",
    "description": "Line 1 = the open loop. 1-2 lines of context. One question CTA.",
    "hashtags": ["#shorts", "#motivation", "#mindset"],
    "hook": "TWO LINES MAX\nEACH ~16 CHARS",
    "ranges": [[89.1, 93.6], [34.4, 71.95], [85.1, 110.95]],
    "layout": "fill",
    "crop_x": 0.5,
    "keywords": ["three", "every"],
    "thumbnail": {"time": 40, "text": "BIG HOOK\nIN 2 LINES", "circle": [0.62, 0.5, 0.15]}
  }]
}
```
- `ranges` are source seconds, played **in the order given**. Words are picked by timestamp, so rough boundaries are
  fine; cut on sentence ends. Optional **cold open**: put the most dramatic 3-5 s line first, then the story from
  its start (re-using that line later is fine).
- `hook`: on-screen for 4 s in big Impact text, the concrete formula above. Must be **true to the clip**.
  Max 2 lines. The size is fitted automatically (up to 130 px): ~16 characters per line gives the biggest text,
  24 characters drops to ~88 px, so keep lines short.
- `layout` (optional, per clip or top level): `"fill"` (default) crops landscape video to fill 9:16 so the face is
  big. `"blur"` keeps the whole frame centred over a blurred copy; use it only when two people sit far apart in a
  wide shot. `crop_x` (0-1, default 0.5) moves the crop window left/right: look at a source frame and set it to where
  the speaker's face is (0.3 = left third, 0.7 = right third).
- `cutaways` (optional): B-roll from the **same video** laid over the speaker for a moment, fading in/out (0.2 s),
  while the audio keeps going: `[{"at": <source s of the line it illustrates>, "src": <source s where the B-roll
  starts>, "dur": 2.0, "crop_x": 0.5}]`. Use 1-2 per clip, 1.5-2.5 s each, only to show what is being said
  (old photo for "I was 240 pounds", trading desk for "$10K month"). Never in the first 3 s (moved to 3 s
  automatically). Find B-roll with a 1 s contact sheet of the source. Add `"video": "footage/other.mp4"` to take
  the B-roll from **another** video of the same creator (e.g. TJR checking charts on his phone in the St Barths
  vlog) when the source is one static talking-head shot; check the shot has no cut inside `dur`. B-roll the source already has inside the
  ranges stays as it is.
- `fit` (optional): source intervals `[[a, b], ...]` shown **zoomed out** (whole 16:9 frame over a blurred copy)
  instead of cropped. Use it for every B-roll shot, screen recording, photo or text card inside the ranges: a fill
  crop cuts those off (user complaint, Dec 2026). Find them with a 1 s contact sheet or
  `ffmpeg -i video -vf "select='gt(scene,0.3)',showinfo" -f null -` (scene cut times). Cutaways are zoomed out
  too unless `"fit": false` (use that only when the subject is big and centred).
- `keywords`: 3-8 words that get bigger in the captions (numbers, "never", "every", strong nouns).
- `mask`: extra words to censor in captions (common profanity is masked automatically, e.g. f**king).
- `replace` (top level, optional): fix Whisper mistakes in captions, e.g. `{"tea": "T"}` turns "tea break" into "T break".
  Read the transcript for mis-heard names and jargon and list them here.
- `thumbnail.time`: pick a frame with a face/emotion/action (look at candidates with
  `ffmpeg -ss T -i video -frames:v 1 f.jpg` and read the image). `circle` = [x, y, radius] as fractions of the video
  frame, optional, only to point at the key subject. `text` is 2-3 short lines (max ~4 words each), not a repeat of the title.
- **Default: `"style": "native"`** (user pick, Dec 2026: the Impact + pills look was "terlalu slop"). Copied from
  the TJR clip Shorts with 1M+ views: just the footage, a screen on top and TJR's face below with no borders (or one
  face frame), ONE big red/green number in Arial Black, and a small TikTok-style caption (black text on white
  boxes, sentence case, one emoji at the end) that tells the clip's context:
  `"thumbnail": {"style": "native", "panels": [{"time": 1510, "focus": [0.47, 0.4], "zoom": 1.3},
  {"time": 1538, "focus": [0.55, 0.28], "zoom": 1.35}], "big": "+$20,000", "big_color": [40,210,90],
  "caption": "He was up $80K a minute ago 😬"}`. One frame: `"time"` + `crop_x` instead of `panels`.
  `focus` [x, y] + `zoom` punch in; `caption_style: "outline"` gives white text with a black edge; `text_y` moves the
  text block. Number and caption must be true to the clip. Everything sits inside the centred 3:4 area (TikTok/IG
  cover crop), blurred bands above and below. Check the 3:4 crop: no face cut, no face under the text, **no logos or
  brand signs** (campaign rule; zoom/crop them out). The old Impact + label-pill panels still work without `style`.
  To redo only thumbnails, add `--thumb-only` (rewrites `thumbnail.jpg` + `metadata.md`, keeps `clip.mp4`).
- **Title = hook wording in Title Case** (house format rule 4). If the hook needs a tweak to read as a title,
  change both. The curiosity rules below still apply to the hook/title wording. Never a label like "<Name> Best Clips".

  | Weak (label) | Strong (curiosity) |
  |---|---|
  | TRJ Funny Moments | He Was NOT Ready for This 💀 |
  | TRJ Playing Games | This Took an Unexpected Turn |
  | TRJ Best Clips | Nobody Expected That Reaction |
  | TRJ Stream Highlights | This Is Actually Insane |

  Patterns: "He Was Up $80,000... Then This Happened 😳", "This Is Where Most Traders Mess Up 😬",
  "One Trade Paid for This Entire Villa 😳". Max ~50 chars, Title Case, at most one emoji at the end.
  It may hold back the payoff, but must stay **true** to the clip (no event that does not happen in it).
- **Hook text and thumbnail text** follow the same curiosity style, ALL CAPS, **no emoji** (the burned-in fonts
  cannot draw them). Hook <= 2 lines; thumbnail 2 short lines (e.g. "+$80,000 / ...THEN THIS").
- **Description style:** 1-2 short lines that tease, not summarize ("Up $80K, then only $20K a few minutes
  later. Most traders panic right here 😬"), then one question CTA ending with 👇, then a disclaimer if it is
  financial/health content ("Not financial advice."). 3-5 hashtags. The credit line is added automatically.
- Everything English; no fake numbers; nothing the speaker did not say or do.

## Step 4 - Render
```
python scripts/render_clip.py <video> <workdir>/transcript.json <spec.json> <outdir> [--only <clip-id>]
```
**If the user renders themselves** (their default here: "aku yang render"), do not run this step. Give the exact
commands instead, each in its own `powershell` block, run from the project folder: the download command (Step 0)
if the source is a URL, an `ffprobe` check of duration/resolution, and one `render_clip.py` line per clip
(`--only <id>`) or one for all. You may still transcribe and write the spec yourself. After they render, look at
the frames (Step 5) when they say it is done.

Per clip it writes `<outdir>/<id>/clip.mp4`, `thumbnail.jpg`, `metadata.md`, `clip.ass`.
To change only the title/description/hashtags, edit `spec.json` and add `--meta-only`: it rewrites `metadata.md`
in a second and leaves the video and thumbnail as is.
Look: video fills the 9:16 frame (landscape is cropped around `crop_x`; `layout: "blur"` keeps the old centred look).
Streams (facecam over gameplay): `"layout": "stack", "cam": [x0, y0, x1, y1]` (facecam box as fractions of the
source frame) puts the facecam strip on top and the gameplay below, cropped around `crop_x`; the hook moves just
under the facecam. Find the box on a frame (`ffmpeg -ss T -i video -frames:v 1 f.png`). Long streams: download a
small 160p copy first to transcribe and pick moments, then fetch only the needed minutes in 1080p.
Captions: "highlight box" style (user pick, Dec 2026): up to 3 white Arial Black words, a green rounded box pops behind
the word being spoken, keywords yellow; long lines shrink to fit. Hook text top (no circles/arrows needed for
talking heads), pauses over 0.3 s removed, a 10% punch-in
on every other cut.

## Step 5 - QA before telling the user it is done
1. `ffprobe` duration (aim 20-45 s) and size.
2. Extract 2-3 frames (start, middle, end) and **look at them**: frame 1 is the speaker's face, hook fits (2 lines), captions readable and not cut,
   no subject chopped by the zoom or the fill crop (face inside the frame; else adjust `crop_x`), thumbnail text legible.
3. Say what you could **not** check (you cannot hear the audio: join clicks, filler left in).
4. Deliver the files and the metadata. Offer to post-process, never post anything on the user's behalf.

## Gotchas (already handled in the scripts)
- New ffmpeg removed `-filter_complex_script` -> uses `-/filter_complex` (falls back automatically).
- Mixed SAR between zoomed and unzoomed cuts breaks `concat` -> every cut is forced to `setsar=1,fps=<source>`.
- `faster-whisper` can fail with a PyAV version error -> audio is decoded by ffmpeg instead.
- Windows: use Git Bash or PowerShell with plain `python`; avoid `python -I`.
- Honest limits: no face tracking (zoom is centre-based), no audio-based emphasis, no guarantee of virality.
