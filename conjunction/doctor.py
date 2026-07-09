from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

from conjunction.models import CdmEvent, GateFinding, ManeuverPlan, Scenario
from conjunction.planner import parse_iso


def _in_contact_window(ts: datetime, scenario: Scenario) -> bool:
    for window in scenario.contact_windows:
        start = parse_iso(window.start)
        end = parse_iso(window.end)
        if start <= ts <= end:
            return True
    return False


def _covariance_positive_definite(matrix: list[list[float]]) -> bool:
    if len(matrix) < 2:
        return True
    a, b = matrix[0][0], matrix[0][1]
    c, d = matrix[1][0], matrix[1][1]
    det = a * d - b * c
    trace = a + d
    return det > 0 and trace > 0


def evaluate_maneuver_gates(scenario: Scenario) -> list[GateFinding]:
    findings: list[GateFinding] = []
    plan = scenario.maneuver_plan
    if plan is None:
        return findings

    # M01
    if plan.delta_v_mps > scenario.delta_v_reserve_mps:
        findings.append(
            GateFinding(
                gate_id="M01",
                category="maneuver",
                severity="FAIL",
                action="HOLD",
                message="Delta-v exceeds reserve budget",
                observed=plan.delta_v_mps,
                threshold=scenario.delta_v_reserve_mps,
            )
        )

    burn_start = parse_iso(plan.start)
    burn_end = parse_iso(plan.end)

    # M02
    if not (_in_contact_window(burn_start, scenario) and _in_contact_window(burn_end, scenario)):
        findings.append(
            GateFinding(
                gate_id="M02",
                category="maneuver",
                severity="FAIL",
                action="HOLD",
                message="Burn window outside licensed contact pass",
                observed=f"{plan.start}..{plan.end}",
                threshold="contact window",
            )
        )

    # M03
    active = set(plan.thrusters)
    for pair in scenario.exclusive_pairs:
        if len(active.intersection(pair)) > 1:
            findings.append(
                GateFinding(
                    gate_id="M03",
                    category="maneuver",
                    severity="FAIL",
                    action="NO-GO",
                    message=f"Exclusive thruster pair violated: {pair}",
                    observed=list(active),
                    threshold=pair,
                )
            )

    # M04
    if plan.version != scenario.partition_version:
        findings.append(
            GateFinding(
                gate_id="M04",
                category="maneuver",
                severity="FAIL",
                action="HOLD",
                message="Maneuver plan version skew vs fleet partition",
                observed=plan.version,
                threshold=scenario.partition_version,
            )
        )

    # M05
    upload_deadline = parse_iso(plan.ephemeris_upload_deadline)
    tca_buffer = timedelta(hours=scenario.tca_buffer_hours)
    if upload_deadline > burn_start - tca_buffer:
        findings.append(
            GateFinding(
                gate_id="M05",
                category="maneuver",
                severity="WARN",
                action="ESCALATE",
                message="Ephemeris upload deadline too close to burn window",
                observed=plan.ephemeris_upload_deadline,
                threshold=scenario.tca_buffer_hours,
            )
        )

    return findings


def evaluate_conjunction_gates(scenario: Scenario, cdm: CdmEvent) -> list[GateFinding]:
    findings: list[GateFinding] = []
    plan = scenario.maneuver_plan
    tca = parse_iso(cdm.tca)
    combined_hbr = cdm.hard_body_primary_km + cdm.hard_body_secondary_km

    # C01
    if cdm.miss_distance_km < scenario.miss_km_threshold:
        action = "MANEUVER" if plan else "ESCALATE"
        findings.append(
            GateFinding(
                gate_id="C01",
                category="conjunction",
                severity="FAIL",
                action=action,
                message="Miss distance below screening threshold",
                observed=cdm.miss_distance_km,
                threshold=scenario.miss_km_threshold,
            )
        )

    # C02
    if cdm.collision_probability > scenario.pc_threshold:
        findings.append(
            GateFinding(
                gate_id="C02",
                category="conjunction",
                severity="FAIL",
                action="ESCALATE",
                message="Collision probability above threshold",
                observed=cdm.collision_probability,
                threshold=scenario.pc_threshold,
            )
        )

    # C03
    age = cdm.tle_age_hours or _object_tle_age(scenario, cdm.secondary)
    if age > scenario.max_age_hours:
        findings.append(
            GateFinding(
                gate_id="C03",
                category="conjunction",
                severity="FAIL",
                action="HOLD",
                message="Ephemeris/TLE catalog entry is stale",
                observed=age,
                threshold=scenario.max_age_hours,
            )
        )

    # C04
    if not _covariance_positive_definite(cdm.covariance):
        findings.append(
            GateFinding(
                gate_id="C04",
                category="conjunction",
                severity="FAIL",
                action="HOLD",
                message="CDM covariance is not positive-definite",
                observed=cdm.covariance,
                threshold="PD matrix",
            )
        )

    # C05
    if combined_hbr > cdm.miss_distance_km:
        findings.append(
            GateFinding(
                gate_id="C05",
                category="conjunction",
                severity="FAIL",
                action="HOLD",
                message="Hard-body radii exceed reported miss distance",
                observed=combined_hbr,
                threshold=cdm.miss_distance_km,
            )
        )

    # C06 — only relevant when conjunction screening already failed
    needs_maneuver = cdm.miss_distance_km < scenario.miss_km_threshold
    horizon = timedelta(hours=scenario.tca_buffer_hours)
    if needs_maneuver and plan and (tca - parse_iso(plan.end)) > horizon:
        findings.append(
            GateFinding(
                gate_id="C06",
                category="conjunction",
                severity="FAIL",
                action="ESCALATE",
                message="TCA outside maneuver execution horizon",
                observed=cdm.tca,
                threshold=scenario.tca_buffer_hours,
            )
        )
    elif needs_maneuver and not plan:
        findings.append(
            GateFinding(
                gate_id="C06",
                category="conjunction",
                severity="FAIL",
                action="ESCALATE",
                message="TCA within past horizon without maneuver plan",
                observed=cdm.tca,
                threshold="now",
            )
        )

    # C07
    if cdm.relative_speed_mps > scenario.closing_speed_cap_mps:
        findings.append(
            GateFinding(
                gate_id="C07",
                category="conjunction",
                severity="WARN",
                action="ESCALATE",
                message="High-energy conjunction closing speed",
                observed=cdm.relative_speed_mps,
                threshold=scenario.closing_speed_cap_mps,
            )
        )

    return findings


def _object_tle_age(scenario: Scenario, object_id: str) -> float:
    for obj in scenario.objects:
        if obj.get("id") == object_id:
            return float(obj.get("tle_age_hours", 0.0))
    return 0.0


def rollup_decision(
    findings: list[GateFinding], *, maneuver_executed: bool
) -> tuple[str, list[GateFinding]]:
    rollup: list[GateFinding] = []
    actions = {f.action for f in findings}
    severities = {f.severity for f in findings}

    if "NO-GO" in actions or any(
        f.severity == "FAIL" and f.gate_id == "M03" for f in findings
    ):
        decision = "NO-GO"
        rollup.append(
            GateFinding(
                gate_id="R01",
                category="rollup",
                severity="FAIL",
                action="NO-GO",
                message="Fleet decision NO-GO — blocking gate fired",
            )
        )
    elif maneuver_executed and not any(f.severity == "FAIL" for f in findings):
        decision = "MANEUVER_SUCCESS"
        rollup.append(
            GateFinding(
                gate_id="R04",
                category="rollup",
                severity="PASS",
                action="MANEUVER_SUCCESS",
                message="Maneuver executed; post-screen gates pass",
            )
        )
    elif "ESCALATE" in actions or "HOLD" in actions or severities.intersection({"FAIL", "WARN"}):
        decision = "HOLD"
        rollup.append(
            GateFinding(
                gate_id="R02",
                category="rollup",
                severity="WARN",
                action="HOLD",
                message="Human review required — escalate/hold gates active",
            )
        )
    else:
        decision = "MISS"
        rollup.append(
            GateFinding(
                gate_id="R03",
                category="rollup",
                severity="PASS",
                action="MISS",
                message="No maneuver required — all gates pass",
            )
        )

    return decision, rollup


def simulate_post_maneuver_miss(cdm: CdmEvent, plan: ManeuverPlan | None) -> float:
    if plan is None:
        return cdm.miss_distance_km
    uplift = plan.delta_v_mps * 0.75
    return cdm.miss_distance_km + uplift


def doctor_receipt(receipt: dict[str, Any]) -> dict[str, Any]:
    findings = receipt.get("findings", [])
    failed = [f for f in findings if f.get("severity") == "FAIL"]
    warned = [f for f in findings if f.get("severity") == "WARN"]
    return {
        "run_id": receipt.get("run_id"),
        "scenario_id": receipt.get("scenario_id"),
        "decision": receipt.get("decision"),
        "failed": len(failed),
        "warned": len(warned),
        "total": len(findings),
        "findings": findings,
    }
