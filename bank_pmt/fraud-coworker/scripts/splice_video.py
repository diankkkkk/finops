"""Splice the demo video: the recorder's captioned beats 1 to 3 (scripts/record_video.py --no-approve) plus a presenter's
own screen recording of beat 4 and the close, with the same caption bar burned into the second part.

    uv run --with pillow --with pyyaml python scripts/splice_video.py \
        --part1 docs/video/beats-1-3.mp4 --part2 ~/Desktop/approve.mov --out docs/video/fraud-demo.mp4 \
        [--starts 0,40,80,110]   # seconds into part 2 where each caption starts; default spreads them evenly

Captions come from scripts/video_captions.yml (steps beat4_approve, beat4_next, close_genie, close_offer). ffmpeg here
has no drawtext, so each caption is rendered to a PNG with Pillow and overlaid. Nothing is uploaded.
"""
import argparse
import json
import shutil
import subprocess
import tempfile
import textwrap
from pathlib import Path

W, H, BAR = 1920, 1080, 150
STEPS = ("beat4_approve", "beat4_next", "close_genie", "close_offer")
FONT_CANDIDATES = ("/System/Library/Fonts/Supplemental/Arial.ttf", "/System/Library/Fonts/Helvetica.ttc",
                   "/Library/Fonts/Arial.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf")


def duration(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "json", str(path)],
                         capture_output=True, text=True, check=True).stdout
    return float(json.loads(out)["format"]["duration"])


def starts_for(total, n, given=None):
    """Caption start times in part 2: as given, else evenly spread."""
    if given:
        s = [float(x) for x in given.split(",")]
        if len(s) != n or sorted(s) != s or s[0] < 0 or s[-1] >= total:
            raise SystemExit(f"--starts needs {n} increasing times inside 0..{total:.0f} s")
        return s
    return [round(i * total / n, 2) for i in range(n)]


def caption_png(label, text, path):
    from PIL import Image, ImageDraw, ImageFont

    font_path = next((f for f in FONT_CANDIDATES if Path(f).exists()), None)
    big = ImageFont.truetype(font_path, 26) if font_path else ImageFont.load_default()
    body = ImageFont.truetype(font_path, 30) if font_path else ImageFont.load_default()
    img = Image.new("RGBA", (W, BAR), (27, 49, 57, 235))  # Databricks navy, as the recorder's bar
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, W, 4], fill=(255, 54, 33, 255))  # lava rule on top
    d.text((40, 16), label.upper(), font=big, fill=(255, 255, 255, 255))
    for i, line in enumerate(textwrap.wrap(text, 110)[:2]):
        d.text((40, 56 + i * 40), line, font=body, fill=(235, 235, 235, 255))
    img.save(path)


def splice(part1, part2, out, captions, starts=None):
    import yaml

    steps = yaml.safe_load(Path(captions).read_text())["steps"]
    total = duration(part2)
    at = starts_for(total, len(STEPS), starts)
    ends = at[1:] + [total]
    tmp = Path(tempfile.mkdtemp(prefix="splice-"))
    inputs = ["-i", str(part2)]
    chain = f"[0:v]scale={W}:{H}:force_original_aspect_ratio=decrease,pad={W}:{H}:(ow-iw)/2:(oh-ih)/2,fps=30[v0]"
    last = "v0"
    for i, key in enumerate(STEPS):
        png = tmp / f"{key}.png"
        caption_png(steps[key]["label"], steps[key]["text"], png)
        inputs += ["-i", str(png)]
        chain += f";[{last}][{i + 1}:v]overlay=0:{H - BAR}:enable='between(t,{at[i]},{ends[i]})'[v{i + 1}]"
        last = f"v{i + 1}"
    p2 = tmp / "part2.mp4"
    subprocess.run(["ffmpeg", "-y", "-v", "error", *inputs, "-filter_complex", chain, "-map", f"[{last}]", "-an",
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", str(p2)], check=True)
    p1 = tmp / "part1.mp4"
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(part1), "-vf",
                    f"scale={W}:{H}:force_original_aspect_ratio=decrease,pad={W}:{H}:(ow-iw)/2:(oh-ih)/2,fps=30",
                    "-an", "-c:v", "libx264", "-pix_fmt", "yuv420p", str(p1)], check=True)
    lst = tmp / "list.txt"
    lst.write_text(f"file '{p1}'\nfile '{p2}'\n")
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy", str(out)],
                   check=True)
    shutil.rmtree(tmp, ignore_errors=True)
    return duration(out)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--part1", required=True)
    ap.add_argument("--part2", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--captions", default=str(Path(__file__).with_name("video_captions.yml")))
    ap.add_argument("--starts", default=None)
    a = ap.parse_args()
    secs = splice(a.part1, a.part2, a.out, a.captions, a.starts)
    print(f"wrote {a.out} ({secs:.0f} s)")


if __name__ == "__main__":
    main()
