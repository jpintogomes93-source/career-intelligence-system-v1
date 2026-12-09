"""The LLM writes WHY each shortlisted job is recommended (brief: "is it worth applying?").

One single LLM call for the whole shortlist, to save the Claude Pro usage limit.
The LLM receives the order and the scores already decided by the code and must
not change them: it only explains.
"""

import json
from typing import Literal

from pydantic import BaseModel, Field

from agents.common import llm

SYSTEM = """\
You help the candidate decide which jobs are worth applying to. You receive a shortlist that was
ALREADY ranked by code, with A3's analysis of each job. Do not change the order, the
category or the scores, and do not add jobs.

For each job write, in European Portuguese (Portugal), short and concrete:
- why_recommended: 2-3 sentences on why it is on the list, based only on the analysis given;
- worth_applying: "sim", "talvez" or "não";
- next_step: one practical action (e.g. what to stress in the CV, what to check first).
Never invent facts about the job or the company: use only what is in the input.
"""


class Explanation(BaseModel):
    job_id: str
    why_recommended: str
    worth_applying: Literal["sim", "talvez", "não"]
    next_step: str


class ShortlistExplanations(BaseModel):
    items: list[Explanation] = Field(description="One entry per job, same job_id as the input")


def explain(items: list[dict], ask=llm.ask) -> tuple[dict[str, Explanation], llm.LLMUsage]:
    """`items`: job_id, title, company, category, final_score, analysis (A3 dict). Returns {job_id: explanation}."""
    compact = [
        {
            "job_id": item["job_id"],
            "title": item["title"],
            "company": item["company"],
            "category": item["category"],
            "final_score": item["final_score"],
            "compatibility_score": item["analysis"]["compatibility_score"],
            "summary": item["analysis"]["summary"],
            "facts": item["analysis"]["facts"],
            "profile_level": item["analysis"]["profile_level"],
            "gaps": item["analysis"]["gaps"],
            "red_flags": item["analysis"]["red_flags"],
            "score_justification": item["analysis"]["score_justification"],
            "company": {key: item["company_report"][key] for key in ("summary", "stability", "stability_reason", "risks")}
                       if item.get("company_report") else "not researched yet",
        }
        for item in items
    ]
    prompt = "Shortlist (already ranked):\n" + json.dumps(compact, ensure_ascii=False, indent=1)
    answer, usage = ask(prompt, SYSTEM, ShortlistExplanations)
    return {e.job_id: e for e in answer.items if e.job_id in {i["job_id"] for i in items}}, usage
