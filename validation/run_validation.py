#!/usr/bin/env python
import csv, json, os, sys
from pathlib import Path

ROOT = Path(__file__).parent
DATA = ROOT / 'validation' / 'datasets' / 'five_soil_samples_triplicate.csv'
META = ROOT / 'validation' / 'dataset_metadata_provenance.md'
STATS_JSON = ROOT / 'validation' / 'reports' / 'group_parameter_descriptive_stats.json'
CHALLENGE = ROOT / 'validation' / 'challenge' / 'challenge_cases.json'

def main():
    report = {'dataset': str(DATA), 'metadata_exists': META.exists(), 'stats_json_exists': STATS_JSON.exists(), 'challenge_exists': CHALLENGE.exists()}
    if STATS_JSON.exists():
        with open(STATS_JSON) as f:
            report['group_param_summaries'] = len(json.load(f))
    if CHALLENGE.exists():
        with open(CHALLENGE) as f:
            report['challenge_cases'] = len(json.load(f))
    print(json.dumps(report, indent=2))
    return 0

if __name__ == '__main__':
    sys.exit(main())
