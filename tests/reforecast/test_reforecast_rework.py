# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""End-to-end: an approved rework proposal (ADR 0013) re-opens work on the affected activity and pushes the
re-forecast finish LATER, while leaving the contractual baseline and the observed actuals untouched. RED
until `scheduling_platform.rework` exists."""
from __future__ import annotations

import pytest

from _reforecast import chain, prior

from scheduling_platform import capture, reforecast, rework

pytestmark = pytest.mark.golden


def test_approved_rework_extends_finish_baseline_untouched():
    project, codes = chain(n=4, dur=10)                      # baseline finish offset = 40 wd
    actuals = {c: {"pct": 1.0, "actual": 10.0} for c in codes}   # all complete, on baseline
    base = reforecast.reforecast(project, actuals, prior=prior(), n=200, seed=0)

    # a crack found on the last activity's installed element → an approved 60% rework
    store = rework.ReworkStore()
    det = capture.Detection(bim_guid="W-D", state=capture.INSTALLED_DEFECTIVE, quality=0.4,
                            confidence=0.9, defect_class="crack", detected=True)
    p = rework.submit(store, rework.propose_from_detection(
        det, activity_code=codes[-1], project_id=project.id,
        provenance_uri="capture://f", model_version="capture2d-defect-s2ds-v1"))
    rework.approve(store, p.id, approver="pm@site")

    adj = rework.rework_adjusted_actuals(actuals, store, project.id)
    after = reforecast.reforecast(project, adj, prior=prior(), n=200, seed=0)

    assert after.p80 > base.p80                              # rework re-times the finish later
    assert codes[-1] in after.changed_activities            # the re-opened activity is flagged as changed
    # the observed actuals are not mutated, and re-baselining is still a governed multi-approval event
    assert actuals[codes[-1]] == {"pct": 1.0, "actual": 10.0}
    with pytest.raises(reforecast.ReBaselineRequiresApproval):
        reforecast.rebaseline(project, approvals=["only-one"], required=2)
