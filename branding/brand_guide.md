# Imara Credit — brand guide

Fictional lender used for the portfolio dashboards. "Imara" means strong / stable in Swahili.
Logo: an impala-style antelope head (alert, quick, sure-footed).

## Files
| File | Use |
|---|---|
| `imara_logo.png` | Full logo (mark + wordmark), transparent. Dashboard header. |
| `imara_mark.png` | Antelope mark only, transparent. Small corners, favicon, API docs. |
| `*.svg` | Editable sources. |

## Colours
| Role | Name | Hex | Use |
|---|---|---|---|
| Brand | Imara Indigo | `#2F3A8F` | Logo, titles, neutral bars (counts, volume) |
| Brand light | Dusk Indigo | `#7C86C9` | Secondary bars, highlights |
| Brand tint | Mist | `#E6E8F6` | Light fills, KPI card backgrounds |
| Accent | Horn Sand | `#C99A4B` | Logo horns only; sparingly elsewhere |
| Risk | Sienna | `#D2642B` | Default-rate lines and marks |
| Risk scale | Sienna ramp | `#FDEFE3` → `#F8C9A0` → `#EE9A5C` → `#D2642B` → `#9C3D16` | Colour by default rate (darker = riskier) |
| Text | Ink | `#1E2030` | Body text, numbers |
| Text muted | Slate | `#6B6F80` | Labels, axis text |
| Lines | Fog | `#E3E4EA` | Gridlines, borders |
| Background | Paper | `#F7F7FA` | Dashboard background |

Rules:
- Indigo = volume ("how much"), sienna = risk ("how bad"). Never swap them.
- Blue vs orange stays readable for colour-blind viewers; no red-vs-green meaning anywhere.
- Font: Tableau Book / Tableau Semibold (ships with Tableau Public).

## Tableau palettes (added to `~/Documents/My Tableau Repository/Preferences.tps`)
- **Imara Credit (Brand)** — discrete, for categories
- **Imara Credit (Risk)** — sequential, for Default Rate on Color
- **Imara Credit (Volume)** — sequential, for loan counts / amounts on Color

Backup of the original file: `Preferences.tps.bak-2026-11-23`. Restart Tableau to see them.
