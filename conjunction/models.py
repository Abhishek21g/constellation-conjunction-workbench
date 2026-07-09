from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Literal

Severity = Literal["PASS", "WARN", "FAIL"]
Action = Literal["MISS", "MANEUVER", "ESCALATE", "HOLD", "NO-GO", "MANEUVER_SUCCESS"]
Decision = Literal["MISS", "MANEUVER_SUCCESS", "HOLD", "NO-GO"]


@dataclass
class GateFinding:
    gate_id: str
    category: Literal["maneuver", "conjunction", "rollup"]
    severity: Severity
    action: Action
    message: str
    observed: float | str | bool | None = None
    threshold: float | str | bool | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class ContactWindow:
    start: str
    end: str


@dataclass
class ManeuverPlan:
    version: str
    burn_id: str
    delta_v_mps: float
    start: str
    end: str
    thrusters: list[str]
    ephemeris_upload_deadline: str


@dataclass
class Scenario:
    scenario_id: str
    partition_version: str
    delta_v_reserve_mps: float
    contact_windows: list[ContactWindow]
    exclusive_pairs: list[list[str]]
    maneuver_plan: ManeuverPlan | None
    thresholds: dict[str, float]
    objects: list[dict[str, Any]]
    source_path: str = ""

    @property
    def miss_km_threshold(self) -> float:
        return self.thresholds["miss_km_threshold"]

    @property
    def pc_threshold(self) -> float:
        return self.thresholds["pc_threshold"]

    @property
    def max_age_hours(self) -> float:
        return self.thresholds["max_age_hours"]

    @property
    def tca_buffer_hours(self) -> float:
        return self.thresholds["tca_buffer_hours"]

    @property
    def closing_speed_cap_mps(self) -> float:
        return self.thresholds["closing_speed_cap_mps"]


@dataclass
class CdmEvent:
    primary: str
    secondary: str
    tca: str
    miss_distance_km: float
    collision_probability: float
    relative_speed_mps: float
    covariance: list[list[float]]
    hard_body_primary_km: float
    hard_body_secondary_km: float
    tle_age_hours: float = 0.0


@dataclass
class Receipt:
    run_id: str
    scenario_id: str
    decision: Decision
    findings: list[GateFinding] = field(default_factory=list)
    cdm: dict[str, Any] | None = None
    maneuver_plan: dict[str, Any] | None = None
    summary: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "run_id": self.run_id,
            "scenario_id": self.scenario_id,
            "decision": self.decision,
            "findings": [f.to_dict() for f in self.findings],
            "cdm": self.cdm,
            "maneuver_plan": self.maneuver_plan,
            "summary": self.summary,
        }
