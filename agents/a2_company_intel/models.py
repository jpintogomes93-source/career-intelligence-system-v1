"""The format of an A2 company report. The LLM must answer exactly in this format."""

from typing import Literal

from pydantic import BaseModel, Field

from agents.common.models import Finding


class CompanyReport(BaseModel):
    company_identified: bool = Field(description="False if it is not clear which company this is")
    summary: str = Field(description="2-3 sentences: what the company does and its situation")
    identification: list[Finding] = Field(description="Sector, headquarters, size, countries")
    health: list[Finding] = Field(description="Recent news, layoffs, growth, finances, investment, acquisitions")
    culture: list[Finding] = Field(description="Employee reviews, management, work-life balance, turnover")
    strategy: list[Finding] = Field(description="Products, markets, competitors, technologies, strategy")
    strengths: list[str]
    risks: list[str]
    questions_to_ask: list[str] = Field(description="What the user should find out in an interview")
    unknown: list[str] = Field(description="Important points for which no information was found")
    stability: Literal["good", "mixed", "concerning", "unknown"]
    stability_reason: str

    def check_sources(self) -> "CompanyReport":
        """A 'fact' must have a link. Without one it is marked 'unverified' (CLAUDE.md rule 4)."""
        for finding in self.identification + self.health + self.culture + self.strategy:
            finding.check_source()
        return self
