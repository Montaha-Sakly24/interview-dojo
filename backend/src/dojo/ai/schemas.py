"""Structured outputs the LLM must return.

The JSON schema of these models is sent to Ollama, which constrains generation
to match it; Pydantic then validates the result. The field descriptions are
part of the prompt, so they are written for the model.

Small local models don't always follow instructions, so validators clean up
the most common mistakes deterministically instead of trusting the model.
"""

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

Seniority = Literal["intern", "junior", "mid", "senior", "lead"]


def _require_every_field(schema: dict[str, Any]) -> None:
    schema["required"] = list(schema["properties"])


class Extracted(BaseModel):
    """Base of what the model extracts from a document: it must write every field.

    A field with a default is optional in a JSON schema, so the model may skip it: it
    sometimes left out every experience of a CV. Required, it has to look, and says null
    or [] when there is nothing. Python keeps the defaults, so saved profiles stay readable.
    """

    model_config = ConfigDict(json_schema_extra=_require_every_field)


# "Strong PostgreSQL skills: indexing, …" names a skill; "Backend: Python, …" a category.
_REQUIREMENT_WORDS = {"skill", "skills", "experience", "knowledge", "proficiency", "expertise"}
_PREFIX_FILLER = _REQUIREMENT_WORDS | {
    "strong", "solid", "good", "proven", "excellent", "deep", "advanced", "hands-on",
    "of", "in", "with", "on", "a", "an", "the",
}  # fmt: skip
_GENERIC = {
    "technical", "backend", "frontend", "database", "databases", "language", "languages",
    "programming", "tools", "frameworks", "cloud", "devops", "testing", "data", "soft",
}  # fmt: skip


def _named_skill(prefix: str) -> str | None:
    """The skill a requirement-style prefix names ("Strong PostgreSQL skills" → PostgreSQL)."""
    words = prefix.split()
    if not _REQUIREMENT_WORDS & {w.lower() for w in words}:
        return None
    core = [w for w in words if w.lower() not in _PREFIX_FILLER]
    if not core or all(w.lower() in _GENERIC for w in core):
        return None
    return " ".join(core)


def split_skill_list(values: list[str]) -> list[str]:
    """Flatten items like "Backend: Python, FastAPI" into ["Python", "FastAPI"], deduplicated.

    A prefix that names a skill is kept, with the details in parentheses:
    "Strong PostgreSQL skills: indexing, transactions" → "PostgreSQL (indexing, transactions)".
    """
    skills: list[str] = []
    seen: set[str] = set()
    for value in values:
        if ":" in value:
            prefix, value = value.split(":", 1)
            named = _named_skill(prefix)
            if named:  # one skill with its details
                details = [p.strip(" .-–") for p in _split_outside_parentheses(value)]
                value = f"{named} ({', '.join(d for d in details if d)})"
                if value.lower() not in seen:
                    seen.add(value.lower())
                    skills.append(value)
                continue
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


class Experience(Extracted):
    title: str = Field(description="Role or project name, e.g. 'Backend Developer Intern'")
    organization: str | None = Field(
        default=None, description="Company or school name only, if stated"
    )
    summary: str = Field(description="One sentence on what the candidate did")


class Education(Extracted):
    degree: str = Field(description="Degree or diploma name")
    institution: str | None = Field(default=None, description="School or university")
    year: str | None = Field(default=None, description="Graduation year or date range")


class CandidateProfile(Extracted):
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
        default_factory=list, description="Jobs and internships, most relevant first"
    )
    # Asked for apart, then merged into experiences: with one list for both, the model
    # stopped after the jobs, whatever the prompt said, and a student's CV lost its projects.
    projects: list[Experience] = Field(
        default_factory=list,
        exclude=True,
        description="Personal, school and open-source projects, one item each",
    )
    education: list[Education] = Field(default_factory=list)
    languages: list[str] = Field(
        default_factory=list, description="Spoken languages with level, e.g. 'French (B2)'"
    )

    @field_validator("skills", "soft_skills")
    @classmethod
    def _flatten(cls, values: list[str]) -> list[str]:
        return split_skill_list(values)

    @model_validator(mode="after")
    def _projects_are_experiences(self) -> "CandidateProfile":
        known = {e.title.casefold() for e in self.experiences}
        self.experiences += [p for p in self.projects if p.title.casefold() not in known]
        self.projects = []
        return self


class JobRequirements(Extracted):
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
