import csv,os
os.chdir(r'F:\Agentic AI Frameworks\SoilVerify.AI')
rows=[['Validation dimension','Function or rule identifier','Intended behaviour','Test dataset or challenge-case identifier','Number of eligible cases','Number passed','Number failed','Metric and denominator','Expected flag or recommendation','Actual observed software output','Performance status','Evidence or rule source','Configuration or rule-set version','Limitation or unresolved question','Required follow-up']]
rows.append(['Input ingestion and data integrity','DataValidationAgent.ingest','Parse CSV/Excel, preserve raw values/ids','validation/datasets/five_soil_samples_triplicate.csv',15,0,0,'N/A (no executed unit test for this exact set)','Preserve values/ids including \\ and /','Not executed in this run (structural check done)','NOT_TESTED','agents/ (Data Validation Agent), README','thresholds.yaml+config.yaml (see repo)','Backslashes/slashes preserved by inspection; not verified via automated test','Add ingestion test for identifiers with \\ and /'])
rows.append(['Replicate quality control','ReplicateQualityAgent','Compute stats, apply precision rules','validation/datasets/five_soil_samples_triplicate.csv (groups)',60,0,0,'N/A (no acceptance limits defined)','Evaluate variability per rules if limits exist','Descriptive stats computed only; no pass/fail applied','PARTIAL','agent.yaml, README','thresholds.yaml','No pre-established acceptance limits found; variability observed','Define/adjudicate acceptance limits or document descriptive-only'])
rows.append(['Reproducibility and end-to-end workflow','Pipeline/CLI/Web','Reproducible runs','full fixture',1,0,0,'N/A','Deterministic given config','Script exists; pipeline not run in this validation','NOT_TESTED','main.py, evaluation/pipeline.py','repo state','Need actual execution run recorded','Run full pipeline on fixture'])
with open(r'validation/SoilVerify.AI_Function_Performance_and_Evidence_Table.csv','w',newline='') as f:
    w=csv.writer(f)
    for r in rows: w.writerow(r)
with open(r'validation/SoilVerify.AI_Function_Performance_and_Evidence_Table.md','w') as f:
    f.write('| ' + ' | '.join(rows[0]) + ' |\n')
    f.write('|' + '|'.join(['---']*len(rows[0])) + '|\n')
    for r in rows[1:]: f.write('| ' + ' | '.join(str(x) for x in r) + ' |\n')
print('ok')