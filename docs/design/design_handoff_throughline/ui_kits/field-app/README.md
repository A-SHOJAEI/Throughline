# Throughline — Field app UI kit

A high-fidelity recreation of the **Throughline mobile field app** — the superintendent's tool for clearing the **low-confidence detection review queue**. When a reality capture (OpenSpace/Reconstruct-class) produces a %-complete estimate below the confidence threshold, it lands here for a human to confirm before it updates the forecast. Image-first, low-typing, offline-capable, large tap targets (≥ 44px).

## Run it
Open `index.html`. It mounts a `<FieldApp />` inside the `IOSDevice` bezel (`ios-frame.jsx` starter). Tap a detection to open it, set the physical state (Verify / Flag rework / Not installed), and the flow advances through the queue. State is in-memory.

## Flow / files
- `field.jsx` — the whole app: `QueueScreen` (offline bar, today's critical count, the review queue), `DetailScreen` (full capture, AI detection card with adjustable %-complete, tri-state confirm), `DoneScreen` (saved-offline confirmation), and the `FieldApp` router. Plus `CaptureFrame`, `OfflineBar`, `FIcon` (Lucide).
- `data.js` — `window.TLF` review-queue mock.
- `ios-frame.jsx` — device bezel starter (status bar, dynamic island, home indicator).

## Design notes
- **Tri-state credit** (from the roadmap): *Verify installed* / *Flag for rework* (defect) / *Not installed* — never a single binary, because installed-but-defective work must not earn full credit.
- **Forecast-only.** Every screen states that a decision triggers a Bayesian re-forecast and **never edits the baseline** — the same claim-safe rule as the web app.
- **Capture imagery is represented by neutral frames**, not fabricated photos: a dark technical gradient with a scan glyph, zone tag, timestamp, and a confidence pill. In a real build these are the actual capture stills — or drop an `<image-slot>` here for the user's own photos.
- **Confidence is always visible** and color-coded (amber below the 0.75 review threshold, green above).
- Tokens come from `../../colors_and_type.css`; numbers are mono/tabular as everywhere in Throughline.
