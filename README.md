# Constellation Conjunction Workbench

Synthetic CDM + maneuver-plan replay with auditable **MISS / MANEUVER / ESCALATE** receipts for constellation space-situational-awareness workflows.

**Not affiliated with SpaceX.** Inspired by public Starlink Space Safety / Stargaze job postings and open conjunction-data formats.

## Quick start

```bash
pip install -e '.[dev]'

conjunction-wb plan --scenario scenarios/demo_leo_cluster.yaml --json
conjunction-wb run --scenario scenarios/demo_leo_cluster.yaml --cdm fixtures/demo_conjunction.cdm.json
conjunction-wb doctor --receipt out/receipts/<run-id>/receipt.json --json
conjunction-wb report --receipt out/receipts/<run-id>/receipt.json
```

## CLI

| Command | Purpose |
|---------|---------|
| `plan` | Build manifest from scenario YAML |
| `run` | Screen CDM against maneuver + conjunction gates |
| `doctor` | Summarize receipt findings |
| `report` | Render Markdown or JSON report |

Artifacts land in `out/receipts/<run-id>/` (`receipt.json`, `summary.json`, `report.md`).

## Demo

- **Risky conjunction:** `scenarios/demo_leo_cluster.yaml` + `fixtures/demo_conjunction.cdm.json`
- **Clean miss:** `scenarios/clean_miss.yaml` + `fixtures/clean_miss.cdm.json`

## Site

https://enaguthi.com/stargaze-conjunction/site/

## Tests

```bash
pytest -q
```

## License

MIT
