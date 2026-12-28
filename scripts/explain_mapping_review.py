"""One-off: add plain-English explanations and Claude's suggested marks to the 40-row mapping review.

The suggestions come from the same model family that made the mappings, so they are not an
independent review; the owner makes the final call in the `correct` column.

Usage: python scripts/explain_mapping_review.py data/processed/mapping_review.csv data/processed/mapping_review_explained.csv
"""
import csv, sys
E = {  # row number -> (term in plain English, suggestion, reason)
1: ("Problems with sexual function (desire, arousal, orgasm).", "Y", "The text adds 'Sexual Dysfunction' to the list of adverse reactions. Exact match."),
2: ("Low levels of antibodies in the blood, which raises infection risk.", "Y", "Hypogammaglobulinemia is added under Immunologic reactions. Same term, US spelling."),
3: ("Imbalance of body fluids (too much or too little).", "N", "This is a PLR conversion: FDA reformatted the label and only listed new subsection titles. 'Fluid, Electrolyte, and Metabolic Abnormalities' is a heading for risks already on the label, not a new event, and the PT covers only part of it."),
4: ("Bleeding in the stomach or intestines.", "P", "The text adds trial data for a new use (PAD) and says GI was the most common bleeding site. The coding is right, but bleeding was already a known rivaroxaban risk, so it isn't really a new side effect."),
5: ("Kidney damage caused by anticoagulant-related bleeding in the kidney.", "Y", "Added to the postmarketing list under Renal disorders. Exact match."),
6: ("Doing things while not fully awake (sleep-walking, sleep-driving).", "Y", "New boxed warning on complex sleep behaviors. 'Abnormal sleep-related event' is the standard MedDRA term for these."),
7: ("Slowed or shallow breathing in a newborn.", "Y", "The text says use late in pregnancy can cause respiratory depression in the neonate. 'Neonatal' is correct here."),
8: ("Death.", "N", "The increased mortality was from adding pembrolizumab (another drug) to the combination, in an unapproved use. It's a warning about the combination, not a new risk of lenalidomide itself. (Also excluded from the main analysis as non-specific.)"),
9: ("Inflammation of the pancreas.", "P", "Pancreatitis is in the text, but the section was only 'revised' to list serious reactions described elsewhere in the label. Coding is right; it is probably not newly added."),
10: ("Heart and breathing stop.", "N", "Same pembrolizumab-combination warning as row 8: the deaths are attributed to adding pembrolizumab, not to lenalidomide."),
11: ("Partial collapse of a lung.", "Y", "Added to the adverse reactions seen in pediatric trials. Exact match."),
12: ("The body adapts to the drug and has withdrawal symptoms without it.", "Y", "New boxed warning says continued use may lead to physical dependence. MedDRA codes physical dependence as 'Drug dependence'."),
13: ("Fungal (Cryptococcus) infection of the membranes around the brain.", "Y", "Text lists cryptococcal fungemia and meningitis as observed opportunistic infections. Correct; the fungemia could be a second term."),
14: ("Bleeding (general).", "P", "Coding of 'bleeding' is fine, but the text is about higher death and bleeding rates in one group (TAVR patients), and bleeding was already a known risk."),
15: ("Breakdown of muscle tissue that can damage the kidneys.", "Y", "Rhabdomyolysis is the added text. Exact match."),
16: ("Sudden confusion and disturbed attention.", "Y", "Delirium added under Psychiatric disorders. Exact match."),
17: ("High blood sugar.", "Y", "Text says hyperglycemia was reported after repeated injections into areas of skin amyloidosis. Correct coding of the described event."),
18: ("Kidney inflammation, usually an allergic reaction to a drug.", "Y", "Text adds tubulointerstitial nephritis (TIN). The snippet is cut off and misspelled because FDA's underline is, but the term is right."),
19: ("High levels of triglycerides (a blood fat).", "Y", "Hypertriglyceridemia is the added text. Exact match."),
20: ("A long-term lung disease that blocks airflow.", "Y", "Added to a list of adverse reactions under Respiratory disorders. Exact match."),
21: ("Heavy menstrual periods.", "Y", "Text reports menorrhagia (= heavy menstrual bleeding) in teenage girls in the pediatric trial."),
22: ("Blockage of the digestive tract.", "Y", "Text adds 'Gastrointestinal perforation, ulceration, obstruction, and hemorrhage'. Obstruction is one of these; the others should be separate terms."),
23: ("Low blood sugar.", "Y", "Text says hypoglycemia was reported after switching to an unaffected injection site. Correct coding."),
24: ("Inability to get or keep an erection.", "Y", "Erectile dysfunction is the added text. Exact match."),
25: ("Suicide attempts or suicidal acts.", "P", "The text is a list of serious reactions 'described elsewhere in the labeling'. Suicidal behavior was likely already on the label (antiepileptic class warning); this looks like reorganization. The term also covers only the behavior, not the ideation."),
26: ("Overactive reflexes.", "Y", "Listed as a neonatal withdrawal symptom after use late in pregnancy. Correct term; 'neonatal' context matters but the event itself is right."),
27: ("Heavy bleeding after giving birth.", "Y", "Text says SSRIs near delivery are associated with increased risk of postpartum hemorrhage. Exact match."),
28: ("A rise in bilirubin (a liver function marker) in the blood.", "P", "The text describes liver function abnormalities (high transaminases together with high bilirubin). Coding only the bilirubin part is too narrow; 'Liver function test abnormal' or 'Drug-induced liver injury' fits better."),
29: ("Common cold symptoms (nose and throat).", "P", "Coding is right, but the text reports common reactions in a new pediatric trial. Nasopharyngitis is a generic trial event, probably not a new risk FDA is warning about."),
30: ("Low magnesium in the blood.", "P", "Coding is right, but PPI hypomagnesemia has been on the label since about 2011; this text expands an existing warning rather than adding a new event."),
31: ("Vomiting.", "P", "Same as row 29: listed among common reactions in a new pediatric trial. Vomiting was already a known peginterferon reaction."),
32: ("An infection that takes hold because the immune system is weakened.", "Y", "Text adds herpes zoster and other serious opportunistic infections from postmarketing reports. Correct."),
33: ("Cold-sore virus infection (herpes simplex).", "Y", "Herpes simplex virus is named as one of the serious opportunistic infections reported. Correct, if specific."),
34: ("Death.", "Y", "The new boxed warning says abuse and misuse can lead to overdose or death. Correct coding (but excluded from the main analysis as non-specific)."),
35: ("Feeling worried, nervous or uneasy.", "P", "The text lists anxiety among paradoxical reactions known to occur with benzodiazepines generally. Coding is right, but it is a class statement, and anxiety is also what clonazepam treats."),
36: ("Problems with vision.", "P", "Visual disorders are listed as one symptom of a new event, JC virus granule cell neuronopathy (a brain infection). The main new event is the infection, not the vision problem."),
37: ("A lab test showing higher bone breakdown.", "N", "The text is about multiple vertebral fractures after stopping Prolia. Rising bone-resorption markers are a lab finding in that explanation, not the adverse event; the event is vertebral fracture."),
38: ("A split in the lip and roof of the mouth, present from birth.", "Y", "Text adds a small increased risk of orofacial clefts with corticosteroid use in pregnancy. 'Cleft lip and palate' is a standard coding."),
39: ("A cancer of the blood cells.", "Y", "Leukemia is added to the list. Exact match."),
40: ("Symptoms when a drug is stopped or reduced too fast.", "Y", "New boxed warning: abrupt discontinuation may precipitate acute withdrawal reactions. Correct coding."),
}
src, dst = sys.argv[1], sys.argv[2]
rows = list(csv.DictReader(open(src)))
assert len(rows) == 40
fields = ["row", "change_id", "drug", "section", "pt", "what_the_term_means", "claude_suggestion",
          "claude_reason", "correct", "notes", "snippet", "confidence", "added_text"]
with open(dst, "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
    w.writeheader()
    for i, r in enumerate(rows, 1):
        m, s, why = E[i]
        w.writerow({**r, "row": i, "what_the_term_means": m, "claude_suggestion": s, "claude_reason": why,
                    "correct": "", "notes": ""})
from collections import Counter
print(Counter(v[1] for v in E.values()))
