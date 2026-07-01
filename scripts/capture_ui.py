# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Capture REAL screenshots + a screencast of the React/TS workspace, headless.

Serves the pre-built UI (`ui/dist`) and the in-memory API from ONE FastAPI origin (the UI uses relative
URLs), seeds the demo project (the exact test-harness fixture), mints a JWT into localStorage via the UI's
dev connect-bar keys, then drives headless Chromium (playwright) to screenshot each view and record a
walkthrough video. No Docker/node needed. Outputs to docs/demos/gallery/ui/.

    python scripts/capture_ui.py
"""
from __future__ import annotations

import pathlib
import sys
import threading
import time

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tests" / "api"))

import uvicorn
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

import _api  # the test fixtures: seeded(), mint(), create_app wiring

DIST = ROOT / "ui" / "dist"
OUT = ROOT / "docs" / "demos" / "gallery" / "ui"
PORT = 8899
VIEWS = [  # (nav button label, screenshot name) — the core segments of the product UI
    ("Portfolio", "portfolio"), ("Schedule", "schedule"), ("Forecast & risk", "forecast"),
    ("Flowline", "flowline"), ("Status update", "status_update"), ("Baselines", "baselines"),
    ("Reports", "reports"), ("Narrative", "narrative"),
]


def _rich_seed():
    """A fuller Demo Tower than the 2-activity test fixture: a phased network with a real critical path +
    a branch that carries float, zones for the flowline, and a baseline/narrative/portfolio — so the UI
    views render something substantial. Uses the same InMemoryStore API as the test harness."""
    import datetime as dt
    import uuid
    from scheduling_platform import models as M
    from scheduling_platform.models.enums import RelationshipType as RT

    store = _api.api.InMemoryStore()
    p = M.Project(id=uuid.uuid4(), name="Demo Tower", data_date=dt.date(2026, 6, 1), status="active")
    cal = M.Calendar(id=uuid.uuid4(), project=p, name="cal", workweek_mask=[True] * 7, exceptions=[])
    acts = {}
    for code, name, dur in [("MOB", "Mobilize", 2), ("EXC", "Excavate", 5), ("FND", "Foundations", 8),
                            ("STR", "Structure", 20), ("ENV", "Envelope", 15), ("MEP", "MEP rough-in", 18),
                            ("CX", "Commissioning", 5)]:
        acts[code] = M.Activity(id=uuid.uuid4(), project=p, source_code=code, name=name, duration_days=dur,
                                calendar=cal)
    for pre, suc in [("MOB", "EXC"), ("EXC", "FND"), ("FND", "STR"), ("STR", "ENV"), ("STR", "MEP"),
                     ("ENV", "CX"), ("MEP", "CX")]:
        M.Relationship(id=uuid.uuid4(), project=p, predecessor=acts[pre], successor=acts[suc], type=RT.FS,
                       lag_days=0, calendar=cal)
    store.add_project(p)
    snap = {"activities": [{"code": c, "dur": a.duration_days} for c, a in acts.items()]}
    awaiting, _rejected, ev = _api._narratives()
    ids = {"project": p.id,
           "baseline": store.add_baseline(p.id, status="approved", snapshot=snap),
           "baseline_draft": store.add_baseline(p.id, status="draft", snapshot={"activities": []}),
           "narrative_awaiting": store.add_narrative(p.id, awaiting, evidence=ev)}
    store.add_portfolio_snapshot({"project_id": str(p.id), "name": p.name, "milestone_confidence": 0.78,
                                  "delay_exposure_wd": 9, "productivity_drift": -0.05})
    store.add_portfolio_snapshot({"project_id": str(uuid.uuid4()), "name": "Tower B",
                                  "milestone_confidence": 0.62, "delay_exposure_wd": 14, "productivity_drift": -0.12})
    store.set_locations(p.id, ["Level 1", "Level 2", "Level 3", "Level 4", "Penthouse"])
    return store, ids


def _rich_exec(kind, payload):
    d = dict(_api.stub_executor(kind, payload))
    if kind == "forecast":                              # drivers consistent with the richer network
        d["drivers"] = [{"id": "STR", "name": "Structure", "criticality": 0.91, "score": 0.88},
                        {"id": "MEP", "name": "MEP rough-in", "criticality": 0.74, "score": 0.47},
                        {"id": "FND", "name": "Foundations", "criticality": 0.55, "score": 0.19}]
    return d


def _build_app():
    store, ids = _rich_seed()
    app = _api.api.create_app(store=store, executor=_rich_exec, jwt_secret=_api.TEST_SECRET)

    # DEMO ONLY: the API's production CSP is `default-src 'none'`, which (correctly) forbids a browser from
    # loading any script/style — including the app's own bundle. Relax it to same-origin so the real UI can
    # render for the screenshot capture. This does NOT change the shipped API; it's local to this launcher.
    @app.middleware("http")
    async def _relax_csp(request, call_next):
        resp = await call_next(request)
        resp.headers["content-security-policy"] = (
            "default-src 'self'; script-src 'self' 'unsafe-inline'; "
            "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
            "font-src 'self' https://fonts.gstatic.com data:; img-src 'self' data:; connect-src 'self'")
        return resp

    # serve the built SPA from the same origin: /assets/* static, everything else -> index.html
    app.mount("/assets", StaticFiles(directory=str(DIST / "assets")), name="assets")

    @app.get("/{full_path:path}")
    def _spa(full_path: str):                       # noqa: ARG001 - SPA fallback (API routes matched first)
        return FileResponse(str(DIST / "index.html"))

    return app, ids


def _serve(app):
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=PORT, log_level="warning"))
    threading.Thread(target=server.run, daemon=True).start()
    for _ in range(100):
        try:
            import urllib.request
            if urllib.request.urlopen(f"http://127.0.0.1:{PORT}/healthz", timeout=1).status == 200:
                return server
        except Exception:
            time.sleep(0.1)
    return server


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    app, ids = _build_app()
    _serve(app)
    token = _api.mint(role="owner", projects=[str(ids["project"])])
    base = f"http://127.0.0.1:{PORT}"

    from playwright.sync_api import sync_playwright

    shots = []
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        ctx = browser.new_context(viewport={"width": 1440, "height": 900}, device_scale_factor=2,
                                  record_video_dir=str(OUT), record_video_size={"width": 1440, "height": 900})
        page = ctx.new_page()
        page.on("console", lambda m: print(f"  [console.{m.type}] {m.text[:160]}") if m.type in ("error", "warning") else None)
        page.on("pageerror", lambda e: print(f"  [pageerror] {str(e)[:200]}"))
        page.on("requestfailed", lambda r: print(f"  [reqfailed] {r.url[:80]} {r.failure}"))
        page.goto(base, wait_until="domcontentloaded")
        # inject the dev connect-bar state (token + ids) the UI reads from localStorage, then reload
        page.evaluate(
            """([t, pid, bid, nid]) => {
                localStorage.setItem('tl-token', t); localStorage.setItem('tl-project', pid);
                localStorage.setItem('tl-baseline', bid); localStorage.setItem('tl-narrative', nid);
                localStorage.setItem('tl-theme', 'light');
            }""",
            [token, str(ids["project"]), str(ids["baseline"]), str(ids["narrative_awaiting"])])
        page.reload(wait_until="networkidle")
        time.sleep(2.0)

        for label, name in VIEWS:
            try:
                btn = page.get_by_role("button", name=label, exact=False).first
                btn.click(timeout=5000)
                page.wait_for_load_state("networkidle")
                time.sleep(1.8)                       # let charts/gantt render
                page.screenshot(path=str(OUT / f"{name}.png"), full_page=False)
                shots.append(name)
                print(f"  captured {name}")
            except Exception as exc:
                print(f"  SKIP {name}: {type(exc).__name__} {str(exc)[:80]}")
        video = page.video.path() if page.video else None
        ctx.close()                                   # finalizes the video
        browser.close()

    if video and pathlib.Path(video).exists():
        (OUT / "walkthrough.webm").exists() and (OUT / "walkthrough.webm").unlink()
        pathlib.Path(video).rename(OUT / "walkthrough.webm")
        print(f"  video -> {OUT / 'walkthrough.webm'}")

    # inline-viewable GIF walkthrough assembled from the captured views (renders in a GitHub README)
    try:
        from PIL import Image
        frames = [Image.open(OUT / f"{name}.png").convert("RGB") for _l, name in VIEWS
                  if (OUT / f"{name}.png").exists()]
        if frames:
            w = 1000
            frames = [f.resize((w, int(w * f.height / f.width))) for f in frames]
            frames[0].save(OUT / "walkthrough.gif", save_all=True, append_images=frames[1:],
                           duration=1700, loop=0, optimize=True)
            print(f"  gif -> {OUT / 'walkthrough.gif'} ({len(frames)} frames)")
    except Exception as exc:
        print(f"  gif skipped: {exc}")
    print(f"done: {len(shots)} screenshots -> {OUT}")
    return 0 if shots else 1


if __name__ == "__main__":
    raise SystemExit(main())
