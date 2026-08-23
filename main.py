"""Soil Health Card Parameter Verification Agent - CLI entry point.

Examples:
  python main.py --input data/example_S01.csv
  python main.py --example
  python main.py --input data/synthetic_test_data_triplicate.csv --label triplicates
  python main.py --input results.csv --reference reference_lab.csv
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import pandas as pd

from analysis.config_loader import (PARAM_ORDER, load_config,
                                    load_thresholds, resolve_output_dir)
from analysis.pipeline import run_pipeline, write_reports


EXAMPLE_S01 = {
    "Sample_ID": "S01",
    "pH": "8.82",
    "EC": "191",
    "OC": "1.5825",
    "N": "571",
    "P": "80.67",
    "K": "416",
    "S": "10.1",
    "Zn": "14.199",
    "Fe": "10.57",
    "Mn": "46.16",
    "Cu": "6",
    "B": "0.138",
}


def read_input(path: Path, sheet=None) -> pd.DataFrame:
    suffix = path.suffix.lower()
    if suffix == ".csv":
        return pd.read_csv(path, dtype=str, keep_default_na=False)
    if suffix in (".xlsx", ".xls"):
        return pd.read_excel(path, sheet_name=sheet or 0)
    raise ValueError(f"Unsupported input format: {suffix}")


def manual_single_sample() -> pd.DataFrame:
    print("Manual single sample input. Type a value or press Enter for missing.")
    record = {"Sample_ID": input("Sample_ID [S01]: ").strip() or "S01"}
    for param in PARAM_ORDER:
        unit_hint = {
            "EC": "µS/cm", "OC": "%", "N": "kg/ha", "P": "kg/ha", "K": "kg/ha",
            "S": "ppm", "Zn": "mg/kg", "Fe": "mg/kg", "Mn": "mg/kg",
            "Cu": "mg/kg", "B": "ppm"}.get(param, "")
        raw = input(f"  {param} ({unit_hint}): ").strip()
        record[param] = raw if raw else ""
    return pd.DataFrame([record])


def run_one(df_raw, thresholds, config, label, output_dir=None,
            reference_path=None):
    result = run_pipeline(df_raw, thresholds, config, run_label=label,
                          original_df=df_raw)
    if reference_path:
        from analysis.config_loader import canonicalise_columns
        from analysis.reference_validation import validate_against_reference

        ref_raw = read_input(Path(reference_path))
        ref_canon, _, _, _ = canonicalise_columns(ref_raw, config)
        result["reference_result"] = validate_against_reference(
            result["replicate_qc"]["validated_means_df"], ref_canon,
            thresholds=thresholds, config=config)
    paths = write_reports(result, thresholds, config,
                          output_dir=output_dir, input_path=result.get("input_file"))
    print_summary(result)
    print(f"  Excel report : {paths.get('excel_path')}")
    print(f"  Markdown     : {paths.get('markdown_path')}")
    if paths.get("reference_path"):
        print(f"  Reference    : {paths['reference_path']}")
    return result, paths


def print_summary(result):
    st = result["structure"]
    print(f"\n=== {result['run_label']} ===")
    print(f"Dataset structure : {st.get('type')} "
          f"(confirmed={st.get('confirmed')})")
    if st.get("note"):
        print(f"Note              : {st['note']}")
    for sid, res in result["verification"]["samples"].items():
        c = res["counts"]
        print(f"{sid}: {res['overall_status']} "
              f"(acceptable={c['acceptable']}, verify={c['requiring_verification']}, "
              f"invalid={c['invalid']}, missing={c['missing']}, "
              f"deficiencies={c['fertility_deficiencies']}, very_high={c['very_high']})")


def parse_args(argv=None):
    parser = argparse.ArgumentParser(
        description="Soil Health Card Parameter Verification Agent")
    parser.add_argument("--input", help="Input CSV/XLSX file")
    parser.add_argument("--sheet", default=None, help="Excel sheet name/index")
    parser.add_argument("--label", default=None, help="Run label used in outputs")
    parser.add_argument("--output-dir", default=None,
                        help="Override reports directory")
    parser.add_argument("--reference", default=None,
                        help="Optional reference laboratory CSV/XLSX")
    parser.add_argument("--example", action="store_true",
                        help="Run the supplied example sample S01")
    parser.add_argument("--demo-all", action="store_true",
                        help="Run all bundled datasets in data/")
    parser.add_argument("--manual", action="store_true",
                        help="Interactive single-sample entry")
    return parser.parse_args(argv)


def demo_files():
    data_dir = PROJECT_ROOT / "data"
    mapping = [
        ("example_S01.csv", "S01_example"),
        ("synthetic_test_data.csv", "Synthetic_multi_single"),
        ("synthetic_test_data_triplicate.csv", "Synthetic_multi_triplicate"),
    ]
    return [(data_dir / name, label) for name, label in mapping
            if (data_dir / name).exists()]


def main(argv=None) -> int:
    args = parse_args(argv)
    thresholds = load_thresholds(PROJECT_ROOT)
    config = load_config(PROJECT_ROOT)
    out_dir = Path(args.output_dir) if args.output_dir else None

    jobs = []
    if args.example:
        jobs.append((pd.DataFrame([dict(EXAMPLE_S01)]), "S01_example"))
    if args.demo_all:
        for path, label in demo_files():
            jobs.append((read_input(path), f"{label}"))
    if args.manual:
        jobs.append((manual_single_sample(), "manual_sample"))
    if not jobs and args.input:
        df = read_input(Path(args.input), sheet=args.sheet)
        label = args.label or Path(args.input).stem
        jobs.append((df, label))
    if not jobs:
        print(__doc__)
        return 1
    for df, label in jobs:
        run_one(df, thresholds, config, label,
                output_dir=out_dir, reference_path=args.reference)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
