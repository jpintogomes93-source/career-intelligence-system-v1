"""The formats A6 uses: the preparation for one job, and each step of a mock interview."""

from typing import Literal

from pydantic import BaseModel, Field


# -------------------------------------------------------------- preparation
class PreparedQuestion(BaseModel):
    question: str = Field(description="In the interview language")
    kind: Literal["personal", "behavioural", "technical", "motivation", "practical"]
    suggested_answer: str = Field(description="In the interview language, 2-5 spoken sentences")
    evidence: str = Field(description="What in the profile supports this answer")


class GapAnswer(BaseModel):
    gap: str
    answer: str = Field(description="An honest answer, in the interview language")


class InterviewPrep(BaseModel):
    main_message: str = Field(description="The one idea to leave with the interviewer, in the interview language")
    company_brief: list[str] = Field(description="What to know about the company, only from the company report")
    role_brief: list[str] = Field(description="What the job really is and its main challenges")
    introduction: str = Field(description="'Tell me about yourself', in the interview language, under 1 minute")
    questions: list[PreparedQuestion] = Field(description="8 to 10 likely questions")
    gap_answers: list[GapAnswer]
    questions_to_ask: list[str] = Field(description="Smart questions for the interviewer, in the interview language")
    avoid: list[str] = Field(description="Claims or topics to avoid")
    prepare_before: list[str] = Field(description="Decisions to make and things to check before the interview")


# ----------------------------------------------------------- mock interview
class Evaluation(BaseModel):
    score: int = Field(ge=1, le=5)
    strengths: list[str]
    improvements: list[str]
    better_answer: str = Field(description="A better version, in the interview language, using only true facts")


class FinalAssessment(BaseModel):
    summary: str
    strongest: list[str]
    to_improve: list[str]
    practise_next: list[str]


class MockStep(BaseModel):
    """What the interviewer returns at each step."""

    evaluation: Evaluation | None = Field(description="Of the last answer; null before the first question")
    next_question: str | None = Field(description="null when the interview is over")
    final: FinalAssessment | None = Field(description="Only when the interview is over")
