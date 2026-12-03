# DESIGN_SYSTEM.md — Meridian FP&A Command Center

> Extracted live from the sibling **FundOps portal** ("Summit Harbor — Fund Operations Hub",
> `the sibling Fund Ops demo`) via DOM/computed-style inspection
> on 2026-07-27. Meridian must read as a **sibling** of this app: same shell, same tokens,
> same card/chart language. This file is the source of truth for Phase 4's UI.

---

## 1. Framework & Architecture (match this)

- **Frontend:** **React single-page app, built with Vite.** Confirmed via a single hashed
  bundle (`/assets/index-*.js`), a `#root` mount node, and React Fiber on the root.
- **Styling:** utility-class CSS in the **Tailwind** idiom — the entire palette maps to
  Tailwind's default scale (gray/violet/green/red/amber). Two stylesheets total.
- **No SSR / Next.js**, no Vue, no Dash/Streamlit. It is a client-rendered SPA served as
  static assets by the Databricks App, talking to a backend for data.
- **Implication for Meridian:** build a **React + Vite + Tailwind** SPA, served by a thin
  backend (Flask/FastAPI or Node) that proxies queries to the serverless SQL warehouse and
  Genie/agent endpoints. This matches FundOps and keeps OAuth handling in the App runtime.

## 2. Color Tokens

All values observed as `rgb()`; hex equivalents given for use in Tailwind config / CSS vars.

### Neutrals (gray scale — Tailwind `gray`)
| Token | RGB | Hex | Usage |
|---|---|---|---|
| `--gray-900` | `17, 24, 39` | `#111827` | Primary text, headings, KPI values |
| `--gray-800` | `31, 41, 55` | `#1F2937` | Strong text |
| `--gray-700` | `55, 65, 81` | `#374151` | Body text |
| `--gray-600` | `75, 85, 99` | `#4B5563` | Nav item text (resting), secondary text |
| `--gray-500` | `107, 114, 128` | `#6B7280` | Muted labels |
| `--gray-400` | `156, 163, 175` | `#9CA3AF` | Faint labels, uppercase eyebrows, disabled |
| `--gray-200` | `229, 231, 235` | `#E5E7EB` | Borders, dividers, card outline |
| `--gray-100` | `243, 244, 246` | `#F3F4F6` | Subtle fills |
| `--gray-50`  | `249, 250, 251` | `#F9FAFB` | Table row / panel backgrounds |
| **app bg**   | `246, 247, 249` | `#F6F7F9` | Page background (body) |
| **surface**  | `255, 255, 255` | `#FFFFFF` | Sidebar, cards, top bar |

### Accent (violet — Tailwind `violet`) — the brand color
| Token | RGB | Hex | Usage |
|---|---|---|---|
| `--violet-600` | `124, 58, 237` | `#7C3AED` | **Primary** — active nav border, primary buttons, brand |
| `--violet-700` | `109, 40, 217` | `#6D28D9` | Primary hover |
| `--violet-800` | `91, 33, 182` | `#5B21B6` | Active-nav text, ghost-button text |
| `--violet-100` | `237, 233, 254` approx | `#EDE9FE` | Active-nav background wash (`#F5F3FF` observed as `245,243,255`) |
| `--violet-50`  | `245, 243, 255` | `#F5F3FF` | Active-nav row background |
| `--violet-200` | `221, 214, 254` | `#DDD6FE` | Ghost/secondary button border |

### Semantic (status)
| Token | RGB | Hex | Meaning |
|---|---|---|---|
| `--green-600` | `22, 163, 74` | `#16A34A` | Positive / favorable / "up good" (KPI value up) |
| `--red-600`   | `220, 38, 38` | `#DC2626` | Negative / unfavorable / breach / escalated |
| `--amber-600` | `217, 119, 6` | `#D97706` | Caution / warning / pending (heavy use in pills & fills) |
| `--amber-500` | `245, 158, 11` | `#F59E0B` | Secondary amber |

Semantic **soft fills** use the same hue at low alpha (observed): amber `rgba(217,119,6,0.09–0.13)`,
green `rgba(22,163,74,0.09)`, red `rgba(220,38,38,0.09)`. Use `~9%` alpha of the hue for pill
backgrounds and highlight rows.

> **Meridian nuance:** FundOps colors "up" green and "down" red on NAV. Meridian is an
> **expense** app — a rising expense ratio is *bad*. Keep the palette identical but invert the
> *semantic mapping*: expense ratio **up vs. plan → red**, **favorable/under plan → green**,
> pending/estimate → amber. Never introduce new hues; only remap meaning.

## 3. Typography

- **Sans (UI):** `Inter, -apple-system, "system-ui", "Segoe UI", Roboto, sans-serif`
- **Mono (numbers / SQL / lineage):** `ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, "Liberation Mono", "Courier New", monospace`
- **Base size:** `16px` on body.

| Role | Size | Weight | Color | Notes |
|---|---|---|---|---|
| Page title (top-bar `h1`) | 16px | 700 | `#111827` | Compact, not oversized |
| Section heading (`h2`) | 16px | 600 | `#111827` | Card/section titles |
| KPI value | 24px | 700 | semantic or `#111827` | Tabular, prominent |
| KPI label / eyebrow | ~11–12px | 600 | `#9CA3AF` | **UPPERCASE**, letter-spaced |
| Nav item | 14px | 400 (500 active) | `#4B5563` (active `#5B21B6`) | |
| Table header | ~11–12px | 600 | `#9CA3AF` | **UPPERCASE**, letter-spaced |
| Small button / chip | 12px | 600 | varies | |
| Numbers / bps / SQL | inherit | — | — | **Monospace** for all financial figures & code |

**Rule:** every financial figure (dollars, %, **bps**) renders in the mono stack for alignment.
Basis-point framing is pervasive — show `bps` suffix in a muted `#9CA3AF`.

## 4. Layout & Shell

- **Two-zone shell:** fixed **left sidebar (256px)** + fluid main content.
- **Sidebar:** white (`#FFFFFF`), full height, no shadow, no border-radius. Contents top→bottom:
  1. **Brand block** — "FundOps" wordmark + "Powered by Databricks" subtitle. (Meridian:
     "Meridian FP&A" + "Powered by Databricks".)
  2. **Grouped nav** with **uppercase section labels** (`#9CA3AF`, letter-spaced): e.g.
     `FUND OPERATIONS`, `REPORTING`, `GOVERNANCE`. Each group holds text+icon buttons.
  3. **AI assistant launcher** ("Ask FundOps AI" → Meridian: "Ask Meridian").
  4. **User chip** at the bottom — initials avatar + name + role ("Office of the CFO").
- **Nav item:** full-width flex button, `padding: 8px 16px 8px 20px`, `gap: 12px`, icon + label,
  height ~36px. **Resting:** transparent bg, `#4B5563` text. **Active:** bg `#F5F3FF`, text
  `#5B21B6`, weight 500, **`border-left: 2px solid #7C3AED`** (the signature active marker),
  no border-radius.
- **Top bar (banner):** page `h1` + contextual subtitle (e.g. "Morning View · All Funds") +
  a "Live · Lakeflow" status chip on the left; action cluster on the right (AI-model selector,
  Feedback, Take-a-tour, Demo talk track).
- **Main content:** `padding: 24px`, page background `#F6F7F9`, no max-width cap (fluid).
  Content organized as a KPI strip → primary data section → supporting detail panels.
- **Footer:** confidential line + "Powered by Databricks Data Intelligence Platform".

## 5. Components

### Card (KPI tile & section container)
The canonical surface — use everywhere:
- `background: #FFFFFF`
- `border: 1px solid #E5E7EB`
- `border-radius: 12px`
- `box-shadow: 0 1px 2px 0 rgba(16,24,40,0.06), 0 1px 3px 0 rgba(16,24,40,0.05)` (subtle, 2-layer)
- `padding: 16px`

### KPI tile (inside card)
- Uppercase eyebrow label (`#9CA3AF`, 11–12px, 600) → big value (24px/700, semantic color) →
  delta line (small, with ▲/▼ glyph, semantic color) → optional context subtext (muted).
- KPI strip = a row of these tiles (FundOps shows 6 across).

### Buttons
| Variant | Background | Text | Border | Radius | Padding | Size/Weight |
|---|---|---|---|---|---|---|
| **Primary** | `#7C3AED` | white | none | 8px | `6px 12px` | 12px / 600 |
| **Ghost/secondary** | transparent | `#5B21B6` | `1px solid #DDD6FE` | 8px | `6px 10px` | 12px |
| **Neutral chip** (e.g. model selector) | transparent | `#9CA3AF` | `1px solid #E5E7EB` | 8px | `6px 10px` | 12px |

### Status pills
Soft-fill hue at ~9% alpha + solid hue text; small radius; uppercase or sentence-case label.
Map: **Clean/Favorable → green**, **Pending/Estimate/Warning → amber**, **Escalated/Breach/Over-plan → red**.

### Data table
- Uppercase, letter-spaced, `#9CA3AF` column headers (11–12px/600).
- Rows are clickable (FundOps: "click a row to inspect lineage"); zebra/hover via `#F9FAFB`.
- Numeric cells right-aligned, **monospace**, with colored deltas and bps.
- **Glass-box affordance:** clicking a value opens a lineage/trace panel — replicate this for
  Meridian (click a variance → driver query + numbers).

### Charts
- Muted, flat, minimal gridlines; violet as the primary series color, gray for reference/plan
  lines, semantic colors for good/bad. Match the restrained, "governed" aesthetic — no gradients,
  no 3D. (Charting lib not positively identified from DOM; use a lightweight React chart lib —
  e.g. Recharts or ECharts — styled to these tokens.)

## 6. Voice & Motifs (carry into Meridian)

- **"Powered by Databricks"** appears in the brand block and footer.
- **Live-data affordances**: a "Live · Lakeflow" chip signals real, fresh, governed data.
- **Glass box / lineage everywhere**: "Every figure traced from raw feed to displayed value
  via Unity Catalog." Meridian's equivalent: every AI narrative and KPI is click-to-trace.
- **Demo scaffolding baked into the UI**: "Take a tour", "Demo talk track", an AI-model
  selector chip, a "Morning Brief"/summary action. Meridian should include analogous
  "Board Brief" and "Demo talk track" affordances.
- **Confidential footer** with a fictional entity name (FundOps: "Summit Harbor Capital, L.P.").
  Meridian: "Meridian Capital, L.P. — Confidential".

## 7. Tailwind config seed (for Phase 4)

```js
// tailwind.config.js — theme.extend
colors: {
  brand:   { DEFAULT: '#7C3AED', 700: '#6D28D9', 800: '#5B21B6', 200: '#DDD6FE', 100: '#EDE9FE', 50: '#F5F3FF' },
  ink:     { DEFAULT: '#111827', 800: '#1F2937', 700: '#374151', 600: '#4B5563', 500: '#6B7280', 400: '#9CA3AF' },
  surface: '#FFFFFF',
  canvas:  '#F6F7F9',
  hair:    '#E5E7EB',      // hairline borders
  pos:     '#16A34A',
  neg:     '#DC2626',
  warn:    '#D97706',
},
fontFamily: {
  sans: ['Inter','-apple-system','system-ui','Segoe UI','Roboto','sans-serif'],
  mono: ['ui-monospace','SFMono-Regular','Menlo','Monaco','Consolas','monospace'],
},
borderRadius: { card: '12px', ctl: '8px' },
boxShadow: { card: '0 1px 2px 0 rgba(16,24,40,0.06), 0 1px 3px 0 rgba(16,24,40,0.05)' },
```

## 8. Do / Don't

- **Do** reuse the 256px sidebar, the `border-left` violet active marker, the 12px/hairline/soft-shadow
  card, uppercase muted eyebrows, and monospace numerics.
- **Do** keep the palette identical to FundOps; only **remap semantics** for an expense context.
- **Do** put basis points everywhere and keep charts flat and governed-looking.
- **Don't** introduce new brand hues, gradients, heavy shadows, or large rounded corners.
- **Don't** oversize headings — FundOps keeps `h1/h2` at a restrained 16px.

---

### Extraction notes / gaps
- Full-page and viewport screenshots timed out repeatedly (heavy client-side charts stall
  `captureScreenshot`); all tokens above come from **computed-style DOM inspection**, which is
  more precise than pixel-sampling anyway.
- Charting library not positively identified (single minified Vite bundle). Phase 4 will pick a
  token-compatible React chart lib and match the flat, muted style.
- Reference workspace for the live app: `<reference-workspace-host>` (the App is
  served at the `fund-ops-portal-...aws.databricksapps.com` domain).
