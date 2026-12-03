#!/usr/bin/env python3
"""Generate the RICH evidence artifacts (PDF / image / audio), not just .txt — because all-text reads as
fake, and real AFC evidence is filings (PDF), scans (image) and calls (audio).

Produces, uploads to the evidence Volume, and rewrites investigations_demo.evidence_manifest with a
``region`` per artifact (page + bounding box for PDF/image; char offsets for text; audio offset for the
call) so the click-to-source citation can draw a real highlight box, not a guess. Coordinates are
CAPTURED as each artifact is drawn (reportlab/Pillow return exact positions), never eyeballed.

Format map (spec §5.3):
  finding_1_ownership    → NM Secretary of State filing  (PDF, box over the 27.4% ownership line)
  finding_2_negative_news→ Los Pollos Hermanos article    (PDF, box over the matched sentence)
  finding_3_alias        → crypto-donation ledger scan     (PNG image, box over the "Heisenberg" row)
  contradiction          → onboarding call                 (AUDIO m4a, play at 00:01:14) + transcript text

Run in the venv with reportlab/pymupdf/pillow:  /tmp/evgen/bin/python generate_evidence_artifacts.py
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import pathlib
import subprocess
import tempfile

CATALOG = "anti_financial_crime_catalog"
SCHEMA = "investigations_demo"
WAREHOUSE_ID = os.environ.get("DATABRICKS_WAREHOUSE_ID", "")
VOL = f"/Volumes/{CATALOG}/{SCHEMA}/evidence"
_PROFILE = "afc"
# the real onboarding call recording (Walter states $4,000-6,000 at ~00:01:14)
CALL_AUDIO_SRC = str(pathlib.Path(__file__).resolve().parents[2] / "fixtures/audio/blue_sky_verification_call.m4a")


def sql(statement: str):
    payload = {"warehouse_id": WAREHOUSE_ID, "catalog": CATALOG, "wait_timeout": "50s", "statement": statement}
    p = subprocess.run(["databricks", "api", "post", "/api/2.0/sql/statements", "-p", _PROFILE,
                        "--json", json.dumps(payload)], capture_output=True, text=True)
    d = json.loads(p.stdout)
    st = d.get("status", {})
    if st.get("state") != "SUCCEEDED":
        raise SystemExit(f"SQL failed: {st.get('error', {}).get('message')}\n{statement[:200]}")
    return (d.get("result", {}) or {}).get("data_array") or []


def upload(local: str, name: str) -> str:
    dst = f"dbfs:{VOL}/{name}"
    p = subprocess.run(["databricks", "fs", "cp", local, dst, "--overwrite", "-p", _PROFILE],
                       capture_output=True, text=True)
    if p.returncode != 0 or "Error" in (p.stdout + p.stderr):
        raise SystemExit(f"upload failed {name}: {p.stdout}\n{p.stderr}")
    return f"{VOL}/{name}"


def sha_len(path: str) -> tuple[str, int]:
    data = open(path, "rb").read()
    return hashlib.sha256(data).hexdigest(), len(data)


def pdf_to_png(pdf_path: str, png_path: str, dpi: int = 150) -> None:
    """Render page 0 of a PDF to PNG so the browser can overlay a highlight box (the app has no PDF
    renderer). The original PDF is still uploaded and downloadable — this is the display surface."""
    import pymupdf
    doc = pymupdf.open(pdf_path)
    pix = doc[0].get_pixmap(dpi=dpi)
    pix.save(png_path)
    doc.close()


# ── PDF: NM Secretary of State filing, capturing the 27.4% line's bounding box ────────────────────
def make_sos_pdf(path: str) -> dict:
    from reportlab.lib.pagesizes import letter
    from reportlab.pdfgen import canvas
    from reportlab.lib.units import inch
    W, H = letter
    c = canvas.Canvas(path, pagesize=letter)
    c.setFont("Helvetica-Bold", 15)
    c.drawString(1 * inch, H - 1 * inch, "STATE OF NEW MEXICO — OFFICE OF THE SECRETARY OF STATE")
    c.setFont("Helvetica", 10)
    c.drawString(1 * inch, H - 1.25 * inch, "Business Services Division · Certified Entity Filing")
    c.line(1 * inch, H - 1.35 * inch, W - 1 * inch, H - 1.35 * inch)
    y = H - 1.8 * inch
    rows = [
        ("Entity name", "A1A Car Wash LLC"),
        ("Registration number", "NM-LLC-2207"),
        ("NAICS classification", "811192 (Car Washes)"),
        ("Registered agent address", "2201 Menaul Blvd NE, Albuquerque, NM 87107"),
        ("Filing status", "Active — Good Standing"),
    ]
    c.setFont("Helvetica", 10)
    for label, val in rows:
        c.setFillColorRGB(.42, .48, .5); c.drawString(1 * inch, y, label.upper())
        c.setFillColorRGB(.1, .19, .22); c.setFont("Helvetica-Bold", 11)
        c.drawString(3.1 * inch, y, val); c.setFont("Helvetica", 10)
        y -= 0.32 * inch
    y -= 0.2 * inch
    c.setFillColorRGB(.1, .19, .22); c.setFont("Helvetica-Bold", 12)
    c.drawString(1 * inch, y, "OWNERSHIP DISCLOSURE (member schedule)")
    y -= 0.34 * inch
    c.setFont("Helvetica", 10.5)
    c.drawString(1.2 * inch, y, "Wexler Holdings LLC holds 62.0% of A1A Car Wash LLC."); y -= 0.28 * inch
    c.drawString(1.2 * inch, y, "Ocotillo Investments LLC holds 44.2% of Wexler Holdings LLC."); y -= 0.28 * inch
    # THE cited line — capture its bounding box (PDF points, origin bottom-left)
    the_line = "Effective beneficial ownership resolves to a single natural person at 27.4%,"
    line_x, line_y = 1.2 * inch, y
    c.drawString(line_x, line_y, the_line); y -= 0.24 * inch
    c.drawString(1.2 * inch, y, "exceeding the 25% FinCEN CDD Rule threshold (31 CFR 1010.230).")
    from reportlab.pdfbase.pdfmetrics import stringWidth
    line_w = stringWidth(the_line, "Helvetica", 10.5)
    y -= 0.5 * inch
    c.setFillColorRGB(.54, .08, .22); c.setFont("Helvetica-Bold", 10)
    c.drawString(1.2 * inch, y, "This beneficial owner was NOT disclosed at account opening.")
    c.showPage(); c.save()
    # region in TOP-LEFT pixel space at 150 DPI (what the browser <img> render uses) for the highlight box
    dpi = 150; scale = dpi / 72.0
    region = {"page": 0, "dpi": dpi,
              "x": round(line_x * scale), "y": round((H - line_y - 11) * scale),
              "w": round(line_w * scale), "h": round(16 * scale)}
    return {"region": region, "highlight_label": "Beneficial owner 27.4% > 25% CDD Rule"}


# ── PDF: negative-news article, box over the matched sentence ─────────────────────────────────────
def make_news_pdf(path: str) -> dict:
    from reportlab.lib.pagesizes import letter
    from reportlab.pdfgen import canvas
    from reportlab.lib.units import inch
    from reportlab.pdfbase.pdfmetrics import stringWidth
    W, H = letter
    c = canvas.Canvas(path, pagesize=letter)
    c.setFont("Helvetica-Bold", 9); c.setFillColorRGB(.77, .16, .07)
    c.drawString(1 * inch, H - .9 * inch, "RIO GRANDE BUSINESS JOURNAL")
    c.setFillColorRGB(.1, .19, .22); c.setFont("Helvetica-Bold", 16)
    c.drawString(1 * inch, H - 1.3 * inch, "Shell-company ties surface in")
    c.drawString(1 * inch, H - 1.6 * inch, "Albuquerque asset-forfeiture case")
    c.setFont("Helvetica-Oblique", 9); c.setFillColorRGB(.42, .48, .5)
    c.drawString(1 * inch, H - 1.85 * inch, "Staff report · Business desk")
    c.line(1 * inch, H - 1.95 * inch, W - 1 * inch, H - 1.95 * inch)
    c.setFillColorRGB(.1, .19, .22); c.setFont("Helvetica", 10.5)
    para = ["Court filings reference Los Pollos Hermanos Holdings LLC among entities",
            "sharing a registered agent address at 87107, raising questions about",
            "beneficial ownership and the layering of cash-intensive businesses."]
    y = H - 2.4 * inch; matched_box = None
    for ln in para:
        c.drawString(1 * inch, y, ln)
        if "sharing a registered agent" in ln:
            matched_box = (1 * inch, y, stringWidth(ln, "Helvetica", 10.5))
        y -= 0.28 * inch
    c.showPage(); c.save()
    dpi = 150; scale = dpi / 72.0
    mx, my, mw = matched_box
    region = {"page": 0, "dpi": dpi, "x": round(mx * scale), "y": round((H - my - 11) * scale),
              "w": round(mw * scale), "h": round(16 * scale)}
    return {"region": region, "highlight_label": "Shared registered-agent address"}


# ── Image: crypto-donation ledger 'scan', box over the Heisenberg row ─────────────────────────────
def make_alias_image(path: str, device: str, phone: str) -> dict:
    from PIL import Image, ImageDraw, ImageFont
    W, H = 900, 520
    img = Image.new("RGB", (W, H), (247, 245, 240))
    d = ImageDraw.Draw(img)
    def font(sz, bold=False):
        try:
            return ImageFont.truetype("/System/Library/Fonts/Supplemental/Arial Bold.ttf" if bold
                                      else "/System/Library/Fonts/Supplemental/Arial.ttf", sz)
        except Exception:
            return ImageFont.load_default()
    d.rectangle([0, 0, W, 60], fill=(27, 49, 57))
    d.text((24, 18), "CRYPTO-RAIL DONATION LEDGER — NPO-0417 (Blue Sky Trust Inc.)", font=font(18, True), fill=(255, 255, 255))
    rows = [("DATE", "ORIGINATOR", "RAIL", "AMOUNT"),
            ("2026-04-14", "Heisenberg", "BTC", "$9,200.00"),
            ("2026-04-22", "Heisenberg", "BTC", "$9,300.00"),
            ("2026-04-30", "Heisenberg", "BTC", "$9,400.00")]
    y = 90; alias_box = None
    for i, (a, b, cc, dd) in enumerate(rows):
        bold = i == 0
        d.text((24, y), a, font=font(15, bold), fill=(60, 75, 80))
        bx = 200
        d.text((bx, y), b, font=font(15, bold), fill=(20, 40, 45) if not bold else (60, 75, 80))
        if b == "Heisenberg" and alias_box is None:
            tb = d.textbbox((bx, y), b, font=font(15)); alias_box = (bx - 4, y - 3, tb[2] - bx + 8, tb[3] - y + 6)
        d.text((470, y), cc, font=font(15, bold), fill=(60, 75, 80))
        d.text((600, y), dd, font=font(15, bold), fill=(60, 75, 80))
        y += 42
    y += 20
    d.text((24, y), f"Shared device fingerprint hash: {device}", font=font(13), fill=(90, 100, 105)); y += 30
    d.text((24, y), f"Shared phone hash: {phone}", font=font(13), fill=(90, 100, 105)); y += 30
    d.text((24, y), "Account reuse: settles to a wallet also used by PERS-8841.", font=font(13), fill=(90, 100, 105)); y += 30
    d.text((24, y), "Linkage confidence to CUST-US-4471902: 0.91 (below 0.95 floor).", font=font(14, True), fill=(196, 41, 15))
    img.save(path, "PNG")
    x, yy, w, h = alias_box
    return {"region": {"page": 0, "x": int(x), "y": int(yy), "w": int(w), "h": int(h)},
            "highlight_label": "Alias observed"}


def main():
    global _PROFILE, CATALOG, WAREHOUSE_ID, VOL
    ap = argparse.ArgumentParser()
    ap.add_argument("--profile", default=_PROFILE)
    ap.add_argument("--catalog", default=CATALOG)
    ap.add_argument("--warehouse-id", default=WAREHOUSE_ID)
    args = ap.parse_args()
    _PROFILE = args.profile
    CATALOG = args.catalog
    WAREHOUSE_ID = args.warehouse_id
    VOL = f"/Volumes/{CATALOG}/{SCHEMA}/evidence"
    device = hashlib.sha256(b"device::20260907").hexdigest()[:16]
    phone = hashlib.sha256(b"phone::20260907").hexdigest()[:16]

    tmp = tempfile.mkdtemp()
    manifest = []   # (evidence_id, name, mime, artifact_path, display_path, sha, len, region, audio_off, label)

    # 1 · SoS filing PDF (+ PNG render as the display surface for the highlight box)
    p = f"{tmp}/sos_filing_a1a.pdf"; meta = make_sos_pdf(p); path = upload(p, "sos_filing_a1a.pdf")
    png = f"{tmp}/sos_filing_a1a.png"; pdf_to_png(p, png); dpath = upload(png, "sos_filing_a1a.png")
    sha, ln = sha_len(p)
    manifest.append(("finding_1_ownership", "sos_filing_a1a.pdf", "application/pdf", path, dpath, sha, ln,
                     json.dumps(meta["region"]), None, meta["highlight_label"]))

    # 2 · negative-news PDF (+ PNG render)
    p = f"{tmp}/negative_news_lph.pdf"; meta = make_news_pdf(p); path = upload(p, "negative_news_lph.pdf")
    png = f"{tmp}/negative_news_lph.png"; pdf_to_png(p, png); dpath = upload(png, "negative_news_lph.png")
    sha, ln = sha_len(p)
    manifest.append(("finding_2_negative_news", "negative_news_lph.pdf", "application/pdf", path, dpath, sha, ln,
                     json.dumps(meta["region"]), None, meta["highlight_label"]))

    # 3 · alias ledger image (its own display)
    p = f"{tmp}/heisenberg_donations.png"; meta = make_alias_image(p, device, phone)
    path = upload(p, "heisenberg_donations.png"); sha, ln = sha_len(p)
    manifest.append(("finding_3_alias", "heisenberg_donations.png", "image/png", path, path, sha, ln,
                     json.dumps(meta["region"]), None, meta["highlight_label"]))

    # 4 · the contradiction: the REAL onboarding call audio (played at 00:01:14) — no display image
    if os.path.exists(CALL_AUDIO_SRC):
        path = upload(CALL_AUDIO_SRC, "blue_sky_verification_call.m4a"); sha, ln = sha_len(CALL_AUDIO_SRC)
        manifest.append(("contradiction", "blue_sky_verification_call.m4a", "audio/mp4", path, None, sha, ln,
                         None, "00:01:14", "Stated inflow $4,000–6,000/month (play at 00:01:14)"))
    else:
        raise SystemExit(f"call audio not found at {CALL_AUDIO_SRC}")

    # rewrite the manifest with mime_type + display_path + region + label columns
    sql(f"CREATE OR REPLACE TABLE {CATALOG}.{SCHEMA}.evidence_manifest ("
        f"evidence_id STRING, artifact_name STRING, mime_type STRING, artifact_path STRING, "
        f"display_path STRING, sha256 STRING, length INT, region_json STRING, audio_offset STRING, "
        f"highlight_label STRING)")
    def esc(v): return "NULL" if v is None else "'" + str(v).replace("'", "''") + "'"
    vals = ",\n".join("(" + ",".join(esc(c) if not isinstance(c, int) else str(c) for c in r) + ")"
                      for r in manifest)
    sql(f"INSERT INTO {CATALOG}.{SCHEMA}.evidence_manifest VALUES\n{vals}")
    print(f"Staged {len(manifest)} rich evidence artifacts (PDF/PNG/audio) + regions:")
    for r in manifest:
        print(f"  {r[0]:24} {r[2]:16} {r[1]}")


if __name__ == "__main__":
    main()
