# Fonts — IBM Plex superfamily

Throughline uses the **IBM Plex** superfamily:

- **IBM Plex Sans** — UI, headings, body (weights 400 / 500 / 600, italic 400)
- **IBM Plex Mono** — all numeric/data (weights 400 / 500 / 600)
- **IBM Plex Serif** — formal claim/variance narrative documents only (400 / 500, italic 400)

## How it's loaded

Artifacts load Plex from **Google Fonts** (open-source, OFL):

```html
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=IBM+Plex+Sans:ital,wght@0,400;0,500;0,600;0,700;1,400&family=IBM+Plex+Mono:wght@400;500;600&family=IBM+Plex+Serif:ital,wght@0,400;0,500;1,400&display=swap" rel="stylesheet">
```

## ⚠ For production / offline

IBM Plex is OFL-licensed and free to self-host. For a production build or offline use, download the static `.ttf`/`.woff2` files and place them here, then swap the Google Fonts `<link>` for local `@font-face` rules. Sources:
- https://github.com/IBM/plex (official)
- https://www.fontsource.org/fonts/ibm-plex-sans (npm/woff2)

> This folder intentionally ships **no binaries** — the tooling here can't fetch font files from the network. Flagged to the user as a follow-up: drop the `.woff2` files in this folder for a self-contained bundle.
