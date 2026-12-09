#!/usr/bin/env python3
"""Render vertical short clips (9:16) from a long video using a spec file.

Usage:  python render_clip.py VIDEO TRANSCRIPT_JSON SPEC_JSON OUTDIR [--only CLIP_ID]

For every clip in SPEC_JSON["clips"] it writes OUTDIR/<id>/:
    clip.mp4         1080x1920 (landscape is cropped to fill unless layout "blur"), hook text (first 4s), karaoke captions, dead air removed, punch-in zooms
    thumbnail.jpg    1080x1920 cover with big hook text (+ optional circle highlight)
    metadata.md      title, description, hashtags, source credit
    clip.ass         caption file (kept for hand tweaks)

Spec format: see SKILL.md. Requires ffmpeg/ffprobe on PATH and Pillow (for the thumbnail).
"""
import argparse, json, re, subprocess, sys, tempfile
from pathlib import Path

HOOK_SECONDS = 4.0
MAX_SPAN = 3.5        # force a cut (punch-in toggle) at least this often
GAP = 0.30            # speech pauses longer than this are cut out
ZOOMS = (1.0, 1.15, 1.07)   # wide -> close-up -> medium, cycled per cut so one camera feels like three
ZOOM_Y = 0.35               # zoom anchor from the top (keeps the head in frame instead of cutting the hair)
DEFAULT_MASK = {"fuck", "fucking", "fucked", "fucker", "motherfucker", "shit", "shitty", "bullshit",
                "bitch", "asshole", "dick", "pussy", "cunt"}


def run(cmd, **kw):
    return subprocess.run(cmd, capture_output=True, text=True, **kw)


def probe(video):
    r = run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
             "stream=width,height,r_frame_rate", "-of", "json", video])
    s = json.loads(r.stdout)["streams"][0]
    return int(s["width"]), int(s["height"]), s.get("r_frame_rate", "30/1")


def mask_word(token, mask, repl=None):
    m = re.match(r"^(\W*)(\w[\w']*)(\W*)$", token.strip())
    if not m:
        return token.strip()
    pre, core, post = m.groups()
    if repl and core.lower() in repl:          # fix a known transcription error, e.g. "tea" -> "T"
        return pre + repl[core.lower()] + post
    if core.lower() in mask and len(core) > 3:
        core = core[0] + "**" + core[3:]
    return pre + core + post


def ts(x):
    x = max(0.0, x)
    return f"{int(x // 3600)}:{int(x % 3600 // 60):02d}:{x % 60:05.2f}"


def collect_words(transcript, ranges):
    allw = [w for s in transcript["segments"] for w in s["words"]]
    words = []
    for ri, (a, b) in enumerate(ranges):
        for w in allw:
            mid = (w["s"] + w["e"]) / 2
            if a <= mid <= b:
                # Whisper splits "$80,000" into "$80" + ",000" (no leading space): glue those back together
                if words and not w["w"].startswith(" ") and words[-1]["r"] == ri:
                    words[-1] = {**words[-1], "w": words[-1]["w"] + w["w"], "e": w["e"]}
                else:
                    words.append({**w, "r": ri})
    if not words:
        sys.exit(f"No words found inside ranges {ranges}")
    return words


def build_spans(words):
    """Group words into spans. Cut dead air (> GAP) and force a cut every MAX_SPAN for the zoom rhythm."""
    groups, cur = [], [0]
    for i in range(1, len(words)):
        p, w = words[i - 1], words[i]
        if w["r"] != p["r"] or (w["s"] - p["e"]) > GAP or (w["e"] - words[cur[0]]["s"]) > MAX_SPAN:
            groups.append(cur)
            cur = []
        cur.append(i)
    groups.append(cur)

    spans = []
    for gi, g in enumerate(groups):
        first, last = words[g[0]], words[g[-1]]
        a, b = first["s"] - 0.08, last["e"] + 0.12
        if gi > 0:
            pl = words[groups[gi - 1][-1]]
            if pl["r"] == first["r"]:
                gap = first["s"] - pl["e"]
                if gap <= GAP:                      # forced cut inside continuous speech: stay contiguous
                    mid = (first["s"] + pl["e"]) / 2
                    spans[-1]["b"] = mid
                    a = mid
                else:
                    a = max(a, spans[-1]["b"])
        spans.append({"a": a, "b": b, "idx": g})

    off = 0.0
    for k, sp in enumerate(spans):
        sp["off"] = off
        sp["zoom"] = ZOOMS[k % len(ZOOMS)]
        off += sp["b"] - sp["a"]
        for i in sp["idx"]:
            w = words[i]
            w["os"] = sp["off"] + (w["s"] - sp["a"])
            w["oe"] = sp["off"] + (w["e"] - sp["a"])
    return spans, off


HOOK_MAX, HOOK_MIN, HOOK_WIDTH = 130, 64, 980   # hook font size range (ASS px at 1080 wide) and max line width
# Captions: "highlight box" style. White Arial Black words, a green box pops behind the word being spoken,
# keywords in yellow. Sizes are ASS px on the 1080x1920 canvas.
CAP_FONT, CAP_FILE, CAP_SIZE, CAP_WIDTH, CAP_Y = "Arial Black", "ariblk.ttf", 124, 960, 1380
BOX_COLOR, KEY_COLOR, WHITE = "&H0022C55E&", "&H0000E5FF&", "&H00FFFFFF&"   # ASS colours are BGR
BOX_PAD, BOX_RADIUS = 18, 16
FONT_DIRS = ("C:/Windows/Fonts", "/usr/share/fonts/truetype/msttcorefonts", "/Library/Fonts",
             "/System/Library/Fonts/Supplemental")


def ass_font(filename, size):
    """A PIL font that measures text the way libass draws it: ASS Fontsize is ascent+descent, not the em."""
    try:
        from PIL import ImageFont
    except ImportError:
        return None
    for d in FONT_DIRS:
        for name in (filename, filename.capitalize(), filename.title()):
            p = Path(d) / name
            if p.exists():
                a, dsc = ImageFont.truetype(str(p), 1000).getmetrics()
                return ImageFont.truetype(str(p), max(1, round(size * 1000 / (a + dsc))))
    return None


def text_width(text, filename, size, em_per_char=0.55):
    f = ass_font(filename, size)
    return f.getlength(text) if f else len(text) * em_per_char * size     # rough fallback without Pillow/font


def hook_font_size(hook):
    """Largest Impact size (up to HOOK_MAX) at which every hook line fits HOOK_WIDTH px."""
    lines = [l for l in hook.upper().replace("\r", "").split("\n") if l.strip()]
    if not lines:
        return HOOK_MAX
    for size in range(HOOK_MAX, HOOK_MIN - 1, -2):
        if max(text_width(l, "impact.ttf", size, 0.42) for l in lines) <= HOOK_WIDTH:
            return size
    return HOOK_MIN


def rounded_box(w, h, r):
    """ASS vector drawing of a w x h rectangle with rounded corners."""
    r = min(r, w / 2, h / 2)
    return (f"m {r:.0f} 0 l {w - r:.0f} 0 b {w:.0f} 0 {w:.0f} 0 {w:.0f} {r:.0f} l {w:.0f} {h - r:.0f} "
            f"b {w:.0f} {h:.0f} {w:.0f} {h:.0f} {w - r:.0f} {h:.0f} l {r:.0f} {h:.0f} b 0 {h:.0f} 0 {h:.0f} 0 {h - r:.0f} "
            f"l 0 {r:.0f} b 0 0 0 0 {r:.0f} 0")


def build_ass(words, hook, keywords, mask, repl=None):
    hook_size = hook_font_size(hook or "")
    kw = {re.sub(r"\W", "", k.upper()) for k in keywords}
    caps, cur = [], []
    for w in words:
        if cur and cur[-1]["r"] != w["r"]:
            caps.append(cur)
            cur = []
        cur.append(w)
        if len(cur) >= 3 or re.search(r"[.?!,]$", w["w"].strip()):
            caps.append(cur)
            cur = []
    if cur:
        caps.append(cur)

    out = [f"""[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 2

[V4+ Styles]
Format: Name,Fontname,Fontsize,PrimaryColour,SecondaryColour,OutlineColour,BackColour,Bold,Italic,Underline,StrikeOut,ScaleX,ScaleY,Spacing,Angle,BorderStyle,Outline,Shadow,Alignment,MarginL,MarginR,MarginV,Encoding
Style: Cap,{CAP_FONT},{CAP_SIZE},&H00FFFFFF,&H00FFFFFF,&H00000000,&H96000000,0,0,0,0,100,100,0,0,1,8,4,5,0,0,0,1
Style: Box,Arial,20,&H0022C55E,&H0022C55E,&H00000000,&H00000000,0,0,0,0,100,100,0,0,1,0,0,5,0,0,0,1
Style: Hook,Impact,{hook_size},&H0000E5FF,&H000000FF,&H00000000,&H64000000,0,0,0,0,100,100,0,0,1,9,3,8,40,40,110,1

[Events]
Format: Layer,Start,End,Style,Name,MarginL,MarginR,MarginV,Effect,Text
"""]
    if hook:
        h = hook.replace("\r", "").replace("\n", "\\N").upper()
        out.append(f"Dialogue: 2,{ts(0)},{ts(HOOK_SECONDS)},Hook,,0,0,0,,"
                   f"{{\\fscx85\\fscy85\\t(0,120,\\fscx100\\fscy100)}}{h}")
    for ci, g in enumerate(caps):
        start = g[0]["os"]
        end = caps[ci + 1][0]["os"] if ci + 1 < len(caps) else g[-1]["oe"]
        end = min(end, g[-1]["oe"] + 0.35)
        toks = [mask_word(w["w"], mask, repl).upper() for w in g]
        size = CAP_SIZE
        width = text_width(" ".join(toks), CAP_FILE, size)
        if width > CAP_WIDTH:                                 # long words: shrink this line to fit
            size = int(size * CAP_WIDTH / width)
            width = text_width(" ".join(toks), CAP_FILE, size)
        left = 540 - width / 2
        for j, w in enumerate(g):
            s = start if j == 0 else w["os"]
            e = g[j + 1]["os"] if j + 1 < len(g) else end
            if e <= s:
                continue
            x0 = left + (text_width(" ".join(toks[:j]) + " ", CAP_FILE, size) if j else 0)
            ww = text_width(toks[j], CAP_FILE, size)
            bw, bh = ww + 2 * BOX_PAD, size + BOX_PAD
            out.append(f"Dialogue: 0,{ts(s)},{ts(e)},Box,,0,0,0,,"
                       f"{{\\an5\\pos({x0 + ww / 2:.0f},{CAP_Y})\\bord0\\shad0\\1c{BOX_COLOR}"
                       f"\\fscx80\\fscy80\\t(0,70,\\fscx100\\fscy100)\\p1}}{rounded_box(bw, bh, BOX_RADIUS)}{{\\p0}}")
            parts = []
            for k, t in enumerate(toks):
                col = WHITE if (k == j or re.sub(r"\W", "", t) not in kw) else KEY_COLOR
                parts.append(f"{{\\c{col}}}{t}")
            out.append(f"Dialogue: 1,{ts(s)},{ts(e)},Cap,,0,0,0,,"
                       f"{{\\an5\\pos(540,{CAP_Y})\\fs{size}}}" + " ".join(parts))
    return "\n".join(out) + "\n"


CUT_FADE = 0.2      # fade in/out of a B-roll cutaway, seconds
MIN_CUT_AT = 3.0    # never cover the speaker's face in the first 3 s (house format)


def src_to_out(spans, t):
    """Map a source time inside the clip's speech to its time in the rendered clip (None if it was cut)."""
    for sp in spans:
        if sp["a"] <= t <= sp["b"]:
            return sp["off"] + (t - sp["a"])
    return None


def plan_cutaways(cutaways, spans, total, clip_id):
    """Turn spec cutaways ({at, src, dur, crop_x}) into clip-time overlays, dropping ones that cannot fit."""
    plan = []
    for c in cutaways or []:
        at = src_to_out(spans, float(c["at"]))
        if at is None:
            print(f"[{clip_id}] cutaway at {c['at']}s skipped: that moment is not in the clip", flush=True)
            continue
        if at < MIN_CUT_AT:
            print(f"[{clip_id}] cutaway at {c['at']}s moved to {MIN_CUT_AT}s: keep the face in the first 3 s", flush=True)
            at = MIN_CUT_AT
        dur = min(float(c.get("dur", 2.0)), total - at - 0.1)
        if dur < 0.6:
            print(f"[{clip_id}] cutaway at {c['at']}s skipped: too close to the end", flush=True)
            continue
        video = c.get("video")      # optional: B-roll from another file instead of the clip's own video
        if video and not Path(video).exists():
            print(f"[{clip_id}] cutaway at {c['at']}s skipped: {video} not found", flush=True)
            continue
        plan.append({"at": at, "dur": dur, "src": float(c["src"]), "x": float(c.get("crop_x", 0.5)),
                     "fit": bool(c.get("fit", True)), "video": str(Path(video).resolve()) if video else None})
    return plan


def split_spans(spans, fits):
    """Video segments: the speech spans, split where a `fit` (zoom-out) source interval starts or ends."""
    segs = []
    for sp in spans:
        a, b = sp["a"], sp["b"]
        marks = sorted({t for f in fits for t in f if min(t - a, b - t) >= 0.1})   # ignore splits < 0.1 s
        edges = [a] + marks + [b]
        for x, y in zip(edges, edges[1:]):
            mid = (x + y) / 2
            segs.append({"a": x, "b": y, "zoom": sp["zoom"], "fit": any(f0 <= mid <= f1 for f0, f1 in fits)})
    return segs


def frame_916(src, out, fit, crop_x, tag, stack=None):
    """Filter lines turning stream [src] into a 1080x1920 [out]: crop to fill, or fit (whole frame over blur),
    or stack (streamer layout: the facecam box on top, the gameplay below cropped around crop_x)."""
    if stack:
        (x0, y0, x1, y1), ch = stack
        return [f"[{src}]split[x{tag}][y{tag}]",
                f"[x{tag}]crop=iw*{x1 - x0:.4f}:ih*{y1 - y0:.4f}:iw*{x0:.4f}:ih*{y0:.4f},"
                f"scale=1080:{ch},setsar=1[cam{tag}]",
                f"[y{tag}]scale=-2:{1920 - ch},crop=1080:{1920 - ch}:(iw-1080)*{crop_x:.3f}:0,setsar=1[game{tag}]",
                f"[cam{tag}][game{tag}]vstack,setsar=1[{out}]"]
    if not fit:
        return [f"[{src}]scale=1080:1920:force_original_aspect_ratio=increase,"
                f"crop=1080:1920:(iw-1080)*{crop_x:.3f}:(ih-1920)/2,setsar=1[{out}]"]
    return [f"[{src}]split[x{tag}][y{tag}]",
            f"[x{tag}]scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,"
            f"boxblur=30:5,eq=brightness=-0.12[bg{tag}]",
            f"[y{tag}]scale=1080:-2[fg{tag}]",
            f"[bg{tag}][fg{tag}]overlay=(W-w)/2:(H-h)/2-80,setsar=1[{out}]"]


def stack_geometry(cam, W, H):
    """cam = [x0, y0, x1, y1] fractions of the source frame -> (box, height of the cam strip on the 1080 canvas)"""
    x0, y0, x1, y1 = [float(v) for v in cam]
    ch = round(1080 * ((y1 - y0) * H) / ((x1 - x0) * W) / 2) * 2
    return (x0, y0, x1, y1), max(400, min(ch, 800))


def extra_inputs(cuts):
    """Other video files used by cutaways, in input order (input 0 is the clip's own video)."""
    return list(dict.fromkeys(c["video"] for c in cuts if c.get("video")))


def build_filter(spans, W, H, fps, layout="fill", crop_x=0.5, cuts=(), fits=(), cam=None):
    stack = stack_geometry(cam, W, H) if layout == "stack" else None
    vertical = H > W * 1.2
    f = []
    segs = split_spans(spans, [] if vertical else fits)
    for i, sg in enumerate(segs):
        fit = not vertical and (sg["fit"] or layout == "blur")
        z = ""
        if sg["zoom"] > 1.0 and not fit:
            zw, zh = int(W / sg["zoom"] / 2) * 2, int(H / sg["zoom"] / 2) * 2
            zx = crop_x if layout == "fill" and not vertical else 0.5
            z = f",crop={zw}:{zh}:(iw-{zw})*{zx:.3f}:(ih-{zh})*{ZOOM_Y},scale={W}:{H}"
        f.append(f"[0:v]trim=start={sg['a']:.3f}:end={sg['b']:.3f},setpts=PTS-STARTPTS{z},setsar=1,fps={fps}[r{i}]")
        f += frame_916(f"r{i}", f"v{i}", fit and not stack, crop_x, f"s{i}", stack)
    for i, sp in enumerate(spans):
        a, b = sp["a"], sp["b"]
        d = b - a
        f.append(f"[0:a]atrim=start={a:.3f}:end={b:.3f},asetpts=PTS-STARTPTS,"
                 f"afade=t=in:d=0.02,afade=t=out:st={max(0, d - 0.02):.3f}:d=0.02[a{i}]")
    f.append("".join(f"[v{i}]" for i in range(len(segs))) + f"concat=n={len(segs)}:v=1:a=0[base]")
    f.append("".join(f"[a{i}]" for i in range(len(spans))) + f"concat=n={len(spans)}:v=0:a=1[ca]")
    prev = "base"
    extra = extra_inputs(cuts)
    for k, c in enumerate(cuts):     # B-roll (same video or another file), fading in and out over the speaker
        at, dur, src = c["at"], c["dur"], c["src"]
        inp = 1 + extra.index(c["video"]) if c.get("video") else 0
        f.append(f"[{inp}:v]trim=start={src:.3f}:end={src + dur:.3f},setpts=PTS-STARTPTS+{at:.3f}/TB,"
                 f"setsar=1,fps={fps}[cr{k}]")
        f += frame_916(f"cr{k}", f"cf{k}", c["fit"] and not vertical, c["x"], f"c{k}")
        f.append(f"[cf{k}]format=yuva420p,fade=t=in:st={at:.3f}:d={CUT_FADE}:alpha=1,"
                 f"fade=t=out:st={at + dur - CUT_FADE:.3f}:d={CUT_FADE}:alpha=1[c{k}]")
        f.append(f"[{prev}][c{k}]overlay=eof_action=pass:enable='between(t,{at:.3f},{at + dur:.3f})'[o{k}]")
        prev = f"o{k}"
    f.append(f"[{prev}]subtitles=clip.ass[vout]")
    return ";\n".join(f)


def render(video, clipdir, spans, W, H, fps, layout="fill", crop_x=0.5, cuts=(), fits=(), cam=None):
    (clipdir / "filter.txt").write_text(build_filter(spans, W, H, fps, layout, crop_x, cuts, fits, cam),
                                        encoding="utf-8")
    base = ["ffmpeg", "-v", "error", "-y", "-i", str(Path(video).resolve())]
    for v in extra_inputs(cuts):
        base += ["-i", v]
    tail = ["-map", "[vout]", "-map", "[ca]", "-c:v", "libx264", "-preset", "medium", "-crf", "20",
            "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", "clip.mp4"]
    r = run(base + ["-/filter_complex", "filter.txt"] + tail, cwd=clipdir)
    if r.returncode != 0 and "Unrecognized option" in r.stderr:      # older ffmpeg
        r = run(base + ["-filter_complex_script", "filter.txt"] + tail, cwd=clipdir)
    if r.returncode != 0:
        sys.exit("ffmpeg failed:\n" + r.stderr[-2000:])
    (clipdir / "filter.txt").unlink(missing_ok=True)


def grab_frame(video, t):
    from PIL import Image
    with tempfile.TemporaryDirectory() as td:
        png = Path(td) / "f.png"
        r = run(["ffmpeg", "-v", "error", "-y", "-ss", f"{float(t):.2f}", "-i",
                 str(Path(video).resolve()), "-frames:v", "1", str(png)])
        if r.returncode != 0 or not png.exists():
            sys.exit("could not extract thumbnail frame: " + r.stderr[-500:])
        return Image.open(png).convert("RGB")


PANEL_COLORS = [(230, 40, 40), (34, 197, 94), (255, 229, 0)]   # label pills: red, green, yellow
SAFE_Y = 270    # thumbnail margin top/bottom so a centred 3:4 cover crop (TikTok, IG grid) keeps every label


def draw_pill(d, font_path, text, x, y, fill, anchor_bottom=False):
    from PIL import ImageFont
    font = ImageFont.truetype(font_path, 96)
    tw = d.textlength(text, font=font)
    w, h = tw + 64, 124
    if anchor_bottom:
        y -= h
    d.rounded_rectangle([x, y, x + w, y + h], radius=26, fill=fill, outline=(0, 0, 0), width=6)
    d.text((x + 32, y + 8), text, font=font, fill=(255, 255, 255), stroke_width=5, stroke_fill=(0, 0, 0))


EMOJI_FONT = "C:/Windows/Fonts/seguiemj.ttf"


def _is_emoji(ch):
    o = ord(ch)
    return o >= 0x2190 and not (0x2190 <= o <= 0x21FF and ch in "\u2190\u2192")  # arrows stay text


def _runs(text):
    """split text into (is_emoji, chunk) runs; variation selectors / ZWJ stick to the emoji run"""
    out = []
    for ch in text:
        e = _is_emoji(ch) or bool(out and out[-1][0] and ord(ch) in (0xFE0F, 0x200D))
        if out and out[-1][0] == e:
            out[-1] = (e, out[-1][1] + ch)
        else:
            out.append((e, ch))
    return out


def _run_width(d, text, font, efont):
    return sum(d.textlength(t, font=efont if e else font) for e, t in _runs(text))


def _draw_runs(canvas, d, x, y, text, font, efont, fill, stroke=0, stroke_fill=None):
    for e, t in _runs(text):
        if e:
            d.text((x, y + font.size * 0.08), t, font=efont, embedded_color=True)
            x += d.textlength(t, font=efont)
        else:
            d.text((x, y), t, font=font, fill=fill, stroke_width=stroke, stroke_fill=stroke_fill)
            x += d.textlength(t, font=font)


def _wrap(d, text, font, efont, maxw):
    import math
    total = _run_width(d, text.replace("\n", " "), font, efont)
    if "\n" not in text and total > maxw:           # balance the lines, no one-word orphan
        maxw = total / math.ceil(total / maxw) + 90
    lines = []
    for para in text.split("\n"):
        cur = ""
        for w in para.split(" "):
            t = (cur + " " + w).strip()
            if cur and _run_width(d, t, font, efont) > maxw:
                lines.append(cur); cur = w
            else:
                cur = t
        lines.append(cur)
    return lines


def make_native_thumbnail(video, clipdir, thumb):
    """Cover in the style of the TJR clips that actually go viral: just the footage (one frame, or a screen
    on top and TJR's face below, no borders), one big red/green number, and a small TikTok-style caption in
    sentence case with an emoji. Everything sits inside the centred 3:4 area TikTok/IG keep."""
    from PIL import Image, ImageDraw, ImageFont, ImageFilter, ImageEnhance
    cw, ch = 1080, 1920
    top0 = (ch - round(cw * 4 / 3)) // 2                       # 240: the 3:4 cover crop is y 240..1680
    frames = thumb.get("panels") or [{"time": thumb["time"], "crop_x": thumb.get("crop_x", 0.5),
                                      "focus": thumb.get("focus"), "zoom": thumb.get("zoom", 1.0)}]
    imgs = [panel_image(video, pn) for pn in frames]
    canvas = ImageEnhance.Brightness(ImageOps_cover(imgs[0], cw, ch).filter(ImageFilter.GaussianBlur(30))).enhance(0.45)
    if len(frames) == 1:
        fr = frames[0]
        tile = ImageOps_cover(imgs[0], cw, ch - 2 * top0, float(fr.get("crop_x", 0.5)))
        canvas.paste(tile, (0, top0))
        seam = None
    else:
        ph = (ch - 2 * top0) // len(frames)
        for k, (img, fr) in enumerate(zip(imgs, frames)):
            canvas.paste(ImageOps_cover(img, cw, ph, float(fr.get("crop_x", 0.5))), (0, top0 + k * ph))
        seam = top0 + ph
    d = ImageDraw.Draw(canvas)

    cap = thumb.get("caption", "")
    big = thumb.get("big", "")
    cfont = ImageFont.truetype("C:/Windows/Fonts/segoeuib.ttf", 62)
    efont = ImageFont.truetype(EMOJI_FONT, 60)
    lines = _wrap(d, cap, cfont, efont, 900) if cap else []
    lh = 80
    cap_h = len(lines) * lh + 36 if lines else 0
    bfont = None
    if big:
        bs = 170
        while bs > 80:
            bfont = ImageFont.truetype("C:/Windows/Fonts/ariblk.ttf", bs)
            if d.textlength(big, font=bfont) <= 960:
                break
            bs -= 6
    big_h = round(bfont.size * 1.15) if bfont else 0
    block = big_h + (20 if big and lines else 0) + cap_h
    if "text_y" in thumb:
        y = int(thumb["text_y"])
    elif seam is not None:
        y = seam - block // 2                                   # on the seam between screen and face
    else:
        y = top0 + 90                                           # upper part of the 3:4 crop, above the face
    if bfont:
        col = tuple(thumb.get("big_color", [255, 45, 45]))
        w = d.textlength(big, font=bfont)
        d.text(((cw - w) / 2, y - bfont.size * 0.12), big, font=bfont, fill=col,
               stroke_width=10, stroke_fill=(255, 255, 255))
        y += big_h + (20 if lines else 0)
    if lines:
        style = thumb.get("caption_style", "box")
        if style == "box":                                     # boxes first, so a lower box never covers text
            for i, l in enumerate(lines):
                w = _run_width(d, l, cfont, efont)
                ly = y + 18 + i * lh
                d.rounded_rectangle([(cw - w) / 2 - 26, ly - 8, (cw + w) / 2 + 26, ly + lh - 2], radius=18,
                                    fill=(255, 255, 255))
        for i, l in enumerate(lines):
            w = _run_width(d, l, cfont, efont)
            x = (cw - w) / 2
            ly = y + 18 + i * lh
            if style == "box":                                 # TikTok "background" text: black on a white box
                _draw_runs(canvas, d, x, ly, l, cfont, efont, (0, 0, 0))
            else:                                              # TikTok outline text: white with a black edge
                _draw_runs(canvas, d, x, ly, l, cfont, efont, (255, 255, 255), 6, (0, 0, 0))
    canvas.convert("RGB").save(clipdir / "thumbnail.jpg", quality=92)


def panel_image(video, pn):
    img = grab_frame(video, pn["time"])
    z = float(pn.get("zoom") or 1.0)
    if z > 1 and pn.get("focus"):                              # punch in on the subject: [x, y] fractions
        fx, fy = pn["focus"]
        bw, bh = img.width / z, img.height / z
        bx = min(max(fx * img.width - bw / 2, 0), img.width - bw)
        by = min(max(fy * img.height - bh / 2, 0), img.height - bh)
        img = img.crop((round(bx), round(by), round(bx + bw), round(by + bh)))
    return img


def make_thumbnail(video, clipdir, thumb, W, H, layout="fill", crop_x=0.5):
    if thumb.get("style") == "native":
        return make_native_thumbnail(video, clipdir, thumb)
    from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageEnhance
    cw, ch = 1080, 1920
    font_path = "C:/Windows/Fonts/impact.ttf"
    if not Path(font_path).exists():
        font_path = "C:/Windows/Fonts/arialbd.ttf"
    panels = thumb.get("panels")
    if panels:          # story thumbnail: 2-3 frames stacked (before/after, problem/result), each with a label
        canvas = Image.new("RGB", (cw, ch))
        # panels fill only the centred 3:4 area that TikTok / IG covers keep (y 240..1680);
        # the bands above and below get a blurred copy, so nothing important is ever cropped away
        top0 = (ch - round(cw * 4 / 3)) // 2
        ph = (ch - 2 * top0) // len(panels)
        imgs = []
        for k, pn in enumerate(panels):
            img = grab_frame(video, pn["time"])
            z = float(pn.get("zoom", 1.0))
            if z > 1 and pn.get("focus"):                  # punch in on the subject: [x, y] fractions of the frame
                fx, fy = pn["focus"]
                bw, bh = img.width / z, img.height / z
                bx = min(max(fx * img.width - bw / 2, 0), img.width - bw)
                by = min(max(fy * img.height - bh / 2, 0), img.height - bh)
                img = img.crop((round(bx), round(by), round(bx + bw), round(by + bh)))
            imgs.append(img)
            tile = ImageOps_cover(img, cw, ph, float(pn.get("crop_x", 0.5)))
            canvas.paste(tile, (0, top0 + k * ph))
        for img, y in ((imgs[0], 0), (imgs[-1], ch - top0)):
            band = ImageOps_cover(img, cw, top0).filter(ImageFilter.GaussianBlur(25))
            canvas.paste(ImageEnhance.Brightness(band).enhance(0.55), (0, y))
        d = ImageDraw.Draw(canvas)
        for k in range(1, len(panels)):
            d.rectangle([0, top0 + k * ph - 7, cw, top0 + k * ph + 7], fill=(255, 255, 255))
        for k, pn in enumerate(panels):
            if pn.get("label"):
                col = tuple(pn.get("color", PANEL_COLORS[k % len(PANEL_COLORS)]))
                last = k == len(panels) - 1
                # TikTok / Instagram covers crop the 9:16 image to a centred 3:4 (y 240..1680): keep labels inside it
                y = ch - SAFE_Y if last else (SAFE_Y if k == 0 else top0 + k * ph + 40)
                draw_pill(d, font_path, pn["label"].upper(), 40, y, col, anchor_bottom=last)
        fit_box = (0, 0, cw, ph)
        default_text_y = None       # centred on the first seam
    else:
        frame = grab_frame(video, thumb["time"])
        default_text_y = SAFE_Y + 10
    if panels:
        pass
    elif H > W * 1.2 or layout == "fill":
        canvas = ImageOps_cover(frame, cw, ch, crop_x)
        s = max(cw / frame.width, ch / frame.height)      # where the video frame lands on the canvas
        fw, fh = frame.width * s, frame.height * s
        x0, y0 = -(fw - cw) * crop_x, -(fh - ch) / 2
        fit_box = (x0, y0, x0 + fw, y0 + fh)
    else:
        bg = ImageOps_cover(frame, cw, ch).filter(ImageFilter.GaussianBlur(30))
        canvas = ImageEnhance.Brightness(bg).enhance(0.8)
        fh = round(cw * frame.height / frame.width)
        fit = frame.resize((cw, fh), Image.LANCZOS)
        y0 = (ch - fh) // 2 - 80
        canvas.paste(fit, (0, y0))
        fit_box = (0, y0, cw, y0 + fh)

    d = ImageDraw.Draw(canvas)
    if thumb.get("circle") and not panels:
        cx, cy, rr = thumb["circle"]                      # fractions of the video frame
        bx0, by0, bx1, by1 = fit_box
        px, py = bx0 + cx * (bx1 - bx0), by0 + cy * (by1 - by0)
        pr = rr * (bx1 - bx0)
        d.ellipse([px - pr, py - pr, px + pr, py + pr], outline=(255, 40, 40), width=16)

    text = thumb.get("text", "").upper()
    lines = [l for l in text.split("\n") if l.strip()]
    if lines:
        size = 150
        while size > 40:
            font = ImageFont.truetype(font_path, size)
            if max(d.textlength(l, font=font) for l in lines) <= 960:
                break
            size -= 4
        line_h = size * 1.15
        if "text_y" in thumb:
            top = int(thumb["text_y"])
        elif default_text_y is None:                       # centre the text block on the first seam
            top = int(top0 + ph - line_h * len(lines) / 2)
        else:
            top = default_text_y
        for i, l in enumerate(lines):
            w = d.textlength(l, font=font)
            d.text(((cw - w) / 2, top + i * line_h), l, font=font, fill=(255, 229, 0),
                   stroke_width=max(6, size // 12), stroke_fill=(0, 0, 0))
    canvas.save(clipdir / "thumbnail.jpg", quality=92)


def ImageOps_cover(img, w, h, crop_x=0.5):
    from PIL import Image
    s = max(w / img.width, h / img.height)
    im = img.resize((round(img.width * s), round(img.height * s)), Image.LANCZOS)
    x, y = round((im.width - w) * crop_x), (im.height - h) // 2
    return im.crop((x, y, x + w, y + h))


def write_metadata(clipdir, clip, credit, dur):
    tags = " ".join(clip.get("hashtags", []))
    desc = clip.get("description", "").strip()
    if credit and credit.lower() not in desc.lower():
        desc += f"\n\nSource: {credit}"
    md = (f"# {clip['id']}\n\n**Title:** {clip.get('title', '')}\n\n**Duration:** {dur:.0f}s\n\n"
          f"**Description:**\n\n{desc}\n\n**Hashtags:** {tags}\n\n"
          f"**Files:** clip.mp4, thumbnail.jpg\n")
    (clipdir / "metadata.md").write_text(md, encoding="utf-8")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("video")
    ap.add_argument("transcript")
    ap.add_argument("spec")
    ap.add_argument("outdir")
    ap.add_argument("--only", default=None)
    ap.add_argument("--thumb-only", action="store_true",
                    help="only rewrite thumbnail.jpg (and metadata.md); keep clip.mp4 as is")
    ap.add_argument("--meta-only", action="store_true",
                    help="only rewrite metadata.md (title/description/hashtags); keep clip.mp4 and thumbnail as is")
    a = ap.parse_args()

    transcript = json.loads(Path(a.transcript).read_text(encoding="utf-8"))
    spec = json.loads(Path(a.spec).read_text(encoding="utf-8"))
    W, H, fps = probe(a.video)
    mask = DEFAULT_MASK | {m.lower() for m in spec.get("mask", [])}
    credit = spec.get("source_credit", "")
    repl = {k.lower(): v for k, v in spec.get("replace", {}).items()}
    if min(W, H) < 720:
        print(f"WARNING: source is only {W}x{H}. The clip will look blurry; find a 1080p copy if you can.",
              flush=True)

    for clip in spec["clips"]:
        if a.only and clip["id"] != a.only:
            continue
        clipdir = Path(a.outdir) / clip["id"]
        clipdir.mkdir(parents=True, exist_ok=True)
        words = collect_words(transcript, clip["ranges"])
        spans, dur = build_spans(words)
        if a.thumb_only:
            layout = clip.get("layout", spec.get("layout", "fill"))
            crop_x = min(1.0, max(0.0, float(clip.get("crop_x", spec.get("crop_x", 0.5)))))
            if clip.get("thumbnail"):
                make_thumbnail(a.video, clipdir, clip["thumbnail"], W, H, layout, crop_x)
            write_metadata(clipdir, clip, credit, dur)
            print(f"[{clip['id']}] thumbnail updated", flush=True)
            continue
        if a.meta_only:
            write_metadata(clipdir, clip, credit, dur)
            print(f"[{clip['id']}] metadata updated", flush=True)
            continue
        layout = clip.get("layout", spec.get("layout", "fill"))
        crop_x = min(1.0, max(0.0, float(clip.get("crop_x", spec.get("crop_x", 0.5)))))
        if layout not in ("fill", "blur", "stack"):
            sys.exit(f"[{clip['id']}] layout must be 'fill', 'blur' or 'stack', got {layout!r}")
        cam = clip.get("cam", spec.get("cam"))
        if layout == "stack" and not cam:
            sys.exit(f"[{clip['id']}] layout 'stack' needs \"cam\": [x0, y0, x1, y1] (facecam box, fractions)")
        ass = build_ass(words, clip.get("hook", ""), clip.get("keywords", []), mask, repl)
        if layout == "stack":      # hook just under the facecam strip, so it never covers the streamer's face
            ass = ass.replace(",8,40,40,110,1", f",8,40,40,{stack_geometry(cam, W, H)[1] + 30},1", 1)
        (clipdir / "clip.ass").write_text(ass, encoding="utf-8")
        print(f"[{clip['id']}] {len(spans)} spans, {dur:.1f}s, layout {layout} -> rendering...", flush=True)
        cuts = plan_cutaways(clip.get("cutaways"), spans, dur, clip["id"])
        fits = [(float(x), float(y)) for x, y in clip.get("fit", [])]
        render(a.video, clipdir, spans, W, H, fps, layout, crop_x, cuts, fits, cam)
        if clip.get("thumbnail"):
            make_thumbnail(a.video, clipdir, clip["thumbnail"], W, H, layout, crop_x)
        write_metadata(clipdir, clip, credit, dur)
        print(f"[{clip['id']}] done: {clipdir}", flush=True)


if __name__ == "__main__":
    main()
