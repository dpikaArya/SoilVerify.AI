import csv
rows=[['Rule identifier','Parameter or relationship','Current configured behaviour','Existing evidence source and provenance','Evidence type and strength','Universal or context-dependent','Required analytical method or extraction procedure','Soil or reporting context required','Validation status','Unresolved assumptions','Expert review needed','Recommended evidence or test to resolve the issue']]
rows.append(['pH.classification','pH','Acidic/Neutral/Alkaline per thresholds.yaml','thresholds.yaml','Configuration only','Context-dependent','Potentiometric 1:2 soil:water','Soil:water ratio/method','Not independently validated','No method metadata in dataset','Yes','Adjudicated set with method metadata'])
rows.append(['N.kjeldahl_identity','N','Hard conflict if Kjeldahl labelled Available N; Total N not assessed','README, thresholds.yaml','Documented rule','Method-dependent','Kjeldahl vs alkaline permanganate','Reporting basis','Documented rule - not executed','Policy flag exists','Yes','Test labelled cases'])
rows.append(['micronutrient.deficiency','Zn/Fe/Mn/Cu/B','Deficiency screening only','thresholds.yaml','Screening','Extraction/method dependent','DTPA/AAS; hot water for B','Extraction/crop/region','Not independently validated','No extraction metadata','Yes','Method-specific adjudication'])
rows.append(['EC.units','EC','Ambiguous mS/cm flagged','README, thresholds.yaml','Documented','Unit dependent','Conductometric 1:2','Unit basis','Not executed','Dataset gives dS/m','Yes','Verify against pipeline'])
rows.append(['relationships.soft','Multiple pairs','Soft flags only','docs/interrelationship_rules.md, thresholds.yaml','Matrix documented as soft','Context dependent','Varies','Soil type/climate','Not executed','No soil type metadata','Yes','Adjudicated sensitivity/specificity'])
with open(r'F:\Agentic AI Frameworks\SoilVerify.AI\validation\Scientific_Rule_Evidence_and_Expert_Review.csv','w',newline='') as f:
    w=csv.writer(f)
    for r in rows: w.writerow(r)
with open(r'F:\Agentic AI Frameworks\SoilVerify.AI\validation\Scientific_Rule_Evidence_and_Expert_Review.md','w') as f:
    f.write('| ' + ' | '.join(rows[0]) + ' |\n')
    f.write('|' + '|'.join(['---']*len(rows[0])) + '|\n')
    for r in rows[1:]: f.write('| ' + ' | '.join(str(x) for x in r) + ' |\n')
print('ok')