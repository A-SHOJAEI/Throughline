# Model Card — capture3d-rohbau-v1

A 3D point-cloud semantic segmenter for **shell-construction (Rohbau) sites** — the richest
construction-element vocabulary in the capture lane. It supplies per-element predictions to the
engine's `capture.detect(..., classifier=...)` seam (ADR 0004) as **decision-support** for the M5
reality-capture loop; it never writes the schedule.

## Training data
- **Dataset:** Rohbau3D — terrestrial-LiDAR scans of high-rise shell-construction sites (Rauch et al.,
  *Nature Scientific Data* 2025, doi:10.1038/s41597-025-05827-7). License **CC-BY 4.0**.
- **Task:** 18-class point-wise semantic segmentation: `None` (background), Ceiling, Slanted Ceiling,
  Ceiling Cutout, Floor, Wall, Drywall, Wall Cutout, Parapet, Beam, Column, Staircase, Window Cutout,
  Window, Door Rough Opening, Facade Element, Elevator Doors, TGA (building services).
- **Split (no leakage):** **site-disjoint** — train = 413 scenes; held-out val/test = entire sites
  02 / 09 / 12 (87 scenes). The model never sees a held-out *building*, so the metric reflects
  generalization to unseen sites (a random/in-site split would score materially higher).
- **Preprocessing:** 2 cm voxel grid + chunking (raw scenes reach ~27 M points); 9-channel input
  (coord + colour + normal).

## Held-out metrics (achieved, seed 0, TTA)
- **Test mIoU 0.5840** / mean-accuracy 0.7053 / overall-accuracy **0.9223** over the 18 classes on the
  site-disjoint held-out test (the first published Rohbau3D segmentation result).
- **SOTA-grade on structural/shell classes:** Floor 0.935, Wall 0.914, Staircase 0.838, Window 0.680,
  Window-Cutout 0.601, Beam 0.595, Column 0.521. allAcc 0.92 ⇒ the vast majority of points are
  classified correctly; the mIoU gap is driven by **rare/thin classes** (Parapet 0.060,
  Facade-Element 0.002) that barely appear on any one held-out site.
- Beats the committed synthetic-only 3D baseline (capture3d-synth-v1, 0.2459) by a wide margin; the two
  are NOT class-for-class comparable (18-class Rohbau3D construction-shell vs 9-class synthetic IFC) —
  the contrast reflects the real-vs-synthetic and richer-vocabulary leap, not a same-benchmark delta.

## Intended use & limitations
- **Decision-support detection only.** Predictions confirm/aggregate element presence through the
  `detect_bridge` → `capture.detect` seam under human review; never autonomous schedule credit.
- **Vocabulary fit:** uniquely covers windows, doors, stairs, parapets/railings and rough openings —
  exactly the construction elements the 9-class baseline folded into `other`.
- **Limitations (honest):** trained on German high-rise shell-construction sites — field generalization
  to other geographies/structure types is a post-launch activity. Rare/thin classes are weak (see
  above). The reported number is a single training run on one dataset; it is an honestly-scoped
  baseline, not a field-validated guarantee.

## License
- **Code & this card:** PolyForm Noncommercial 1.0.0 (commercial use by contact — shojaei@vt.edu).
- **Weights:** derived from the CC-BY-4.0 Rohbau3D dataset. Not committed to git (`docs/models/**/*.pt`
  is ignored); distributed via the model hub / release attachment (see the publish guide). The
  reproducibility checksum is skipped when the weights file is absent (fresh clone), by design.
