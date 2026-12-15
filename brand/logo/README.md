# Address API logo

The chosen logo is **Two countries, solid** (`concept-3r-solid-*`): Australia and New Zealand as solid shapes.
New Zealand is drawn about 1.7 times true scale and the Tasman is narrowed, so both countries read in a square.

## Which file to use

| Where | File |
| --- | --- |
| Website header, docs header, documents (light ground) | `concept-3r-solid-lockup.svg` |
| The same on a dark ground | `concept-3r-solid-lockup-on-dark.svg` |
| One-colour print, stamps, engraving | `concept-3r-solid-lockup-black.svg`, `concept-3r-solid-lockup-white.svg` |
| Mark alone at 48px or larger | `concept-3r-solid-mark.svg` (`-on-dark`, `-black`, `-white`) |
| Favicon, and any use at 32px or smaller | `concept-3r-solid-favicon.svg` (`-on-dark`, `-black`, `-white`) |
| App icon, avatar, anywhere that needs a filled square | `concept-3r-tile-mark.svg`; at 32px or smaller `concept-3r-tile-favicon.svg` |

The favicon files are a separate, simpler cut: fewer points, no Tasmania or Stewart Island, and a heavier New Zealand.
Do not scale the full mark below 48px; switch to the favicon cut.

The tile is for app icons only. It is not the favicon: at 16px its padding makes the countries too small.

## Lockup files

`concept-3r-solid-lockup*.svg` have the wordmark **outlined as paths**, so they render without any font.
The glyphs are Manrope ExtraBold (800), set at 25 units on a 48-unit-high canvas with -0.4 tracking. Kerning pairs were not applied.
`concept-3r-solid-lockup*-text.svg` are the originals with the wordmark as live text; they need Manrope loaded.

In a web page, set the wordmark as live text beside the mark: "Address API" in Manrope 800, letter-spacing -0.015em,
with "API" in the logo blue.

## Colours

| Use | Value |
| --- | --- |
| Logo blue, on light grounds | `#1d4ed8` |
| Logo blue, on dark grounds | `#60a5fa` |
| Wordmark "Address" on light | `#17221a` (the design system's `foreground`) |
| Wordmark "Address" on dark | `#ffffff` |
| One-colour | `#000000` or `#ffffff` |

`#1d4ed8` on white is 6.7:1. `#60a5fa` on the design system's dark ground `#0f1611` is 7.2:1.
Do not put `#1d4ed8` on a dark ground or `#60a5fa` on a light one.

## Clear space and minimum size

- **Clear space:** keep a quarter of the mark's width free on every side of the mark or lockup, as the group's other marks do.
- **Mark:** no smaller than 16px, and use the favicon cut from 32px down.
- **Lockup:** no smaller than 20px high (about 85px wide). Below that, use the mark alone.
- Do not recolour, outline, rotate or stretch the mark, move New Zealand, or set the wordmark in another font.

## Other files

`archive/` holds the concepts that were not chosen (`concept-1-*`, `concept-2-*`, `concept-3-*`, `concept-3r-tick-*`) and the tile's lockups. They are kept for reference only. Their lockups still have the wordmark as live text.
