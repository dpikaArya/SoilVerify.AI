import json,os
from pathlib import Path
ROOT=Path('F:/Agentic AI Frameworks/SoilVerify.AI/validation')
DATA=ROOT/'datasets'/'five_soil_samples_triplicate.csv'
META=Path('F:/Agentic AI Frameworks/SoilVerify.AI')/'dataset_metadata_provenance.md'
STATS_JSON=ROOT/'reports'/'group_parameter_descriptive_stats.json'
CHALLENGE=ROOT/'challenge'/'challenge_cases.json'
report={'dataset':str(DATA),'dataset_exists':DATA.exists(),'metadata_exists':META.exists(),'stats_json_exists':STATS_JSON.exists(),'challenge_exists':CHALLENGE.exists()}
if STATS_JSON.exists():
    with open(STATS_JSON) as f:
        report['group_param_summaries']=len(json.load(f))
if CHALLENGE.exists():
    with open(CHALLENGE) as f:
        report['challenge_cases']=len(json.load(f))
print(json.dumps(report,indent=2))