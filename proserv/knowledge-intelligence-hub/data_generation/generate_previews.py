"""
Generate preview images for the Firm Knowledge demo.
- Northstar deck before/after pair (the visible-redaction hero) with box coords matching SAN-NORTHSTAR.
- ~12 real-ish hero thumbnails (slide / model / board first-page).
- Long-tail: templated titled cards per content_type/format.
Writes PNGs locally → uploaded to the UC Volume previews/ folder by the caller.
"""
import os
import json
import random
import subprocess

import numpy as np
import pandas as pd
from PIL import Image, ImageDraw, ImageFont

random.seed(42); np.random.seed(42)
OUT = "data_generation/previews"
os.makedirs(OUT, exist_ok=True)

CATALOG = "proserv"; SCHEMA = "knowledge_intelligence_hub"
VOL = f"/Volumes/{CATALOG}/{SCHEMA}/raw_data/previews"

W, H = 960, 600

def font(sz, bold=False):
    paths = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
    ]
    for p in paths:
        if os.path.exists(p):
            return ImageFont.truetype(p, sz)
    return ImageFont.load_default()

NAVY = (9, 64, 116); STEEL = (60, 105, 151); CYAN = (90, 219, 255)
YELLOW = (255, 221, 74); ORANGE = (254, 144, 0); GREY = (230, 234, 240); DARK = (31, 37, 48)
ENT_COLORS = {"client_name": (220, 50, 50), "financials": (254, 144, 0),
              "person_pii": (80, 140, 220), "project_codename": (150, 80, 200)}


def northstar_slide(redacted: bool):
    img = Image.new("RGB", (W, H), "white")
    d = ImageDraw.Draw(img)
    # header band
    d.rectangle([0, 0, W, 80], fill=NAVY)
    d.text((40, 22), "Project Northstar — Growth Strategy Final Readout", font=font(28, True), fill="white")
    d.text((40, 92), "North America Market-Entry & Growth Strategy  ·  Strategy Practice", font=font(16), fill=STEEL)
    # client name line (redaction target — client_name box ~ x0.1 y0.05.. but on body)
    client_box = (96, 150, 96 + 290, 150 + 40)
    if redacted:
        d.rectangle(client_box, fill=(20, 20, 20))
    else:
        d.text((100, 156), "Client: Meridian Foods Intl.", font=font(24, True), fill=DARK)
    # revenue chart (financials target)
    chart_x, chart_y = 540, 260
    d.text((chart_x, chart_y - 36), "Client revenue by segment ($M)", font=font(15, True), fill=DARK)
    bars = [("Snacks", 480), ("Beverages", 360), ("Frozen", 240), ("Dairy", 150)]
    fin_box = (chart_x - 8, chart_y - 8, chart_x + 290, chart_y + 200)
    if redacted:
        d.rectangle(fin_box, fill=(20, 20, 20))
        d.text((chart_x + 40, chart_y + 90), "[ FINANCIALS REDACTED ]", font=font(15, True), fill=(180, 180, 180))
    else:
        for i, (lbl, v) in enumerate(bars):
            y = chart_y + i * 46
            bw = int(v / 480 * 240)
            d.rectangle([chart_x + 90, y, chart_x + 90 + bw, y + 30], fill=[NAVY, STEEL, CYAN, YELLOW][i])
            d.text((chart_x, y + 6), lbl, font=font(13), fill=DARK)
            d.text((chart_x + 95 + bw, y + 6), f"${v}", font=font(12), fill=DARK)
    # team / PII block (person_pii targets)
    d.text((100, 230), "Engagement team", font=font(16, True), fill=DARK)
    team = ["Priya Nair — EM", "Dana Whitfield — Partner", "A. Rossi", "L. Chen",
            "M. Okafor", "S. Dubois", "J. Park", "R. Almeida", "T. Novak", "K. Bauer", "F. Costa", "N. Haddad"]
    for i, name in enumerate(team):
        col = i % 2; rowi = i // 2
        x = 100 + col * 200; y = 264 + rowi * 30
        box = (x - 4, y - 2, x + 180, y + 22)
        if redacted:
            d.rectangle(box, fill=(20, 20, 20))
        else:
            d.text((x, y), name, font=font(14), fill=DARK)
    # footer
    d.rectangle([0, H - 36, W, H], fill=GREY)
    tag = "SANITIZED DERIVATIVE — Cleared for reuse" if redacted else "Tier 2 Client-confidential — In-sanitization"
    d.text((40, H - 28), tag, font=font(13, True), fill=(ORANGE if not redacted else (40, 120, 60)))
    return img, client_box, fin_box


# BEFORE: draw slide + colored bounding boxes (overlay) so the console overlay matches
before, client_box, fin_box = northstar_slide(redacted=False)
d = ImageDraw.Draw(before)
# overlay boxes around the redaction targets
for box, et in [(client_box, "client_name"), (fin_box, "financials")]:
    d.rectangle(box, outline=ENT_COLORS[et], width=4)
    d.text((box[0], box[1] - 16), f"{et} 0.94", font=font(12, True), fill=ENT_COLORS[et])
# PII overlay boxes
for i in range(12):
    col = i % 2; rowi = i // 2
    x = 100 + col * 200; y = 264 + rowi * 30
    d.rectangle([x - 4, y - 2, x + 180, y + 22], outline=ENT_COLORS["person_pii"], width=2)
before.save(f"{OUT}/AST-NS-DECK_before.png")

after, _, _ = northstar_slide(redacted=True)
after.save(f"{OUT}/AST-NS-DECK_after.png")
# the deck's standard preview = the redacted (safe) version
after.save(f"{OUT}/AST-NS-DECK.png")
print("northstar before/after done")


def titled_card(title, subtitle, accent, kind="slide"):
    img = Image.new("RGB", (W, H), "white")
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, W, 90], fill=accent)
    # wrap title
    words = title.split(); lines = []; cur = ""
    for w in words:
        if len(cur + " " + w) > 42:
            lines.append(cur); cur = w
        else:
            cur = (cur + " " + w).strip()
    lines.append(cur)
    yy = 20
    for ln in lines[:2]:
        d.text((40, yy), ln, font=font(26, True), fill="white"); yy += 32
    d.text((40, 110), subtitle, font=font(16), fill=STEEL)
    if kind == "model":
        # spreadsheet grid
        for r in range(8):
            for c in range(6):
                x = 60 + c * 140; y = 180 + r * 44
                d.rectangle([x, y, x + 135, y + 40], outline=(200, 205, 215), width=1)
                if r == 0:
                    d.rectangle([x, y, x + 135, y + 40], fill=GREY)
                    d.text((x + 8, y + 12), ["Segment", "TAM", "SAM", "SOM", "CAGR", "Share"][c], font=font(12, True), fill=DARK)
                else:
                    d.text((x + 8, y + 12), f"{random.randint(10,990)}", font=font(12), fill=DARK)
    elif kind == "board":
        d.text((60, 220), "Board Readout — Confidential", font=font(30, True), fill=DARK)
        d.text((60, 280), "Recommendation: enter NA market via", font=font(18), fill=DARK)
        d.text((60, 310), "acquisition + organic growth (3-yr plan)", font=font(18), fill=DARK)
        d.rectangle([60, 380, 900, 384], fill=accent)
        d.text((60, 410), "Tier 3 Restricted — ethical-wall protected", font=font(15, True), fill=ORANGE)
    else:  # slide
        d.rectangle([60, 200, 900, 204], fill=accent)
        for i in range(4):
            d.ellipse([60, 240 + i * 70, 80, 260 + i * 70], fill=accent)
            d.text((100, 242 + i * 70), f"Key point {i+1}: {subtitle.split('·')[0].strip()}", font=font(16), fill=DARK)
    d.rectangle([0, H - 36, W, H], fill=GREY)
    d.text((40, H - 28), subtitle, font=font(12), fill=DARK)
    return img


# Hero thumbnails
titled_card("Northstar Market Sizing & Growth-Driver Model", "Spreadsheets/models · box · Tier 2", STEEL, "model").save(f"{OUT}/AST-NS-MODEL.png")
titled_card("Northstar Board Readout — Confidential", "Slides · imanage_work · Tier 3", ORANGE, "board").save(f"{OUT}/AST-NS-BOARD.png")

# Templated cards for everything else (long tail) — read assets list back from parquet via spark would be heavy;
# instead generate by reading the local asset id list passed via env, fallback: generate generic per-id on demand.
# We render cards for all asset_ids found in the generated assets parquet using a quick spark read.
from databricks.connect import DatabricksSession
spark = DatabricksSession.builder.serverless(True).getOrCreate()
adf = spark.read.parquet(f"/Volumes/{CATALOG}/{SCHEMA}/raw_data/assets").select(
    "asset_id", "title", "content_type", "format", "source_system", "confidentiality_tier").toPandas()

ACCENT = {0: CYAN, 1: STEEL, 2: NAVY, 3: ORANGE}
done = {"AST-NS-DECK", "AST-NS-MODEL", "AST-NS-BOARD"}
for _, a in adf.iterrows():
    aid = a["asset_id"]
    if aid in done:
        continue
    kind = "model" if a["format"] == "Spreadsheets/models" else ("board" if a["confidentiality_tier"] == 3 else "slide")
    sub = f"{a['content_type']} · {a['source_system']} · Tier {a['confidentiality_tier']}"
    titled_card(str(a["title"]), sub, ACCENT[int(a["confidentiality_tier"])], kind).save(f"{OUT}/{aid}.png")
# also dup cluster + bench already covered by loop
print(f"generated {len(os.listdir(OUT))} preview images")

# Upload to volume
print("uploading to volume...")
r = subprocess.run(["databricks", "fs", "cp", "-r", "--overwrite", OUT, f"dbfs:{VOL}"],
                   capture_output=True, text=True)
print(r.stdout[-500:]); print(r.stderr[-1000:])
print("upload done")
