from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any

import yaml

from conjunction.errors import ManifestError, ScenarioError
from conjunction.models import CdmEvent, ContactWindow, ManeuverPlan, Scenario


def parse_iso(ts: str) -> datetime:
    if ts.endswith("Z"):
        ts = ts[:-1] + "+00:00"
    return datetime.fromisoformat(ts)


def load_scenario(path: Path) -> Scenario:
    raw = yaml.safe_load(path.read_text())
    if not isinstance(raw, dict):
        raise ScenarioError(f"scenario must be a mapping: {path}")

    fleet = raw.get("fleet", {})
    windows = [ContactWindow(**w) for w in fleet.get("contact_windows", [])]
    mp_raw = raw.get("maneuver_plan")
    maneuver = ManeuverPlan(**mp_raw) if mp_raw else None

    return Scenario(
        scenario_id=raw["scenario_id"],
        partition_version=fleet["partition_version"],
        delta_v_reserve_mps=float(fleet["delta_v_reserve_mps"]),
        contact_windows=windows,
        exclusive_pairs=fleet.get("exclusive_pairs", []),
        maneuver_plan=maneuver,
        thresholds=dict(raw["thresholds"]),
        objects=list(raw.get("objects", [])),
        source_path=str(path),
    )


def load_cdm(path: Path) -> CdmEvent:
    text = path.read_text().strip()
    data = json.loads(text) if path.suffix == ".json" else yaml.safe_load(text)
    if not isinstance(data, dict):
        raise ScenarioError(f"CDM must be a mapping: {path}")
    return CdmEvent(
        primary=data["primary"],
        secondary=data["secondary"],
        tca=data["tca"],
        miss_distance_km=float(data["miss_distance_km"]),
        collision_probability=float(data["collision_probability"]),
        relative_speed_mps=float(data["relative_speed_mps"]),
        covariance=data["covariance"],
        hard_body_primary_km=float(data["hard_body_primary_km"]),
        hard_body_secondary_km=float(data["hard_body_secondary_km"]),
        tle_age_hours=float(data.get("tle_age_hours", 0.0)),
    )


def build_plan(scenario: Scenario, scenario_path: Path) -> dict[str, Any]:
    return {
        "scenario_id": scenario.scenario_id,
        "source": str(scenario_path),
        "partition_version": scenario.partition_version,
        "objects": scenario.objects,
        "thresholds": scenario.thresholds,
        "maneuver_plan": (
            {
                "version": scenario.maneuver_plan.version,
                "burn_id": scenario.maneuver_plan.burn_id,
                "delta_v_mps": scenario.maneuver_plan.delta_v_mps,
                "start": scenario.maneuver_plan.start,
                "end": scenario.maneuver_plan.end,
                "thrusters": scenario.maneuver_plan.thrusters,
                "ephemeris_upload_deadline": scenario.maneuver_plan.ephemeris_upload_deadline,
            }
            if scenario.maneuver_plan
            else None
        ),
        "contact_windows": [
            {"start": w.start, "end": w.end} for w in scenario.contact_windows
        ],
    }


def write_manifest(plan: dict[str, Any], out_dir: Path) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / "manifest.json"
    path.write_text(json.dumps(plan, indent=2) + "\n")
    return path


def load_manifest(path: Path) -> dict[str, Any]:
    if not path.exists():
        raise ManifestError(f"manifest not found: {path}")
    return json.loads(path.read_text())
