# Day 2 triage demo

Generated 2026-12-27 21:46 UTC by `python -m scripts.day2_demo` in 39s.  
LLM: claude-opus-5-6; signal criterion: Evans (PRR>=2, chi2>=4, a>=3); statistics use all FAERS reports to date; labels are current openFDA labels.

LLM calls this run: 9 (cache hits 3); tokens in/out 19,415/2,627; by purpose {'query_expansion': 4, 'label_judge': 5}.

## 1. METFORMIN HYDROCHLORIDE / Lactic acidosis

**Verdict: Known (labeled)**  
Expected label status (written before the run): labeled (boxed warning)  
Judge label status: `labeled`

```
Known (labeled): METFORMIN HYDROCHLORIDE / Lactic acidosis.
FAERS (all reports to date): 4,696 reports with this drug and event vs 98.8 expected; PRR 55.99 (95% CI 54.34-57.70); IC 5.56 (IC025 5.52). Signal by Evans (PRR>=2, chi2>=4, a>=3): yes.
Label (Glumetza, NDA021748, effective 2026-09-02): the event is described on the label.
  [Boxed Warning] "Postmarketing cases of metformin-associated lactic acidosis have resulted in death, hypothermia, hypotension, and resistant bradyarrhythmias."
  [Warnings and Precautions] "There have been postmarketing cases of metformin-associated lactic acidosis, including fatal cases."
```

Judge rationale: The label explicitly describes metformin-associated lactic acidosis as a risk of the drug in both the Boxed Warning and Warnings and Precautions (5.1), an exact match to the Preferred Term.  
Judge attempts: 1; rejected outputs: 0

Retrieval queries (with LLM expansion): `Lactic acidosis`, `lactate acidosis`, `metformin-associated lactic acidosis`, `MALA`, `hyperlactatemia with acidosis`, `symptomatic hyperlactatemia`, `hyperlactatemia`, `elevated blood lactate levels`, `increased blood lactate`

| # | RRF score | BM25 rank | Dense rank | Section | Passage (start) |
|---|---|---|---|---|---|
| 1 | 0.2375 | 1 | 1 | Warnings and Precautions | ( 5.3 ) 5.1 Lactic Acidosis There have been postmarketing cases of metformin-associated lactic acidosis, inclu... |
| 2 | 0.2346 | 2 | 1 | Boxed Warning | WARNING: LACTIC ACIDOSIS Postmarketing cases of metformin-associated lactic acidosis have resulted in death, h... |
| 3 | 0.2288 | 4 | 1 | Boxed Warning | Symptoms included malaise, myalgias, respiratory distress, somnolence, and abdominal pain. Laboratory abnormal... |
| 4 | 0.2263 | 4 | 1 | Warnings and Precautions | Metformin decreases liver uptake of lactate increasing lactate blood levels which may increase the risk of lac... |
| 5 | 0.2227 | 2 | 3 | Warnings and Precautions | This may be due to impaired lactate clearance resulting in higher lactate blood levels. Therefore, avoid use o... |
| 6 | 0.2128 | 2 | 1 | Warnings and Precautions | Cardiovascular collapse (shock), acute myocardial infarction, sepsis, and other conditions associated with hyp... |
| 7 | 0.2008 | 7 | 5 | Warnings and Precautions | 5 WARNINGS AND PRECAUTIONS • Lactic Acidosis: See boxed warning. ( 5.1 ) • Vitamin B 12 Deficiency: Metformin ... |
| 8 | 0.1958 | 1 | 2 | Warnings and Precautions | Hemodialysis has often resulted in reversal of symptoms and recovery. Educate patients and their families abou... |

## 2. ATORVASTATIN CALCIUM / Rhabdomyolysis

**Verdict: Known (labeled)**  
Expected label status (written before the run): labeled (Warnings and Precautions 5.1)  
Judge label status: `labeled`

```
Known (labeled): ATORVASTATIN CALCIUM / Rhabdomyolysis.
FAERS (all reports to date): 2,256 reports with this drug and event vs 508.6 expected; PRR 4.65 (95% CI 4.46-4.85); IC 2.15 (IC025 2.09). Signal by Evans (PRR>=2, chi2>=4, a>=3): yes.
Label (Lipitor, NDA020702, effective 2024-04-15): the event is described on the label.
  [Warnings and Precautions] "LIPITOR may cause myopathy (muscle pain, tenderness, or weakness associated with elevated creatine kinase [CK]) and rhabdomyolysis."
  [Adverse Reactions] "Musculoskeletal and Connective Tissue Disorders: rhabdomyolysis, myositis."
```

Judge rationale: The label explicitly names rhabdomyolysis as a risk of atorvastatin in Warnings and Precautions (5.1) and lists it as a postmarketing adverse reaction (6.2).  
Judge attempts: 1; rejected outputs: 0

Retrieval queries (with LLM expansion): `Rhabdomyolysis`, `acute rhabdomyolysis`, `fatal rhabdomyolysis`, `rhabdomyolysis with acute renal failure`, `rhabdomyolysis with myoglobinuria`, `myopathy and rhabdomyolysis`, `rhabdo`, `skeletal muscle breakdown`, `muscle breakdown`

| # | RRF score | BM25 rank | Dense rank | Section | Passage (start) |
|---|---|---|---|---|---|
| 1 | 0.2687 | 1 | 2 | Warnings and Precautions | Consider testing liver enzymes before initiating therapy and as clinically indicated thereafter. If serious he... |
| 2 | 0.2672 | 1 | 1 | Warnings and Precautions | Inform patients of the risk of myopathy and rhabdomyolysis when starting or increasing LIPITOR dosage. Instruc... |
| 3 | 0.2671 | 2 | 2 | Warnings and Precautions | Concomitant intake of large quantities, more than 1.2 liters daily, of grapefruit juice is not recommended in ... |
| 4 | 0.2594 | 1 | 1 | Warnings and Precautions | Inform patients of the risk of myopathy and rhabdomyolysis when starting or increasing the LIPITOR dosage. Ins... |
| 5 | 0.2428 | 1 | 1 | Warnings and Precautions | 5 WARNINGS AND PRECAUTIONS • Myopathy and Rhabdomyolysis: Risk factors include age 65 years or greater, uncont... |
| 6 | 0.2226 | 7 | 5 | Adverse Reactions | 6 ADVERSE REACTIONS The following important adverse reactions are described below and elsewhere in the labelin... |
| 7 | 0.2220 | 3 | 6 | Warnings and Precautions | Risk Factors for Myopathy Risk factors for myopathy include age 65 years or greater, uncontrolled hypothyroidi... |
| 8 | 0.2149 | 2 | 9 | Adverse Reactions | 6.2 Postmarketing Experience The following adverse reactions have been identified during post-approval use of ... |

## 3. CANAGLIFLOZIN / Diabetic ketoacidosis

**Verdict: Known (labeled)**  
Expected label status (written before the run): labeled (Warnings and Precautions)  
Judge label status: `labeled`

```
Known (labeled): CANAGLIFLOZIN / Diabetic ketoacidosis.
FAERS (all reports to date): 3,441 reports with this drug and event vs 35.2 expected; PRR 115.65 (95% CI 111.72-119.72); IC 6.59 (IC025 6.54). Signal by Evans (PRR>=2, chi2>=4, a>=3): yes.
Label (INVOKANA, NDA204042, effective 2026-11-30): the event is described on the label.
  [Warnings and Precautions] "In patients with type 1 diabetes mellitus, INVOKANA significantly increases the risk of diabetic ketoacidosis, a life-threatening event, beyond the background rate."
  [Adverse Reactions] "Diabetic Ketoacidosis in Patients with Type 1 Diabetes and Other Ketoacidosis"
  [Warnings and Precautions] "There have been postmarketing reports of fatal events of ketoacidosis in patients with type 2 diabetes mellitus using SGLT2 inhibitors, including INVOKANA."
```

Judge rationale: The label explicitly names diabetic ketoacidosis as a risk increased by INVOKANA (canagliflozin) in Warnings and Precautions 5.1 and lists it as an important adverse reaction in Section 6.  
Judge attempts: 1; rejected outputs: 0

Retrieval queries (with LLM expansion): `Diabetic ketoacidosis`, `DKA`, `ketoacidosis`, `euglycemic diabetic ketoacidosis`, `euglycemic ketoacidosis`, `euglycemic DKA`, `ketoacidosis in patients with diabetes`, `diabetic acidosis`, `diabetic ketosis with acidosis`

| # | RRF score | BM25 rank | Dense rank | Section | Passage (start) |
|---|---|---|---|---|---|
| 1 | 0.2421 | 1 | 1 | Warnings and Precautions | Type 2 diabetes mellitus and pancreatic disorders (e.g., history of pancreatitis or pancreatic surgery) are al... |
| 2 | 0.2395 | 1 | 1 | Warnings and Precautions | 5.1 Diabetic Ketoacidosis in Patients with Type 1 Diabetes Mellitus and Other Ketoacidosis In patients with ty... |
| 3 | 0.2359 | 1 | 2 | Warnings and Precautions | 5 WARNINGS AND PRECAUTIONS • Diabetic Ketoacidosis in Patients with Type 1 Diabetes Mellitus and Other Ketoaci... |
| 4 | 0.2335 | 2 | 2 | Warnings and Precautions | Blood glucose levels at presentation may be below those typically expected for diabetic ketoacidosis (e.g., le... |
| 5 | 0.2240 | 5 | 6 | Adverse Reactions | 6 ADVERSE REACTIONS The following important adverse reactions are described below and elsewhere in the labelin... |
| 6 | 0.2022 | 3 | 6 | Adverse Reactions | 0.7% 4.2% 3.8% Abdominal pain was also more commonly reported in patients taking INVOKANA 100 mg (1.8%), 300 m... |
| 7 | 0.1916 | 7 | 4 | Warnings and Precautions | Educate all patients on the signs and symptoms of ketoacidosis and instruct patients to discontinue INVOKANA a... |
| 8 | 0.1636 | 2 | 5 | Warnings and Precautions | If ketoacidosis is suspected, discontinue INVOKANA, promptly evaluate, and treat ketoacidosis, if confirmed. M... |

## 4. ATORVASTATIN CALCIUM / Drug-induced liver injury

**Verdict: Known (labeled)**  
Expected label status (written before the run): related term (label says hepatic failure / liver enzyme abnormalities)  
Judge label status: `related_term_labeled`

```
Known (labeled): ATORVASTATIN CALCIUM / Drug-induced liver injury.
FAERS (all reports to date): 447 reports with this drug and event vs 372.2 expected; PRR 1.20 (95% CI 1.10-1.32); IC 0.26 (IC025 0.13). Signal by Evans (PRR>=2, chi2>=4, a>=3): no.
Label (Lipitor, NDA020702, effective 2024-04-15): a closely related term is described on the label.
  [Warnings and Precautions] "There have been rare postmarketing reports of fatal and non-fatal hepatic failure in patients taking statins, including LIPITOR."
  [Warnings and Precautions] "If serious hepatic injury with clinical symptoms and/or hyperbilirubinemia or jaundice occurs, promptly discontinue LIPITOR."
  [Warnings and Precautions] "Increases in serum transaminases have occurred, some persistent."
```

Judge rationale: The label does not use the exact term drug-induced liver injury, but it warns of closely related hepatic events with atorvastatin, including hepatic failure, serious hepatic injury and persistent transaminase increases.  
Judge attempts: 1; rejected outputs: 0

Retrieval queries (with LLM expansion): `Drug-induced liver injury`, `DILI`, `hepatotoxicity`, `drug-induced hepatotoxicity`, `liver injury`, `hepatic injury`, `hepatocellular injury`, `acute liver injury`, `serious liver injury`

| # | RRF score | BM25 rank | Dense rank | Section | Passage (start) |
|---|---|---|---|---|---|
| 1 | 0.2428 | 1 | 1 | Warnings and Precautions | There have been rare postmarketing reports of fatal and non-fatal hepatic failure in patients taking statins, ... |
| 2 | 0.2359 | 3 | 6 | Adverse Reactions | 6.2 Postmarketing Experience The following adverse reactions have been identified during post-approval use of ... |
| 3 | 0.2288 | 1 | 3 | Warnings and Precautions | Consider testing liver enzymes before initiating therapy and as clinically indicated thereafter. If serious he... |
| 4 | 0.2039 | 5 | 4 | Warnings and Precautions | Inform patients of the risk of myopathy and rhabdomyolysis when starting or increasing LIPITOR dosage. Instruc... |
| 5 | 0.2024 | 4 | 1 | Adverse Reactions | clinical trials. The incidence of these abnormalities was 0.2%, 0.2%, 0.6%, and 2.3% for 10, 20, 40, and 80 mg... |
| 6 | 0.2019 | 3 | 1 | Contraindications | 4 CONTRAINDICATIONS • Acute liver failure or decompensated cirrhosis [see Warnings and Precautions (5.3) ] • H... |
| 7 | 0.1974 | 3 | 1 | Adverse Reactions | Eighteen of 30 patients with persistent liver enzyme elevations continued treatment with a reduced dose of LIP... |
| 8 | 0.1774 | 6 | 5 | Adverse Reactions | 2.9 2.8 1.1 5.3 2.8 3.0 Pharyngolaryngeal pain 2.1 3.9 1.6 2.8 0.7 2.3 Other adverse reactions reported in pla... |

## 5. METFORMIN HYDROCHLORIDE / Diabetic ketoacidosis

**Verdict: Potential new signal**  
Expected label status (written before the run): not labeled: DKA appears only as a contraindication  
Judge label status: `not_labeled`

```
Potential new signal: METFORMIN HYDROCHLORIDE / Diabetic ketoacidosis.
FAERS (all reports to date): 559 reports with this drug and event vs 71.5 expected; PRR 8.00 (95% CI 7.36-8.70); IC 2.96 (IC025 2.84). Signal by Evans (PRR>=2, chi2>=4, a>=3): yes.
Label (Glumetza, NDA021748, effective 2026-09-02): no label passage describes this event as a risk of the drug.
  [Contraindications] "Acute or chronic metabolic acidosis, including diabetic ketoacidosis, with or without coma"
  [Warnings and Precautions] "anion gap acidosis (without evidence of ketonuria or ketonemia)"
```

Judge rationale: Diabetic ketoacidosis appears only as a contraindicating pre-existing condition, not as a risk of metformin. The labeled lactic acidosis is a distinct type of metabolic acidosis, explicitly characterized as lacking ketonuria or ketonemia, so it is not a broader or narrower term for this event.  
Judge attempts: 1; rejected outputs: 0

Retrieval queries (with LLM expansion): `Diabetic ketoacidosis`, `DKA`, `ketoacidosis`, `euglycemic diabetic ketoacidosis`, `euglycemic ketoacidosis`, `euglycemic DKA`, `ketoacidosis in patients with diabetes`, `diabetic acidosis`, `diabetic ketosis with acidosis`

| # | RRF score | BM25 rank | Dense rank | Section | Passage (start) |
|---|---|---|---|---|---|
| 1 | 0.2608 | 1 | 1 | Contraindications | 4 CONTRAINDICATIONS GLUMETZA is contraindicated in patients with: • Severe renal impairment (eGFR below 30 mL/... |
| 2 | 0.1844 | 2 | 2 | Warnings and Precautions | This may be due to impaired lactate clearance resulting in higher lactate blood levels. Therefore, avoid use o... |
| 3 | 0.1693 | 2 | 2 | Warnings and Precautions | ( 5.3 ) 5.1 Lactic Acidosis There have been postmarketing cases of metformin-associated lactic acidosis, inclu... |
| 4 | 0.1607 | 5 | 2 | Warnings and Precautions | Metformin decreases liver uptake of lactate increasing lactate blood levels which may increase the risk of lac... |
| 5 | 0.1588 | 7 | 5 | Warnings and Precautions | Cardiovascular collapse (shock), acute myocardial infarction, sepsis, and other conditions associated with hyp... |
| 6 | 0.1571 | 10 | 5 | Boxed Warning | Symptoms included malaise, myalgias, respiratory distress, somnolence, and abdominal pain. Laboratory abnormal... |
| 7 | 0.1551 | 13 | 4 | Warnings and Precautions | Re-evaluate eGFR 48 hours after the imaging procedure, and restart GLUMETZA if renal function is stable. • Sur... |
| 8 | 0.1453 | 17 | 7 | Warnings and Precautions | The risk of metformin accumulation and metformin-associated lactic acidosis increases with the severity of ren... |

## 6. ATORVASTATIN CALCIUM / Amyotrophic lateral sclerosis

**Verdict: Potential new signal**  
Expected label status (written before the run): plausibly not labeled  
Judge label status: `not_labeled`

```
Potential new signal: ATORVASTATIN CALCIUM / Amyotrophic lateral sclerosis.
FAERS (all reports to date): 133 reports with this drug and event vs 24.1 expected; PRR 5.87 (95% CI 4.92-7.00); IC 2.44 (IC025 2.18). Signal by Evans (PRR>=2, chi2>=4, a>=3): yes.
Label (Lipitor, NDA020702, effective 2024-04-15): no label passage describes this event as a risk of the drug.
```

Judge rationale: None of the passages mention amyotrophic lateral sclerosis or motor neuron disease. The neuromuscular events that are described (peripheral neuropathy, myasthenia gravis, myopathy, immune-mediated necrotizing myopathy) are distinct disease entities, not broader or narrower terms for ALS.  
Judge attempts: 1; rejected outputs: 0

Retrieval queries (with LLM expansion): `Amyotrophic lateral sclerosis`, `ALS`, `Lou Gehrig's disease`, `motor neuron disease`, `motor neurone disease`, `MND`, `Charcot disease`, `amyotrophic lateral sclerosis-like syndrome`, `ALS-like syndrome`

| # | RRF score | BM25 rank | Dense rank | Section | Passage (start) |
|---|---|---|---|---|---|
| 1 | 0.2436 | 1 | 1 | Adverse Reactions | There have been rare reports of cognitive impairment (e.g., memory loss, forgetfulness, amnesia, memory impair... |
| 2 | 0.1611 | 2 | 8 | Warnings and Precautions | There have been rare postmarketing reports of fatal and non-fatal hepatic failure in patients taking statins, ... |
| 3 | 0.1423 | - | 2 | Warnings and Precautions | Inform patients of the risk of myopathy and rhabdomyolysis when starting or increasing the LIPITOR dosage. Ins... |
| 4 | 0.1415 | - | 2 | Adverse Reactions | 6.2 Postmarketing Experience The following adverse reactions have been identified during post-approval use of ... |
| 5 | 0.1402 | - | 3 | Warnings and Precautions | Inform patients of the risk of myopathy and rhabdomyolysis when starting or increasing the LIPITOR dosage. Ins... |
| 6 | 0.1385 | - | 1 | Adverse Reactions | 6 ADVERSE REACTIONS The following important adverse reactions are described below and elsewhere in the labelin... |
| 7 | 0.1304 | - | 6 | Warnings and Precautions | Treatment with immunosuppressive agents may be required. Discontinue LIPITOR if IMNM is suspected. 5.3 Hepatic... |
| 8 | 0.1267 | - | 5 | Warnings and Precautions | Consider testing liver enzymes before initiating therapy and as clinically indicated thereafter. If serious he... |

## Caveats

- FAERS is a spontaneous reporting system: reports reflect associations, not causation, and are affected by under-reporting, duplicates and missing data.
- Disproportionality can reflect confounding by indication (the disease being treated) or stimulated reporting after publicity, not a drug effect.
- Report counts come from openFDA count queries and are not de-duplicated; reports without openFDA drug-name harmonization are excluded.
- Label status is checked against the current FDA label, even when an as-of date is set for the statistics.
- Research/portfolio tool. Not medical advice and not a validated pharmacovigilance system.
