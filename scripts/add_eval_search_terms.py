"""Add plain-English meanings and search terms to the judge-eval template, for hand-labeling.

Written from general medical knowledge, NOT from the label text being evaluated, so they don't
give away the answers. They make Cmd+F searching of a label practical for a non-clinician.

Usage: python scripts/add_eval_search_terms.py
"""
import csv
from pathlib import Path

P = Path(__file__).resolve().parents[1] / "data" / "processed" / "judge_eval_template.csv"

TERMS = {
    "Chronic kidney disease": ("Long-term loss of kidney function.", "chronic kidney; renal failure; renal impairment; kidney disease"),
    "Bone density decreased": ("Thinner, weaker bones.", "bone mineral density; BMD; osteoporosis; bone loss"),
    "Drug abuse": ("Using the drug in harmful, non-medical ways.", "abuse; misuse; addiction"),
    "Sudden death": ("Unexpected death, usually from the heart.", "sudden death; sudden cardiac death; cardiac arrest"),
    "Thinking abnormal": ("Problems with thinking clearly.", "thinking abnormal; cognitive; confusion"),
    "Weight decreased": ("Weight loss.", "weight loss; weight decrease; decreased weight"),
    "Coagulopathy": ("Problems with blood clotting.", "coagulopathy; coagulation; clotting; bleeding disorder"),
    "Depression": ("Low mood.", "depression; depressed mood; depressive"),
    "Drug dependence": ("The body needs the drug and has withdrawal without it.", "dependence; physical dependence"),
    "Alopecia": ("Hair loss.", "alopecia; hair loss"),
    "Loss of consciousness": ("Passing out.", "loss of consciousness; unconscious; syncope; fainting"),
    "Blood glucose increased": ("High blood sugar.", "hyperglycemia; blood glucose; glucose increased"),
    "Injection site pain": ("Pain where the injection was given.", "injection site; site pain"),
    "Hypertension": ("High blood pressure.", "hypertension; blood pressure increased"),
    "Mental disorder": ("A psychiatric illness (very general).", "psychiatric; mental; psychosis"),
    "End stage renal disease": ("Kidney failure needing dialysis or a transplant.", "end stage renal; ESRD; dialysis; renal failure"),
    "Urticaria": ("Hives.", "urticaria; hives"),
    "Alanine aminotransferase increased": ("A liver blood test (ALT) is high.", "ALT; alanine aminotransferase; transaminase; liver enzyme"),
    "Nervousness": ("Feeling nervous or jittery.", "nervousness; nervous; jittery; anxiety"),
    "Hyposmia": ("Reduced sense of smell.", "hyposmia; smell; anosmia; olfactory"),
    "Mania": ("Abnormally elevated mood and energy.", "mania; manic; hypomania"),
    "Hypersensitivity": ("An allergic reaction.", "hypersensitivity; allergic; allergy; anaphylaxis"),
    "Toxic epidermal necrolysis": ("A severe skin reaction where skin peels off.", "toxic epidermal necrolysis; TEN; Stevens-Johnson"),
    "Abscess limb": ("A pocket of pus in an arm or leg.", "abscess"),
    "Cystitis": ("Bladder inflammation, often an infection.", "cystitis; bladder; urinary tract infection"),
    "Pyrexia": ("Fever.", "pyrexia; fever"),
    "Hepatic enzyme increased": ("Liver blood tests are high.", "hepatic enzyme; liver enzyme; transaminase; ALT; AST"),
    "Dyspepsia": ("Indigestion.", "dyspepsia; indigestion"),
    "Acute graft versus host disease": ("After a stem-cell transplant, donor cells attack the patient.", "graft versus host; graft-versus-host; GVHD"),
    "Tremor neonatal": ("Shaking in a newborn.", "tremor; neonatal; newborn"),
    "Hyperreflexia": ("Overactive reflexes.", "hyperreflexia; reflexes"),
    "Angioedema": ("Swelling under the skin, often face, lips or throat.", "angioedema; swelling of the face"),
    "Syncope": ("Fainting.", "syncope; fainting; loss of consciousness"),
    "Headache": ("Headache.", "headache"),
    "Memory impairment": ("Problems with memory.", "memory; amnesia; forgetfulness"),
    "Muscular weakness": ("Weak muscles.", "muscular weakness; muscle weakness; weakness"),
    "Fatigue": ("Tiredness.", "fatigue; tiredness; asthenia"),
    "Abnormal behaviour": ("Unusual or out-of-character behavior.", "abnormal behavior; behavior changes; behavioral"),
    "Necrotising herpetic retinopathy": ("A herpes virus infection destroying the retina.", "retinopathy; retinal necrosis; herpetic"),
    "Ophthalmic herpes zoster": ("Shingles affecting the eye.", "herpes zoster ophthalmicus; zoster; shingles"),
    "Dizziness": ("Feeling dizzy or light-headed.", "dizziness; dizzy; vertigo"),
    "Urinary tract infection": ("Infection of the bladder or kidneys.", "urinary tract infection; UTI; cystitis"),
    "Lethargy": ("Drowsiness and low energy.", "lethargy; lethargic; sedation"),
    "Malaise": ("A general feeling of being unwell.", "malaise; feeling unwell"),
    "Mobility decreased": ("Reduced ability to move around.", "mobility; immobility"),
    "Electrolyte imbalance": ("Abnormal salts in the blood (sodium, potassium, ...).", "electrolyte; hyponatremia; hypokalemia; sodium; potassium"),
    "Ejaculation delayed": ("Delayed ejaculation.", "ejaculation; ejaculatory"),
    "Covid-19": ("COVID-19 infection.", "COVID; SARS-CoV-2; coronavirus"),
    "Drug withdrawal syndrome neonatal": ("Withdrawal symptoms in a newborn after exposure in pregnancy.", "neonatal withdrawal; withdrawal; newborn"),
    "Hyperglycaemia": ("High blood sugar.", "hyperglycemia; blood glucose; glucose increased"),
    "Acute kidney injury": ("Sudden loss of kidney function.", "acute kidney injury; acute renal failure; renal failure; AKI"),
    "Dehydration": ("Losing too much body water.", "dehydration; volume depletion; hypovolemia"),
    "Myalgia": ("Muscle pain.", "myalgia; muscle pain"),
    "Anxiety": ("Feeling worried or uneasy.", "anxiety; anxious; nervousness"),
    "Cerebrovascular accident": ("Stroke.", "stroke; cerebrovascular"),
    "Ejaculation failure": ("Unable to ejaculate.", "ejaculation; ejaculatory; anejaculation"),
    "Back pain": ("Back pain.", "back pain"),
    "Completed suicide": ("Death by suicide.", "suicide; suicidal"),
    "Anorgasmia": ("Inability to reach orgasm.", "anorgasmia; orgasm"),
    "Hypoaesthesia": ("Numbness or reduced feeling.", "hypoesthesia; hypoaesthesia; numbness"),
    "Skin infection": ("Infection of the skin.", "skin infection; cellulitis; skin and soft tissue"),
    "Malignant neoplasm progression": ("A cancer getting worse.", "progression; malignancy; tumor progression"),
    "Blood pressure increased": ("High blood pressure.", "blood pressure increased; hypertension"),
    "Abdominal discomfort": ("Uncomfortable stomach.", "abdominal discomfort; abdominal pain; stomach"),
    "Libido decreased": ("Lower sex drive.", "libido; sex drive"),
    "Disturbance in attention": ("Trouble concentrating.", "attention; concentration"),
    "Flatulence": ("Gas.", "flatulence; gas"),
    "Chest pain": ("Chest pain.", "chest pain"),
    "Basal cell carcinoma": ("A common type of skin cancer.", "basal cell; skin cancer; nonmelanoma skin cancer"),
    "Impaired healing": ("Wounds heal slowly or poorly.", "healing; wound healing"),
    "Influenza": ("The flu.", "influenza; flu"),
    "Ductus arteriosus premature closure": ("A blood vessel in the unborn baby's heart closes too early.", "ductus arteriosus; premature closure"),
    "Foetal renal impairment": ("Kidney problems in the unborn baby.", "fetal renal; fetal kidney; oligohydramnios; renal dysfunction"),
    "Anaemia neonatal": ("Low red blood cells in a newborn.", "anemia; neonatal; newborn"),
    "Haematotoxicity": ("Damage to blood cells or bone marrow.", "hematologic toxicity; myelosuppression; cytopenia; neutropenia; anemia; thrombocytopenia"),
}

rows = list(csv.DictReader(open(P, newline="")))
fields = list(rows[0])
for f in ("plain_english", "search_terms"):
    if f not in fields:
        fields.insert(fields.index("label_brand"), f)
missing = []
for r in rows:
    m, s = TERMS.get(r["event_pt"], ("", ""))
    if not m:
        missing.append(r["event_pt"])
    r["plain_english"], r["search_terms"] = m, s
with open(P, "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=fields)
    w.writeheader()
    w.writerows(rows)
print("missing:", missing)
