"""Add plain-English explanations and Claude's suggested marks to the 40-row mapping review.

Two separate questions per row (after an outside review pointed out they were mixed):
  mapping_correct  Y / P / N   Does the PT match what the added text describes?
  new_to_label     Y / N / ?   Was the event absent from the label before this change?
The suggestions come from the same model family that made the mappings, so they are not an
independent review; the owner makes the final call. "?" for novelty is resolved by the DailyMed
prior-label check (Day 4) where possible.

Usage: python scripts/explain_mapping_review.py data/processed/mapping_review.csv data/processed/mapping_review_explained.csv
"""
import csv
import sys

# row -> (term in plain English, mapping suggestion, novelty suggestion, reason)
E = {
1: ("Problems with sexual function.", "Y", "N", "Term matches. The added line points to an existing Warnings section (5.17), so sexual dysfunction was already on the label."),
2: ("Low antibody levels in the blood, which raises infection risk.", "Y", "?", "Term matches the added 'Hypogammaglobulinemia'."),
3: ("Imbalance of body fluids.", "N", "N", "Reformatting (PLR conversion) that only lists new subsection headings. The heading covers risks already on the label, and the PT covers only part of it."),
4: ("Bleeding in the stomach or intestines.", "Y", "N", "Term matches, but bleeding was already a known rivaroxaban risk; the text adds trial data for a new use."),
5: ("Kidney damage from anticoagulant-related bleeding in the kidney.", "Y", "?", "Term matches; added to the postmarketing list."),
6: ("Doing things while not fully awake (sleep-walking, sleep-driving).", "Y", "N", "Term matches. The boxed warning is new, but complex sleep behaviors were already in Warnings and Precautions."),
7: ("Slowed or shallow breathing in a newborn.", "Y", "?", "Term matches: the text is about the neonate after use late in pregnancy."),
8: ("Death.", "Y", "?", "'Increased mortality' is coded correctly, but the deaths are attributed to adding pembrolizumab, another drug. Excluded from the main analysis as non-specific."),
9: ("Inflammation of the pancreas.", "Y", "N", "Term matches, but the section only lists reactions described elsewhere; pancreatitis was already on the label."),
10: ("Heart and breathing stop.", "Y", "?", "Term matches a listed cause of death, but in the pembrolizumab combination arm, so attribution to lenalidomide is unclear."),
11: ("Partial collapse of a lung.", "Y", "?", "Term matches; added to pediatric trial reactions."),
12: ("The body adapts and has withdrawal without the drug.", "Y", "N", "Term matches. The boxed warning is strengthened, but dependence was already described on benzodiazepine labels."),
13: ("Fungal infection of the membranes around the brain.", "Y", "?", "Term matches the added cryptococcal meningitis."),
14: ("Bleeding (general).", "Y", "N", "Term matches, but bleeding was already a known risk; the text is about one patient group (TAVR)."),
15: ("Breakdown of muscle tissue.", "Y", "?", "Term matches."),
16: ("Sudden confusion and disturbed attention.", "Y", "?", "Term matches."),
17: ("High blood sugar.", "Y", "?", "Term matches; the new information is injecting into areas of skin amyloidosis."),
18: ("Kidney inflammation, usually a drug allergy.", "Y", "N", "Term matches. The outside review says earlier labels warned of acute interstitial nephritis; to be confirmed by the DailyMed check."),
19: ("High triglycerides (a blood fat).", "Y", "?", "Term matches."),
20: ("Long-term lung disease that blocks airflow.", "Y", "?", "Term matches."),
21: ("Heavy menstrual periods.", "Y", "?", "Term matches. The outside review says menorrhagia was already labeled in adults; to be confirmed."),
22: ("Blockage of the digestive tract.", "Y", "?", "Term matches one of the added GI events."),
23: ("Low blood sugar.", "Y", "N", "Term matches, but hypoglycemia is a long-known insulin reaction."),
24: ("Inability to get or keep an erection.", "Y", "?", "Term matches."),
25: ("Suicide attempts or suicidal acts.", "P", "N", "Covers only the behavior, not the ideation. A list of reactions described elsewhere; already on the label."),
26: ("Overactive reflexes.", "Y", "?", "Term matches a listed neonatal withdrawal sign."),
27: ("Heavy bleeding after giving birth.", "Y", "?", "Term matches."),
28: ("A rise in bilirubin (a liver marker).", "P", "?", "Valid, but codes only part of the described liver abnormality (high transaminases plus bilirubin)."),
29: ("Common cold symptoms.", "Y", "N", "Term matches; a common reaction in a new pediatric trial, already known in adults."),
30: ("Low magnesium in the blood.", "Y", "N", "Term matches; the PPI hypomagnesemia warning dates from about 2011."),
31: ("Vomiting.", "Y", "N", "Term matches; a common reaction in a new pediatric trial, already known in adults."),
32: ("Infection that takes hold because immunity is weakened.", "Y", "?", "Term matches."),
33: ("Cold-sore virus infection.", "Y", "?", "Term matches a named opportunistic infection."),
34: ("Death.", "Y", "?", "Coding is right, but death is an outcome; excluded from the main analysis as non-specific."),
35: ("Feeling worried or uneasy.", "Y", "N", "Term matches; paradoxical anxiety was already on the label."),
36: ("Problems with vision.", "P", "?", "A symptom of the new event (JC virus granule cell neuronopathy), not the event itself."),
37: ("A lab test showing more bone breakdown.", "N", "?", "The event described is multiple vertebral fractures after stopping; bone-resorption markers are a lab finding."),
38: ("Split lip and roof of the mouth, from birth.", "P", "?", "'Orofacial clefts' can mean lip, palate or both; the PT is a bit more specific than the text."),
39: ("Cancer of the blood cells.", "Y", "?", "Term matches. Leukemia may already have been mentioned as a TNF-blocker class risk; to be confirmed."),
40: ("Symptoms when a drug is stopped too fast.", "Y", "N", "Term matches; withdrawal reactions were already described on benzodiazepine labels."),
}

if __name__ == "__main__":
    src, dst = sys.argv[1], sys.argv[2]
    rows = list(csv.DictReader(open(src)))
    assert len(rows) == len(E) == 40
    fields = ["row", "change_id", "drug", "section", "pt", "what_the_term_means",
              "claude_mapping", "claude_new_to_label", "claude_reason",
              "mapping_correct", "new_to_label", "notes", "snippet", "confidence", "added_text"]
    with open(dst, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        for i, r in enumerate(rows, 1):
            m, sm, sn, why = E[i]
            w.writerow({**r, "row": i, "what_the_term_means": m, "claude_mapping": sm,
                        "claude_new_to_label": sn, "claude_reason": why,
                        "mapping_correct": "", "new_to_label": "", "notes": ""})
    from collections import Counter
    print("mapping", Counter(v[1] for v in E.values()), "new", Counter(v[2] for v in E.values()))
