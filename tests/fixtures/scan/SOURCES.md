# Public Scan-to-BIM fixtures (capture validation)

The reality-capture accuracy validation (ADR 0004 — validate on public data, no job site) runs against
a **small** real point-cloud subset placed here. It is **opt-in** (`pytest -m slow`) and **not** part of
the CI gate; the synthetic tests in `tests/capture/` cover the pipeline logic deterministically and
offline. This run produces the documented registration / detection numbers for the phase exit report.

## Layout the slow test expects
Pairs of point clouds named so the loader can match them:

```
tests/fixtures/scan/<area>_source.ply   # the as-planned / reference cloud (or BIM-sampled surface)
tests/fixtures/scan/<area>_target.ply   # the as-built capture to register onto it
```

(`*src*.ply` / `*tgt*.ply` also match.) `tests/capture/test_capture_public_data.py` registers each pair
and asserts the spec gates (fitness > 0.6, inlier_rmse < 3 cm).

## Where to get a subset (pick one, keep it small)
- **SLABIM** — SLAM-BIM Scan-to-BIM dataset — https://arxiv.org/abs/2502.16856 (see its repo for download).
- **As-built BIM reconstruction benchmark** — https://www.sciencedirect.com/science/article/abs/pii/S0926580525001360
- **S3DIS** — one Area, downsampled — http://buildingparser.stanford.edu/dataset.html
- **ScanNet** — one scene — http://www.scan-net.org/ (requires the data-use agreement).

Export a single room/area to two `.ply` clouds (e.g. one decimated as the reference, one as the capture
with a known offset), or use a provided as-planned/as-built pair, and drop them here with the names above.

## Committing
Do **not** commit the bulk download (`.gitignore` in this folder ignores `*.ply` / `*.pcd` / `*.npy`).
If a single decimated slice is small (≲ a few MB) and license permits redistribution, you may force-add
just that slice (`git add -f`) and record its provenance + license below.

| file | dataset | license | notes |
|------|---------|---------|-------|
| _(none committed yet)_ | | | bulk fetched locally per the links above |
