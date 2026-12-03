#!/usr/bin/env python3
"""Dependency-free fallback renderer for the trust/estate + advisor-note PDFs.

Mirrors scripts/gen_docs.py's markdown subset and layout (LETTER, 0.9in margins,
non-embedded base-14 Helvetica / Helvetica-Bold, #/## headings, **bold**, -/*
bullets, pipe tables) WITHOUT reportlab, for environments where PyPI is blocked.
gen_docs.py (reportlab) remains the canonical generator; this only regenerates the
committed PDFs from the (already brand-clean) source markdown.

Run: python3 /tmp/regen_pdfs.py
"""
from __future__ import annotations
import re, zlib
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
DOC_SETS = [
    (REPO/"data/source_docs/trust_estate",  REPO/"data/source_docs/trust_estate_pdf"),
    (REPO/"data/source_docs/advisor_notes", REPO/"data/source_docs/advisor_notes_pdf"),
]

# --- Adobe Core-14 metrics (units / 1000 em), WinAnsi, ASCII 32..126 -----------
HELV = {32:278,33:278,34:355,35:556,36:556,37:889,38:667,39:191,40:333,41:333,
42:389,43:584,44:278,45:333,46:278,47:278,48:556,49:556,50:556,51:556,52:556,
53:556,54:556,55:556,56:556,57:556,58:278,59:278,60:584,61:584,62:584,63:556,
64:1015,65:667,66:667,67:722,68:722,69:667,70:611,71:778,72:722,73:278,74:500,
75:667,76:556,77:833,78:722,79:778,80:667,81:778,82:722,83:667,84:611,85:722,
86:667,87:944,88:667,89:667,90:611,91:278,92:278,93:278,94:469,95:556,96:333,
97:556,98:556,99:500,100:556,101:556,102:278,103:556,104:556,105:222,106:222,
107:500,108:222,109:833,110:556,111:556,112:556,113:556,114:333,115:500,116:278,
117:556,118:500,119:722,120:500,121:500,122:500,123:334,124:260,125:334,126:584}
HELVB = {32:278,33:333,34:474,35:556,36:556,37:889,38:722,39:238,40:333,41:333,
42:389,43:584,44:278,45:333,46:278,47:278,48:556,49:556,50:556,51:556,52:556,
53:556,54:556,55:556,56:556,57:556,58:333,59:333,60:584,61:584,62:584,63:611,
64:975,65:722,66:722,67:722,68:722,69:667,70:611,71:778,72:722,73:278,74:556,
75:722,76:611,77:833,78:722,79:778,80:667,81:778,82:722,83:667,84:611,85:722,
86:667,87:944,88:667,89:667,90:611,91:333,92:278,93:333,94:584,95:556,96:333,
97:556,98:611,99:556,100:611,101:556,102:333,103:611,104:611,105:278,106:278,
107:556,108:278,109:889,110:611,111:611,112:611,113:611,114:389,115:556,116:333,
117:611,118:556,119:778,120:556,121:556,122:500,123:389,124:280,125:389,126:584}
# unicode -> (WinAnsi byte, approx Helvetica width, approx Helvetica-Bold width)
UNI = {0x2014:(0x97,1000,1000), 0x2013:(0x96,556,556), 0x2019:(0x92,222,238),
       0x2018:(0x91,222,238), 0x201C:(0x93,333,500), 0x201D:(0x94,333,500),
       0x2022:(0x95,350,350)}

def wbyte(ch):
    o=ord(ch)
    if 32<=o<=126: return o, HELV[o], HELVB[o]
    if o in UNI: return UNI[o]
    return 0x20, HELV[32], HELVB[32]  # fallback: space

def cwidth(ch, bold, size):
    _,w,wb=wbyte(ch)
    return (wb if bold else w)/1000.0*size

def runwidth(text, bold, size):
    return sum(cwidth(c,bold,size) for c in text)

def esc(text):
    """WinAnsi-encode + PDF-escape a run into a bytes literal (no parens)."""
    out=bytearray()
    for ch in text:
        b,_,_=wbyte(ch)
        if b in (0x28,0x29,0x5c): out.append(0x5c)  # ( ) \
        out.append(b)
    return bytes(out)

# --- page geometry -------------------------------------------------------------
PW,PH=612.0,792.0
M=0.9*72.0
CW=PW-2*M                # content width 482.4
TOP=PH-M                 # 727.2
BOT=M                    # 64.8

# --- inline **bold** -> runs [(text,bold)] -------------------------------------
def runs_of(text):
    text=text.replace("&amp;","&")
    parts=re.split(r"(\*\*.+?\*\*)", text)
    out=[]
    for p in parts:
        if not p: continue
        if p.startswith("**") and p.endswith("**") and len(p)>=4:
            out.append((p[2:-2], True))
        else:
            out.append((p, False))
    return out

def wrap_runs(runs, size, maxw):
    """Greedy word-wrap a run list -> list of lines; each line = [(text,bold)]."""
    # tokenize into (word, bold) preserving that spaces join words
    words=[]
    for text,bold in runs:
        for i,tok in enumerate(re.split(r"(\s+)", text)):
            if tok=="": continue
            words.append((tok,bold))
    lines=[]; cur=[]; curw=0.0
    def tokw(t,b): return runwidth(t,b,size)
    for tok,bold in words:
        if tok.isspace():
            if cur: cur.append((tok,bold)); curw+=tokw(tok,bold)
            continue
        w=tokw(tok,bold)
        if cur and curw+w>maxw:
            # drop trailing space
            while cur and cur[-1][0].isspace(): curw-=tokw(*cur[-1]); cur.pop()
            lines.append(cur); cur=[(tok,bold)]; curw=w
        else:
            cur.append((tok,bold)); curw+=w
    if cur:
        while cur and cur[-1][0].isspace(): cur.pop()
        lines.append(cur)
    return lines or [[("",False)]]

# --- layout: produce page list; each page = list of ops --------------------
# ops: ("text", x, y, size, [(text,bold)]) | ("rect",x,y,w,h,fill) | ("line",x1,y1,x2,y2)
class Layout:
    def __init__(self):
        self.pages=[[]]; self.y=TOP
    def page(self): return self.pages[-1]
    def newpage(self): self.pages.append([]); self.y=TOP
    def need(self,h):
        if self.y-h<BOT: self.newpage()
    def space(self,h): self.y-=h
    def text_block(self,runs,size,leading,bold_all=False,space_before=0,space_after=0,indent=0,bullet=None):
        if space_before: self.space(space_before)
        if bold_all: runs=[(t,True) for t,_ in runs]
        lines=wrap_runs(runs,size,CW-indent-(12 if bullet else 0))
        for i,ln in enumerate(lines):
            self.need(leading)
            x=M+indent
            if bullet is not None and i==0:
                self.page().append(("text",x,self.y-size,size,[(bullet,False)]))
                x+=12
            elif bullet is not None:
                x+=12
            self.page().append(("text",x,self.y-size,size,ln))
            self.space(leading)
        if space_after: self.space(space_after)

def render(md, lay):
    table=[]; bullets=[]
    def flush():
        nonlocal table,bullets
        if table: draw_table(table,lay); lay.space(6); table=[]
        if bullets:
            for it in bullets:
                lay.text_block(runs_of(it),9.5,13,bullet="•",indent=12)
            lay.space(4); bullets=[]
    for raw in md.splitlines():
        line=raw.rstrip()
        if not line.strip(): flush(); continue
        if line.lstrip().startswith("|") and line.rstrip().endswith("|"):
            cells=[c.strip() for c in line.strip().strip("|").split("|")]
            if all(set(c)<={"-",":"," "} for c in cells): continue
            table.append(cells); continue
        flush()
        if line.startswith("## "):
            lay.text_block(runs_of(line[3:]),12,14.4,bold_all=True,space_before=12,space_after=6)
        elif line.startswith("# "):
            lay.text_block(runs_of(line[2:]),16,19.2,bold_all=True,space_after=14)
        elif line.lstrip().startswith(("- ","* ")):
            bullets.append(line.lstrip()[2:])
        else:
            lay.text_block(runs_of(line),9.5,13,space_after=6)
    flush()

def draw_table(rows, lay):
    ncol=max(len(r) for r in rows)
    rows=[r+[""]*(ncol-len(r)) for r in rows]
    size=9.0; lead=12.0; padx=5.0; pady=3.0
    # natural col widths (max single-line run width)
    nat=[0.0]*ncol
    cellruns=[[runs_of(c) for c in r] for r in rows]
    for r in cellruns:
        for j,rr in enumerate(r):
            w=sum(runwidth(t,b,size) for t,b in rr)
            nat[j]=max(nat[j],min(w,CW))
    tot=sum(nat) or 1.0
    avail=CW-2*padx*ncol
    colw=[max(30.0, avail*n/tot) for n in nat]
    # scale to fit
    scale=(CW-2*padx*ncol)/ (sum(colw) or 1.0)
    if scale<1: colw=[w*scale for w in colw]
    # wrap cells, compute row heights
    for ri,r in enumerate(cellruns):
        wrapped=[wrap_runs(rr,size,colw[j]) for j,rr in enumerate(r)]
        nlines=max(len(w) for w in wrapped)
        rowh=nlines*lead+2*pady
        lay.need(rowh)
        y0=lay.y; x0=M
        # header fill
        if ri==0:
            lay.page().append(("rect",x0,y0-rowh,sum(colw)+2*padx*ncol,rowh,0.96))
        # cell text + vertical grid
        cx=x0
        for j,wlines in enumerate(wrapped):
            tx=cx+padx; ty=y0-pady-size
            for ln in wlines:
                lay.page().append(("text",tx,ty,size,ln)); ty-=lead
            cx+=colw[j]+2*padx
        # grid: horizontal top+bottom, vertical lines
        totw=sum(colw)+2*padx*ncol
        lay.page().append(("line",x0,y0,x0+totw,y0))
        lay.page().append(("line",x0,y0-rowh,x0+totw,y0-rowh))
        cx=x0
        lay.page().append(("line",cx,y0,cx,y0-rowh))
        for j in range(ncol):
            cx+=colw[j]+2*padx
            lay.page().append(("line",cx,y0,cx,y0-rowh))
        lay.space(rowh)

# --- PDF serialization ---------------------------------------------------------
def content_stream(ops):
    b=bytearray()
    for op in ops:
        if op[0]=="text":
            _,x,y,size,runs=op
            # coalesce adjacent tokens of the same weight into one string
            merged=[]
            for t,bold in runs:
                if t=="": continue
                if merged and merged[-1][1]==bold: merged[-1][0]+=t
                else: merged.append([t,bold])
            b+=b"BT\n"
            b+=f"1 0 0 1 {x:.2f} {y:.2f} Tm\n".encode()
            for t,bold in merged:
                b+=(f"/{'F2' if bold else 'F1'} {size:.2f} Tf ".encode())
                b+=b"("+esc(t)+b") Tj\n"
            b+=b"ET\n"
        elif op[0]=="rect":
            _,x,y,w,h,g=op
            b+=f"{g:.2f} g {x:.2f} {y:.2f} {w:.2f} {h:.2f} re f 0 g\n".encode()
        elif op[0]=="line":
            _,x1,y1,x2,y2=op
            b+=f"0.5 G 0.5 w {x1:.2f} {y1:.2f} m {x2:.2f} {y2:.2f} l S\n".encode()
    return bytes(b)

def build_pdf(pages, title):
    objs=[]  # list of bytes bodies (obj number = index+1)
    def add(body): objs.append(body); return len(objs)
    # fonts
    f1=add(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>")
    f2=add(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>")
    pages_obj_num=len(objs)+1+2*len(pages)+1  # placeholder; we compute after
    page_nums=[]; content_nums=[]
    # reserve pages parent number: we'll create content+page per page then parent
    content_ids=[]
    for ops in pages:
        cs=content_stream(ops)
        cid=add(b"<< /Length %d >>\nstream\n"%len(cs)+cs+b"\nendstream")
        content_ids.append(cid)
    parent_id=len(objs)+len(pages)+1  # pages tree after page objs
    page_ids=[]
    for cid in content_ids:
        pid=add(("<< /Type /Page /Parent %d 0 R /MediaBox [0 0 612 792] "
                 "/Resources << /Font << /F1 %d 0 R /F2 %d 0 R >> >> "
                 "/Contents %d 0 R >>"%(parent_id,f1,f2,cid)).encode())
        page_ids.append(pid)
    kids=" ".join("%d 0 R"%p for p in page_ids)
    pages_id=add(("<< /Type /Pages /Count %d /Kids [%s] >>"%(len(page_ids),kids)).encode())
    assert pages_id==parent_id, (pages_id,parent_id)
    info_id=add(("<< /Title (%s) /Producer (stdlib-fallback) >>"%esc(title).decode('latin-1')).encode('latin-1'))
    cat_id=add(("<< /Type /Catalog /Pages %d 0 R >>"%pages_id).encode())
    # assemble
    out=bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets=[0]*(len(objs)+1)
    for i,body in enumerate(objs,start=1):
        offsets[i]=len(out)
        out+=("%d 0 obj\n"%i).encode()+body+b"\nendobj\n"
    xref=len(out)
    out+=("xref\n0 %d\n"%(len(objs)+1)).encode()
    out+=b"0000000000 65535 f \n"
    for i in range(1,len(objs)+1):
        out+=("%010d 00000 n \n"%offsets[i]).encode()
    out+=("trailer\n<< /Size %d /Root %d 0 R /Info %d 0 R >>\nstartxref\n%d\n%%%%EOF"
          %(len(objs)+1,cat_id,info_id,xref)).encode()
    return bytes(out)

def main():
    total=0
    for src_dir,out_dir in DOC_SETS:
        out_dir.mkdir(parents=True,exist_ok=True)
        for src in sorted(src_dir.glob("*.md")):
            lay=Layout()
            render(src.read_text(encoding="utf-8"),lay)
            pdf=build_pdf(lay.pages,src.stem)
            (out_dir/(src.stem+".pdf")).write_bytes(pdf)
            total+=1
    print("Rendered %d PDFs (stdlib fallback)."%total)

if __name__=="__main__":
    main()
