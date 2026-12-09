# MASTER PROFESSIONAL PROFILE — [Your name]

> **Version:** 1.0 · **Date:** [dd/mm/yyyy] · **Sources:** career interview, CV, LinkedIn
>
> **Warning:** contains personal and salary data. It stays on your computer only (`.gitignore` already keeps it out of Git).
>
> **Evidence legend:** ✅ Proven by experience · 🎓 Training · 📖 Theoretical knowledge · 👋 Brief contact · 🔧 To develop

This is a template. Copy it to `profile/MASTER_PROFILE.md` and fill it in with Claude's help (see `profile/README.md`). The agents read the whole file, so write only what is true and what you can defend in an interview.

---

## 1. Professional summary
[Who you are, in 4 or 5 sentences.]

## 2. Current situation and timeline
[Are you employed? Since when have you been looking? Any deadlines?]

## 3. Work history
### [Company] — [city] · [start] – [end]
[What you did day to day, not only what is on your CV.]

### Education
### Languages

## 4. Metrics — defensible versions
| Metric | What you can claim | What you cannot claim |
|---|---|---|

## 5. Skills matrix
### Hard skills
| Skill | Level | Evidence |
|---|---|---|
| [Skill] | ✅ | [Where and how you used it] |

### Soft skills
| Skill | Level | Evidence |
|---|---|---|

## 6. Seniority assessment
[Junior, mid or senior, and why. Years alone do not decide it.]

## 7. SWOT analysis
### Strengths
### Weaknesses
### Opportunities
### Threats
### Transferable skills

## 8. Recommended roles
These levels are used by A1 (`config/prefilter.toml`), A3 and A5. If you change them here, change the rules too.

**Level 1 — Strong match**
- [Role]

**Level 2 — Competitive**
- [Role]

**Level 3 — Transition**
- [Role]

**Level 4 — Alternative**
- [Role]

## 9. Skill gaps
## 10. Development plan
## 11. Corrections to your CV and LinkedIn

## 12. Interview stories (STAR method)
### [Story title]
- **Situation:**
- **Task:**
- **Action:**
- **Result:** [only defensible numbers, from section 4]

## 13. Job search criteria
```yaml
target_roles:
  role_tier_1: []
  role_tier_2: []
  role_tier_3: []
  role_tier_4_alternative: []
locations: []           # where you accept hybrid or on-site work
work_mode: [remote, hybrid, onsite]
languages: []
compensation_eur_gross_year:
  minimum:              # also in config/ranking.toml
  target_min:
  target_max:
avoid: []
```

## 14. Open points
[What still needs to be confirmed.]
