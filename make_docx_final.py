try:
    from docx import Document
    doc = Document()
    doc.add_heading('SoilVerify.AI Performance Validation Manuscript Report', 0)
    doc.add_paragraph('Report date: 2026-10-27')
    doc.add_heading('Executive Summary', level=1)
    doc.add_paragraph('Evaluates SoilVerify.AI as soil-data verification/decision-support framework. Software performance focus; no claim of machine analytical accuracy. Baseline tests: 140 passed. Artifacts under validation/.')
    doc.add_heading('Validation Objective and Scope', level=1)
    doc.add_paragraph('Five samples in triplicate (15 records, 12 params), challenge suite (10 cases). Dimensions: ingestion, units, classification, replicate QC, relationships, recommendations, provenance, robustness, reporting.')
    doc.add_heading('Data and Methods', level=1)
    doc.add_paragraph('Dataset validation/datasets/five_soil_samples_triplicate.csv with identifiers preserved. Descriptive stats validation/reports/group_parameter_descriptive_stats.*. Challenge cases validation/challenge/challenge_cases.*')
    doc.add_heading('Main Function-Performance Table', level=1)
    table = doc.add_table(rows=1, cols=4)
    hdr = table.rows[0].cells
    hdr[0].text='Dimension'; hdr[1].text='Status'; hdr[2].text='Eligible cases'; hdr[3].text='Notes'
    for dim,status,n in [('Ingestion','NOT_TESTED','15 records; ids preserved structurally'),('Replicate QC','PARTIAL','60 summaries; no acceptance limits'),('End-to-end workflow','NOT_TESTED','Script exists; not executed')]:
        row=table.add_row().cells
        row[0].text=dim; row[1].text=status; row[2].text='varies/N/A'; row[3].text=n
    doc.add_heading('Scientific Rules Requiring Expert Review', level=1)
    doc.add_paragraph('pH classification, N Kjeldahl identity, micronutrient deficiency screening, EC units, soft relationships - all need method/context-specific adjudication.')
    doc.add_heading('Limitations and Unresolved Issues', level=1)
    doc.add_paragraph('No adjudicated ground truth for triplicates; EC as dS/m (no auto-conversion); no pre-established replicate acceptance limits; relationships soft only; challenge cases defined but not all executed; no overall accuracy percentage computed.')
    doc.add_heading('Reproducibility', level=1)
    doc.add_paragraph('py validation/run_validation3.py; py -m pytest tests -q; artifacts in validation/ and repo root.')
    import os
    out=os.path.expandvars(r'%USERPROFILE%\Desktop\SoilVerifyAI_Performance_Validation_Manuscript_Report.docx')
    doc.save(out)
    print(out)
    print(os.path.exists(out))
except Exception as e:
    print('ERR',e)