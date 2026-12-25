# START HERE — your instructions

This folder is the starter kit for the PV Signal Triage project. Claude Code reads `CLAUDE.md` automatically, so it already knows the plan, the rules, and where the domain knowledge lives. Your job is setup, pasting one prompt per day, and reviewing the results.

## What's in the folder

| File | For | What it does |
|---|---|---|
| `START_HERE.md` | You | This guide |
| `CLAUDE.md` | Claude Code | Auto-loaded every session: project summary + ground rules |
| `PROJECT_PLAN.md` | Both | Full spec: architecture, evaluation design, limitations, schedule |
| `docs/PV_PRIMER.md` | Both | Pharmacovigilance concepts, exact formulas, reference test values. **Read this yourself before interviews.** |
| `docs/OPENFDA_NOTES.md` | Claude Code | API notes and quirks to verify |
| `prompts/day1.md` … `day6.md` | You | Paste one per day into Claude Code |
| `.gitignore`, `.env.example` | Both | Keep secrets and caches out of git from the first commit |

---

## Day 0: one-time setup (~30–45 min)

**1. Get API keys**
- **openFDA (free):** open.fda.gov/apis/authentication
- **LLM:** Anthropic console (or OpenAI). **Set a monthly spend limit of $10–20 before creating the key.** Expected usage is ~$5–10.

**2. Download the SrLC data**
Go to FDA's "Drug Safety-related Labeling Changes" page, find the download/export option, and save the file. Note its format (CSV/Excel) and roughly how many rows. You'll put it in `data/raw/` in step 5.

**3. Create the GitHub repo**
On github.com, logged in as **anshcpatel11**: New repository → name `pv-signal-triage` → **Public** → do **not** add a README, .gitignore, or license (the starter already has them) → Create.

**4. Set up the folder** (VS Code terminal, one command at a time)
```bash
cd ~/Downloads/"ML Projects"
```
Unzip the starter here and rename the folder to `pv-signal-triage`, then:
```bash
cd pv-signal-triage
```
```bash
git init
```
```bash
git add .
```
```bash
git commit -m "Project scaffold: plan, primer, prompts"
```
```bash
git branch -M main
```
```bash
git remote add origin https://github.com/anshcpatel11/pv-signal-triage.git
```
```bash
git push -u origin main
```
**If the push fails with "permission denied" or a 403:** your Mac is probably signed in to git as your other GitHub account (the one that owns weather-screener). Sign in as anshcpatel11 (for example with `gh auth login`, or by updating the GitHub entry in Keychain Access), then push again.

**5. Add your data and secrets**
- Move the SrLC download into `data/raw/`
- Create your secrets file:
```bash
cp .env.example .env
```
Open `.env` in VS Code and paste in your real keys. Then confirm git ignores it:
```bash
git status
```
`.env` must **not** appear in the list. If it does, stop and ask before committing anything.

**6. Python environment**
```bash
conda create -n pv-signal python=3.12 -y
```
```bash
conda activate pv-signal
```

---

## Each day

1. Open the `pv-signal-triage` folder in VS Code and run `conda activate pv-signal`.
2. Start Claude Code and paste the contents of `prompts/dayN.md` (everything below the line).
3. **Optional but recommended:** start in plan mode so Claude Code proposes its approach before writing code. Read the plan, then approve it.
4. When it finishes, read its end-of-day report. Then ask it: *"Explain what you built today and why, as if I had to defend it in an interview."* You need to own this project, not just have it.
5. Merge using the commands it gives you, **one at a time**. They'll include `--no-edit`, so no editor opens.
6. Bring the report back to our chat if anything looks off, or once Day 4's results are in.

**Your manual tasks during the build:**
- **Day 3 → 4:** fill in the `correct?` column in `data/processed/mapping_review.csv` (40 rows, about 20–30 minutes)
- **Day 4:** label the judge evaluation template (~80 pairs). Claude Code will generate it.

## Safety reminders
- Never paste API keys into a prompt, a chat, or a screenshot.
- Check your LLM spend once or twice during the build.
- Terminal tips: if you see `(END)`, press `q`. If you land in vim with `-- INSERT --`, press `Esc`, type `:wq`, and press Enter.

## When it's done
Bring the Day 6 "numbers for resume" summary back to our chat. We'll write the bullet from real results and do the resume overhaul.
