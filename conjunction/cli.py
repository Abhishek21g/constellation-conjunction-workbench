from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from conjunction.doctor import doctor_receipt
from conjunction.errors import ConjunctionError
from conjunction.planner import build_plan, load_scenario, write_manifest
from conjunction.report import render_markdown
from conjunction.simulator import execute_run_from_paths, write_run_artifacts


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return args.handler(args)
    except ConjunctionError as error:
        print(f"error: {error}", file=sys.stderr)
        return 1


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="conjunction-wb",
        description=(
            "Constellation Conjunction Workbench — plan, run, doctor, and report "
            "synthetic SSA conjunction receipts."
        ),
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    plan_parser = subparsers.add_parser("plan", help="Build manifest from scenario YAML.")
    plan_parser.add_argument("--scenario", type=Path, required=True)
    plan_parser.add_argument("--out-dir", type=Path, default=Path(".conjunction"))
    plan_parser.add_argument("--json", action="store_true", dest="as_json")
    plan_parser.set_defaults(handler=_cmd_plan)

    run_parser = subparsers.add_parser("run", help="Screen a CDM against scenario gates.")
    run_parser.add_argument("--scenario", type=Path, required=True)
    run_parser.add_argument("--cdm", type=Path, required=True)
    run_parser.add_argument("--out-dir", type=Path, default=None)
    run_parser.add_argument("--maneuver-executed", action="store_true")
    run_parser.add_argument("--json", action="store_true", dest="as_json")
    run_parser.set_defaults(handler=_cmd_run)

    doctor_parser = subparsers.add_parser("doctor", help="Summarize an existing receipt.")
    doctor_parser.add_argument("--receipt", type=Path, required=True)
    doctor_parser.add_argument("--json", action="store_true", dest="as_json")
    doctor_parser.set_defaults(handler=_cmd_doctor)

    report_parser = subparsers.add_parser("report", help="Render Markdown or JSON report.")
    report_parser.add_argument("--receipt", type=Path, required=True)
    report_parser.add_argument("--json", action="store_true", dest="as_json")
    report_parser.add_argument("--out", type=Path, default=None)
    report_parser.set_defaults(handler=_cmd_report)

    return parser


def _cmd_plan(args: argparse.Namespace) -> int:
    scenario = load_scenario(args.scenario)
    plan = build_plan(scenario, args.scenario)
    manifest_path = write_manifest(plan, args.out_dir)
    if args.as_json:
        print(json.dumps(plan, indent=2))
    else:
        print(json.dumps(plan, indent=2))
    print(f"\nmanifest: {manifest_path}", file=sys.stderr)
    return 0


def _cmd_run(args: argparse.Namespace) -> int:
    run_data = execute_run_from_paths(
        args.scenario,
        args.cdm,
        maneuver_executed=args.maneuver_executed,
    )
    run_id = run_data["receipt"]["run_id"]
    out_dir = args.out_dir or Path("out/receipts") / run_id
    receipt_path = write_run_artifacts(run_data, out_dir)
    md = render_markdown(run_data["receipt"])
    (out_dir / "report.md").write_text(md + "\n")

    if args.as_json:
        print(json.dumps(run_data["receipt"], indent=2))
    else:
        print(json.dumps(run_data["receipt"], indent=2))
    print(f"\nreceipt: {receipt_path}", file=sys.stderr)
    return 0 if run_data["receipt"]["decision"] in {"MISS", "MANEUVER_SUCCESS"} else 2


def _cmd_doctor(args: argparse.Namespace) -> int:
    receipt_path = args.receipt
    if receipt_path.is_dir():
        receipt_path = receipt_path / "receipt.json"
    receipt = json.loads(receipt_path.read_text())
    payload = doctor_receipt(receipt)
    if args.as_json:
        print(json.dumps(payload, indent=2))
    else:
        print(f"decision: {payload['decision']}")
        print(
            f"gates: {payload['total']} total, "
            f"{payload['failed']} failed, {payload['warned']} warned"
        )
        for finding in payload["findings"]:
            print(
                f"  [{finding.get('gate_id')}] {finding.get('severity')} "
                f"→ {finding.get('action')}: {finding.get('message')}"
            )
    return 2 if payload["failed"] else 0


def _cmd_report(args: argparse.Namespace) -> int:
    receipt_path = args.receipt
    if receipt_path.is_dir():
        receipt_path = receipt_path / "receipt.json"
    receipt = json.loads(receipt_path.read_text())
    if args.as_json:
        print(json.dumps(receipt, indent=2))
        return 0
    md = render_markdown(receipt)
    if args.out:
        args.out.write_text(md + "\n")
        print(f"report: {args.out}", file=sys.stderr)
    else:
        print(md)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
