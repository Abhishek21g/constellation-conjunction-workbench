from __future__ import annotations

from typing import Any


def render_markdown(receipt: dict[str, Any]) -> str:
    decision = receipt.get("decision", "—")
    lines = [
        "# Constellation Conjunction Receipt",
        "",
        f"**Run ID:** `{receipt.get('run_id')}`",
        f"**Scenario:** `{receipt.get('scenario_id')}`",
        f"**Decision:** **{decision}**",
        "",
        "## Conjunction Data Message",
        "",
    ]

    cdm = receipt.get("cdm") or {}
    if cdm:
        lines.extend(
            [
                f"- Primary: `{cdm.get('primary')}`",
                f"- Secondary: `{cdm.get('secondary')}`",
                f"- TCA: `{cdm.get('tca')}`",
                f"- Miss distance: {cdm.get('miss_distance_km')} km",
                f"- Pc: {cdm.get('collision_probability')}",
                "",
            ]
        )

    lines.append("## Gate findings")
    lines.append("")
    for finding in receipt.get("findings", []):
        lines.append(
            f"- `[{finding.get('gate_id')}]` **{finding.get('severity')}** "
            f"→ {finding.get('action')}: {finding.get('message')}"
        )

    lines.extend(["", "_Synthetic demo only — not affiliated with SpaceX._", ""])
    return "\n".join(lines)
