from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

from conjunction.doctor import (
    evaluate_conjunction_gates,
    evaluate_maneuver_gates,
    rollup_decision,
    simulate_post_maneuver_miss,
)
from conjunction.models import CdmEvent, Receipt, Scenario
from conjunction.planner import load_manifest, load_scenario


def execute_run(
    manifest_path: Path,
    *,
    scenario_path: Path | None = None,
    cdm_path: Path | None = None,
    maneuver_executed: bool = False,
) -> dict[str, Any]:
    manifest = load_manifest(manifest_path)
    scenario_file = scenario_path or Path(manifest["source"])
    scenario = load_scenario(scenario_file)

    if cdm_path is None:
        raise ValueError("cdm path required for run")

    from conjunction.planner import load_cdm

    cdm = load_cdm(cdm_path)
    return _run_screen(scenario, cdm, maneuver_executed=maneuver_executed)


def execute_run_from_paths(
    scenario_path: Path,
    cdm_path: Path,
    *,
    maneuver_executed: bool = False,
) -> dict[str, Any]:
    scenario = load_scenario(scenario_path)
    from conjunction.planner import load_cdm

    cdm = load_cdm(cdm_path)
    return _run_screen(scenario, cdm, maneuver_executed=maneuver_executed)


def _run_screen(
    scenario: Scenario,
    cdm: CdmEvent,
    *,
    maneuver_executed: bool,
) -> dict[str, Any]:
    findings = evaluate_maneuver_gates(scenario)
    findings.extend(evaluate_conjunction_gates(scenario, cdm))

    post_miss = simulate_post_maneuver_miss(cdm, scenario.maneuver_plan)
    if maneuver_executed and scenario.maneuver_plan:
        cdm_after = CdmEvent(
            primary=cdm.primary,
            secondary=cdm.secondary,
            tca=cdm.tca,
            miss_distance_km=post_miss,
            collision_probability=max(cdm.collision_probability / 10, 1e-8),
            relative_speed_mps=cdm.relative_speed_mps,
            covariance=cdm.covariance,
            hard_body_primary_km=cdm.hard_body_primary_km,
            hard_body_secondary_km=cdm.hard_body_secondary_km,
            tle_age_hours=cdm.tle_age_hours,
        )
        findings = evaluate_maneuver_gates(scenario)
        findings.extend(evaluate_conjunction_gates(scenario, cdm_after))

    decision, rollup = rollup_decision(findings, maneuver_executed=maneuver_executed)
    findings.extend(rollup)

    run_id = uuid4().hex[:12]
    receipt = Receipt(
        run_id=run_id,
        scenario_id=scenario.scenario_id,
        decision=decision,  # type: ignore[arg-type]
        findings=findings,
        cdm={
            "primary": cdm.primary,
            "secondary": cdm.secondary,
            "tca": cdm.tca,
            "miss_distance_km": cdm.miss_distance_km,
            "collision_probability": cdm.collision_probability,
            "relative_speed_mps": cdm.relative_speed_mps,
        },
        maneuver_plan=(
            {
                "burn_id": scenario.maneuver_plan.burn_id,
                "delta_v_mps": scenario.maneuver_plan.delta_v_mps,
            }
            if scenario.maneuver_plan
            else None
        ),
        summary={
            "generated_at": datetime.now(UTC).isoformat(),
            "maneuver_executed": maneuver_executed,
            "post_maneuver_miss_km": post_miss if maneuver_executed else None,
            "gate_counts": _count_findings(findings),
        },
    )

    return {
        "receipt": receipt.to_dict(),
        "scenario_id": scenario.scenario_id,
    }


def _count_findings(findings: list[Any]) -> dict[str, int]:
    counts = {"PASS": 0, "WARN": 0, "FAIL": 0}
    for f in findings:
        sev = f.severity if hasattr(f, "severity") else f.get("severity")
        if sev in counts:
            counts[sev] += 1
    return counts


def write_run_artifacts(run_data: dict[str, Any], out_dir: Path) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    receipt_path = out_dir / "receipt.json"
    receipt_path.write_text(json.dumps(run_data["receipt"], indent=2) + "\n")
    summary = {
        "run_id": run_data["receipt"]["run_id"],
        "scenario_id": run_data["scenario_id"],
        "decision": run_data["receipt"]["decision"],
        "summary": run_data["receipt"]["summary"],
    }
    (out_dir / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    return receipt_path
