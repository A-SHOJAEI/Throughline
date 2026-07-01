"""Driver attribution: the simulator must name the activities/paths that drive the P80.

On a network with one dominant path, that path's activities rank top; on balanced parallel paths,
contributions are shared. (Unmarked: `attribution` is not a registered pytest marker.)

RED until scheduling_platform.sra is implemented.
"""
from __future__ import annotations

from _sra import RT, build_network
from scheduling_platform import sra


def test_attribution_ranks_the_dominant_path_top():
    # A1->A2->A3 (long, high-variance) and B (short) both feed END. The A-path drives completion.
    proj, a = build_network(
        [("A1", 10), ("A2", 10), ("A3", 10), ("B", 2), ("END", 0)],
        [("A1", "A2", RT.FS, 0), ("A2", "A3", RT.FS, 0), ("A3", "END", RT.FS, 0),
         ("B", "END", RT.FS, 0)],
    )
    dists = {
        a["A1"].id: sra.Triangular(8, 10, 16),
        a["A2"].id: sra.Triangular(8, 10, 16),
        a["A3"].id: sra.Triangular(8, 10, 16),
        a["B"].id: sra.Triangular(1, 2, 3),
        a["END"].id: sra.Empirical((0,)),
    }
    res = sra.simulate(proj, dists, n=10_000, seed=3)

    ranked = [d.activity_id for d in res.drivers]
    assert set(ranked[:3]) == {a["A1"].id, a["A2"].id, a["A3"].id}
    assert ranked.index(a["B"].id) >= 3  # the short off-path activity is not a top driver


def test_balanced_parallel_paths_share_attribution():
    # Two symmetric parallel paths -> comparable total driver contribution per side.
    proj, a = build_network(
        [("L1", 10), ("L2", 10), ("R1", 10), ("R2", 10), ("END", 0)],
        [("L1", "L2", RT.FS, 0), ("L2", "END", RT.FS, 0),
         ("R1", "R2", RT.FS, 0), ("R2", "END", RT.FS, 0)],
    )
    dists = {a[c].id: sra.Triangular(8, 10, 14) for c in ("L1", "L2", "R1", "R2")}
    dists[a["END"].id] = sra.Empirical((0,))
    res = sra.simulate(proj, dists, n=12_000, seed=5)

    score = {d.activity_id: d.score for d in res.drivers}
    left = score[a["L1"].id] + score[a["L2"].id]
    right = score[a["R1"].id] + score[a["R2"].id]
    assert abs(left - right) <= 0.4 * max(left, right)  # neither side dominates
