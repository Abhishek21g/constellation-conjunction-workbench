from __future__ import annotations

from pathlib import Path

from conjunction.doctor import (
    evaluate_conjunction_gates,
    evaluate_maneuver_gates,
    rollup_decision,
)
from conjunction.models import CdmEvent, ContactWindow, ManeuverPlan, Scenario
from conjunction.planner import build_plan, load_cdm, load_scenario
from conjunction.simulator import execute_run_from_paths

ROOT = Path(__file__).resolve().parents[1]


def _scenario(**overrides) -> Scenario:
    base = Scenario(
        scenario_id="test",
        partition_version="1.0",
        delta_v_reserve_mps=2.0,
        contact_windows=[ContactWindow(start="2026-07-09T10:00:00Z", end="2026-07-09T10:15:00Z")],
        exclusive_pairs=[["thruster_a", "thruster_b"]],
        maneuver_plan=ManeuverPlan(
            version="1.0",
            burn_id="b1",
            delta_v_mps=1.0,
            start="2026-07-09T10:02:00Z",
            end="2026-07-09T10:04:00Z",
            thrusters=["thruster_a"],
            ephemeris_upload_deadline="2026-07-09T09:40:00Z",
        ),
        thresholds={
            "miss_km_threshold": 1.0,
            "pc_threshold": 1e-4,
            "max_age_hours": 24.0,
            "tca_buffer_hours": 2.0,
            "closing_speed_cap_mps": 15000.0,
        },
        objects=[{"id": "DEBRIS-42", "tle_age_hours": 8.0}],
    )
    for key, value in overrides.items():
        setattr(base, key, value)
    return base


def _cdm(**overrides) -> CdmEvent:
    data = {
        "primary": "SAT-1",
        "secondary": "DEBRIS-42",
        "tca": "2026-07-09T12:30:00Z",
        "miss_distance_km": 2.0,
        "collision_probability": 1e-6,
        "relative_speed_mps": 8000.0,
        "covariance": [[1.0, 0.0], [0.0, 1.0]],
        "hard_body_primary_km": 0.05,
        "hard_body_secondary_km": 0.03,
        "tle_age_hours": 8.0,
    }
    data.update(overrides)
    return CdmEvent(**data)


def test_m01_delta_v_over_reserve():
    scenario = _scenario(delta_v_reserve_mps=0.5)
    findings = evaluate_maneuver_gates(scenario)
    assert any(f.gate_id == "M01" for f in findings)


def test_m02_burn_outside_contact_window():
    scenario = _scenario(
        contact_windows=[ContactWindow(start="2026-07-09T08:00:00Z", end="2026-07-09T08:10:00Z")]
    )
    findings = evaluate_maneuver_gates(scenario)
    assert any(f.gate_id == "M02" for f in findings)


def test_m03_exclusive_thruster_pair():
    scenario = _scenario(
        maneuver_plan=ManeuverPlan(
            version="1.0",
            burn_id="b1",
            delta_v_mps=0.5,
            start="2026-07-09T10:02:00Z",
            end="2026-07-09T10:03:00Z",
            thrusters=["thruster_a", "thruster_b"],
            ephemeris_upload_deadline="2026-07-09T09:40:00Z",
        )
    )
    findings = evaluate_maneuver_gates(scenario)
    assert any(f.gate_id == "M03" and f.action == "NO-GO" for f in findings)


def test_m04_version_skew():
    scenario = _scenario(partition_version="2.0")
    findings = evaluate_maneuver_gates(scenario)
    assert any(f.gate_id == "M04" for f in findings)


def test_m05_upload_deadline_escalate():
    scenario = _scenario(
        maneuver_plan=ManeuverPlan(
            version="1.0",
            burn_id="b1",
            delta_v_mps=0.5,
            start="2026-07-09T10:02:00Z",
            end="2026-07-09T10:03:00Z",
            thrusters=["thruster_a"],
            ephemeris_upload_deadline="2026-07-09T10:01:00Z",
        )
    )
    findings = evaluate_maneuver_gates(scenario)
    assert any(f.gate_id == "M05" for f in findings)


def test_c01_miss_distance_triggers_maneuver():
    findings = evaluate_conjunction_gates(_scenario(), _cdm(miss_distance_km=0.2))
    assert any(f.gate_id == "C01" and f.action == "MANEUVER" for f in findings)


def test_c01_miss_without_plan_escalates():
    scenario = _scenario(maneuver_plan=None)
    findings = evaluate_conjunction_gates(scenario, _cdm(miss_distance_km=0.2))
    assert any(f.gate_id == "C01" and f.action == "ESCALATE" for f in findings)


def test_c02_pc_threshold():
    findings = evaluate_conjunction_gates(_scenario(), _cdm(collision_probability=0.01))
    assert any(f.gate_id == "C02" for f in findings)


def test_c03_stale_tle():
    findings = evaluate_conjunction_gates(_scenario(), _cdm(tle_age_hours=48.0))
    assert any(f.gate_id == "C03" for f in findings)


def test_c04_bad_covariance():
    findings = evaluate_conjunction_gates(
        _scenario(), _cdm(covariance=[[-1.0, 0.0], [0.0, 1.0]])
    )
    assert any(f.gate_id == "C04" for f in findings)


def test_c05_hard_body_inconsistent():
    findings = evaluate_conjunction_gates(_scenario(), _cdm(miss_distance_km=0.05))
    assert any(f.gate_id == "C05" for f in findings)


def test_c07_high_closing_speed():
    findings = evaluate_conjunction_gates(_scenario(), _cdm(relative_speed_mps=20000.0))
    assert any(f.gate_id == "C07" for f in findings)


def test_r01_no_go_on_thruster_conflict():
    scenario = load_scenario(ROOT / "scenarios/thruster_conflict.yaml")
    cdm = _cdm()
    findings = evaluate_maneuver_gates(scenario) + evaluate_conjunction_gates(scenario, cdm)
    decision, rollup = rollup_decision(findings, maneuver_executed=False)
    assert decision == "NO-GO"
    assert any(f.gate_id == "R01" for f in rollup)


def test_r03_miss_when_clean():
    findings = []
    decision, rollup = rollup_decision(findings, maneuver_executed=False)
    assert decision == "MISS"
    assert any(f.gate_id == "R03" for f in rollup)


def test_r02_hold_on_escalate():
    findings = [
        type("F", (), {"gate_id": "C02", "severity": "FAIL", "action": "ESCALATE"})()
    ]
    decision, rollup = rollup_decision(findings, maneuver_executed=False)
    assert decision == "HOLD"
    assert any(f.gate_id == "R02" for f in rollup)


def test_r04_maneuver_success():
    decision, rollup = rollup_decision([], maneuver_executed=True)
    assert decision == "MANEUVER_SUCCESS"
    assert any(f.gate_id == "R04" for f in rollup)


def test_load_scenario_and_cdm():
    scenario = load_scenario(ROOT / "scenarios/demo_leo_cluster.yaml")
    cdm = load_cdm(ROOT / "fixtures/demo_conjunction.cdm.json")
    assert scenario.scenario_id == "demo_leo_cluster"
    assert cdm.secondary == "DEBRIS-42"


def test_build_plan_manifest_shape():
    scenario = load_scenario(ROOT / "scenarios/demo_leo_cluster.yaml")
    plan = build_plan(scenario, ROOT / "scenarios/demo_leo_cluster.yaml")
    assert plan["scenario_id"] == "demo_leo_cluster"
    assert plan["maneuver_plan"]["burn_id"] == "burn-demo-001"


def test_demo_run_produces_hold_or_maneuver_path():
    run = execute_run_from_paths(
        ROOT / "scenarios/demo_leo_cluster.yaml",
        ROOT / "fixtures/demo_conjunction.cdm.json",
    )
    assert run["receipt"]["decision"] in {"HOLD", "NO-GO", "MANEUVER_SUCCESS", "MISS"}
    assert len(run["receipt"]["findings"]) >= 3


def test_clean_miss_scenario_passes():
    run = execute_run_from_paths(
        ROOT / "scenarios/clean_miss.yaml",
        ROOT / "fixtures/clean_miss.cdm.json",
    )
    assert run["receipt"]["decision"] == "MISS"


def test_maneuver_executed_can_clear_conjunction():
    run = execute_run_from_paths(
        ROOT / "scenarios/demo_leo_cluster.yaml",
        ROOT / "fixtures/demo_conjunction.cdm.json",
        maneuver_executed=True,
    )
    assert run["receipt"]["summary"]["post_maneuver_miss_km"] > 0.45


def test_thruster_conflict_integration():
    run = execute_run_from_paths(
        ROOT / "scenarios/thruster_conflict.yaml",
        ROOT / "fixtures/demo_conjunction.cdm.json",
    )
    assert run["receipt"]["decision"] == "NO-GO"
