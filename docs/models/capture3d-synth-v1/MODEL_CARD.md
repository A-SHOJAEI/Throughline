# Model Card — capture3d-synth-v1 (3D point-cloud segmentation)

## Overview
PointNet-style per-point semantic segmenter over construction point clouds, the baseline backbone of the Throughline reality-capture pipeline (Phase G2).

## Training data
Synthetic-from-BIM (`scheduling_platform.synthdata`) — labeled point clouds sampled from public buildingSMART IFC models (CC BY 4.0). **Synthetic-only**: real-site generalization improves with fine-tuning on S3DIS/ScanNet/SLABIM (post-agreement) and real field data post-launch.

## Held-out metrics (achieved, this run)
- mean IoU: **0.2459**
- overall accuracy: **0.5764**
- classes: IfcWall, IfcSlab, IfcBeam, IfcColumn, IfcFooting, IfcMember, IfcPipeSegment, IfcBuildingElementProxy, other
- IFC files: 9, seed 0

## Intended use & limitations
Decision-support detection feeding the geometric coverage + the human-reviewed progress loop (ADR 0004/0005) — never an autonomous credit. Trained on synthetic geometry; construction-state labels are synthetic. Not a SOTA-CV claim; a reproducible, honestly-scoped baseline that real-data fine-tuning must beat (non-regression gate).
## License
PolyForm Noncommercial 1.0.0 (weights derived from synthetic + CC BY 4.0 IFC; free for noncommercial use, commercial by contact — shojaei@vt.edu).
