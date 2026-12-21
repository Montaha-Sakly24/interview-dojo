"""Structured outputs the LLM must return.

The JSON schema of these models is sent to Ollama, which constrains generation
to match it; Pydantic then validates the result. The field descriptions are
part of the prompt, so they are written for the model.

Small local models don't always follow instructions, so validators clean up
the most common mistakes deterministically instead of trusting the model.
"""

from typing import Literal

from pydantic import BaseModel, Field, field_validator

Seniority = Literal["intern", "junior", "mid", "senior", "lead"]


def split_skill_list(values: list[str]) -> list[str]:
    """Flatten items like "Backend: Python, FastAPI" into ["Python", "FastAPI"], deduplicated."""
    skills: list[str] = []
    seen: set[str] = set()
    for value in values:
        if ":" in value:  # drop a category prefix such as "Databases:"
            value = value.split(":", 1)[1]
        for part in _split_outside_parentheses(value):
            skill = part.strip(" .-–")
            if skill and skill.lower() not in seen:
                seen.add(skill.lower())
                skills.append(skill)
    return skills


def _split_outside_parentheses(text: str) -> list[str]:
    """Split on , ; | • and newlines, but keep "models (Llama, Mistral)" whole."""
    parts, current, depth = [], [], 0
    for char in text:
        if char == "(":
            depth += 1
        elif char == ")":
            depth = max(depth - 1, 0)
        if depth == 0 and char in ",;|•\n":
            parts.append("".join(current))
            current = []
        else:
            current.append(char)
    parts.append("".join(current))
    return parts


class Experience(BaseModel):
    title: str = Field(description="Role or project name, e.g. 'Backend Developer Intern'")
    organization: str | None = Field(
        default=None, description="Company or school name only, if stated"
    )
    summary: str = Field(description="One sentence on what the candidate did")


class Education(BaseModel):
    degree: str = Field(description="Degree or diploma name")
    institution: str | None = Field(default=None, description="School or university")
    year: str | None = Field(default=None, description="Graduation year or date range")


class CandidateProfile(BaseModel):
    full_name: str | None = Field(
        default=None, description="The candidate's name, usually the first line of the CV"
    )
    headline: str = Field(description="One-line professional summary of the candidate")
    seniority: Seniority = Field(
        description="intern for students, junior under 2 years of work, mid 2-5, senior 5+"
    )
    skills: list[str] = Field(
        description="One technical skill per item (e.g. 'Python', 'Docker'), never a category"
    )
    soft_skills: list[str] = Field(
        default_factory=list, description="One interpersonal skill per item"
    )
    experiences: list[Experience] = Field(
        default_factory=list, description="Jobs, internships and projects, most relevant first"
    )
    education: list[Education] = Field(default_factory=list)
    languages: list[str] = Field(
        default_factory=list, description="Spoken languages with level, e.g. 'French (B2)'"
    )

    @field_validator("skills", "soft_skills")
    @classmethod
    def _flatten(cls, values: list[str]) -> list[str]:
        return split_skill_list(values)


class JobRequirements(BaseModel):
    role: str = Field(description="Normalized job title in English, e.g. 'AI Engineer Intern'")
    seniority: Seniority = Field(description="Seniority level the offer targets")
    required_skills: list[str] = Field(
        description="One skill explicitly required per item, never a category"
    )
    nice_to_have_skills: list[str] = Field(
        default_factory=list, description="One optional or 'a plus' skill per item"
    )
    responsibilities: list[str] = Field(description="Main duties, short phrases")
    interview_focus: list[str] = Field(
        description=(
            "3 to 6 concrete interview topics for this role, phrased as abilities to probe, "
            "e.g. 'Designing a RAG pipeline', 'REST API design'. Not a copy of the skills."
        )
    )

    @field_validator("required_skills", "nice_to_have_skills")
    @classmethod
    def _flatten(cls, values: list[str]) -> list[str]:
        return split_skill_list(values)
