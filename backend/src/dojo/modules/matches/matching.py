"""Compares a candidate profile with job requirements. Pure functions: no DB, no LLM.

Like the report scores, the match is computed in code: the same CV and offer
always give the same result, and every level can be explained.

Levels, for each skill the job asks for:
- strong:  in the CV's skill list AND used in an experience (claimed and shown)
- basic:   only listed, or only mentioned in an experience
- partial: a related skill (e.g. "machine learning" for "deep learning")
- missing: no trace in the CV
"""

import re
from dataclasses import dataclass, field
from typing import Any, Literal

Level = Literal["strong", "basic", "partial", "missing"]
Importance = Literal["required", "nice_to_have"]

LEVEL_VALUE: dict[Level, float] = {"strong": 1.0, "basic": 0.7, "partial": 0.4, "missing": 0.0}
IMPORTANCE_WEIGHT: dict[Importance, int] = {"required": 2, "nice_to_have": 1}

# Common spellings of the same skill. Keys and values are already normalized.
ALIASES = {
    "js": "javascript",
    "ts": "typescript",
    "reactjs": "react",
    "react js": "react",
    "nodejs": "node",
    "node js": "node",
    "nextjs": "next",
    "next js": "next",
    "vuejs": "vue",
    "postgres": "postgresql",
    "k8s": "kubernetes",
    "ml": "machine learning",
    "dl": "deep learning",
    "ai": "artificial intelligence",
    "llm": "large language model",
    "llms": "large language model",
    "apis": "api",
    "genai": "generative ai",
    "gen ai": "generative ai",
    "rag": "retrieval augmented generation",
    "nlp": "natural language processing",
    "ci cd": "ci/cd",
    "cicd": "ci/cd",
    "rest": "rest api",
    "restful api": "rest api",
    "sklearn": "scikit learn",
    "golang": "go",
}

# A specific skill proves the general one: Qdrant experience IS vector database experience.
CATEGORIES = {
    "vector database": {"qdrant", "pgvector", "pinecone", "faiss", "chroma", "weaviate", "milvus"},
    "large language model": {
        "langchain",
        "langgraph",
        "llamaindex",
        "ollama",
        "retrieval augmented generation",
    },
    "sql": {"postgresql", "mysql", "sqlite", "sql server", "oracle"},
    "ci/cd": {"github action", "gitlab ci", "jenkins", "circleci", "azure devops"},
    "message queue": {"kafka", "rabbitmq", "amazon sqs", "nats"},
    "javascript": {"typescript", "react", "node", "vue", "angular", "next"},
    "container": {"docker", "kubernetes"},
    "cloud": {"aws", "azure", "gcp"},
    "machine learning": {"deep learning", "scikit learn", "pytorch", "tensorflow"},
    "backend framework": {
        "fastapi",
        "django",
        "flask",
        "spring",
        "springboot",
        "express",
        "laravel",
    },
}

# Related skills: having one counts as a partial match for the other.
RELATED = [
    {"machine learning", "deep learning", "scikit learn", "pytorch", "tensorflow"},
    {
        "large language model",
        "generative ai",
        "retrieval augmented generation",
        "langchain",
        "langgraph",
        "llamaindex",
        "prompt engineering",
    },
    {"vector database", "qdrant", "pgvector", "pinecone", "faiss", "chroma", "weaviate"},
    {"postgresql", "mysql", "sql", "sqlite", "sql server", "oracle"},
    {"docker", "kubernetes", "container"},
    {"ci/cd", "github action", "gitlab ci", "jenkins", "circleci", "azure devops"},
    {"message queue", "kafka", "rabbitmq", "amazon sqs", "nats"},
    {"aws", "azure", "gcp", "cloud"},
    {"react", "vue", "angular", "svelte", "next"},
    {"fastapi", "django", "flask", "spring", "springboot", "express", "laravel", "node"},
]


# Words that end in "s" but aren't plurals.
NOT_PLURAL = {
    "kubernetes",
    "redis",
    "pandas",
    "jenkins",
    "analytics",
    "statistics",
    "sass",
    "less",
    "express",
    "aws",
    "postgres",
    "graphics",
    "ethics",
    "devops",
    "mlops",
    "linux",
}


# Words around a skill that say nothing about the skill itself.
FILLER = re.compile(
    r"^(?:(?:a|an|any|one|another|other|good|solid|strong|proven|basic|"
    r"hands? on|practical|professional|working|deep)\s+)*"
    r"(?:(?:experience|knowledge|familiarity|proficiency|understanding|expertise|skill)"
    r"\s+(?:with|in|of)\s+)?"
)


def _singular(word: str) -> str:
    if word in NOT_PLURAL or len(word) <= 4 or not word.endswith("s") or word.endswith("ss"):
        return word
    return word[:-3] + "y" if word.endswith("ies") else word[:-1]


def normalize(skill: str) -> str:
    """Lowercase, unify punctuation, drop plurals and apply aliases."""
    text = skill.lower().replace(".js", " js").replace("-", " ").replace("_", " ")
    text = re.sub(r"[^a-z0-9+#/ ]+", " ", text)
    words = [_singular(w) for w in text.split()]
    text = " ".join(words)
    text = FILLER.sub("", text)  # "experience with LLMs", "another backend framework"
    return ALIASES.get(text, text)


_PARENS = re.compile(r"\([^()]*\)")
_OR = r"\s+or\s+|\s*/\s*(?!cd\b)|\s*\|\s*"
_AND = r"\s+and\s+|\s*&\s*|\s*,\s*"


def _split_outside_parentheses(text: str, pattern: str) -> list[str]:
    """Split on `pattern`, but keep "message queues (Kafka or RabbitMQ)" whole."""
    groups: list[str] = []

    def hide(m: re.Match[str]) -> str:
        groups.append(m.group(0))
        return f"\x00{len(groups) - 1}\x00"

    masked = _PARENS.sub(hide, text)
    parts = re.split(pattern, masked, flags=re.I)
    return [re.sub(r"\x00(\d+)\x00", lambda m: groups[int(m.group(1))], p) for p in parts]


def alternatives(skill: str) -> list[str]:
    """'Python or Java' → both count; 'Docker/Kubernetes' too."""
    parts = _split_outside_parentheses(skill, _OR)
    return [part for part in parts if normalize(part)]  # raw: _all_of still needs the commas


def all_of(skill: str) -> list[str]:
    """'LLMs and prompt engineering' → both are needed."""
    parts = _split_outside_parentheses(skill, _AND)
    return [p for p in (normalize(part) for part in parts) if p]


def examples(part: str) -> tuple[str, list[str]]:
    """'message queues (Kafka or RabbitMQ)' → ('message queue', ['kafka', 'rabbitmq']).

    What is in parentheses gives examples of the skill: any of them proves it.
    """
    main = normalize(_PARENS.sub(" ", part))
    inner = " , ".join(g[1:-1] for g in _PARENS.findall(part))
    found = (
        re.sub(r"^(?:e g|eg|such a|like|including|for example)\s+", "", normalize(x))
        for x in re.split(rf"{_AND}|{_OR}", inner, flags=re.I)
    )
    return main, [x for x in found if x]


def _forms(skill: str) -> set[str]:
    """A normalized skill plus its short spellings: free text says "LLM", not the long form."""
    return {skill, *(short for short, long in ALIASES.items() if long == skill)}


def mentions(text: str, skill: str) -> bool:
    return any(
        re.search(rf"(?<![a-z0-9]){re.escape(form)}(?![a-z0-9])", text) for form in _forms(skill)
    )


def _related(a: str, b: str) -> bool:
    if any(a in group and b in group for group in RELATED):
        return True
    ta, tb = set(a.split()), set(b.split())
    return len(ta & tb) / len(ta | tb) >= 0.5  # e.g. "rest api design" vs "rest api"


@dataclass
class SkillMatch:
    skill: str  # as written in the offer
    importance: Importance
    level: Level
    matched_with: str | None = None  # the CV skill or experience that matched
    evidence: str | None = None  # the experience where the skill was used


@dataclass
class MatchResult:
    score: int  # 0-100, weighted coverage of the job's skills
    skills: list[SkillMatch]
    required_covered: int = 0  # required skills at strong or basic level
    required_total: int = 0
    strengths: list[str] = field(default_factory=list)  # strong skills, required first
    gaps: list[str] = field(default_factory=list)  # missing/partial, required first


def match_profile(candidate: dict[str, Any], job: dict[str, Any]) -> MatchResult:
    wanted: list[tuple[str, Importance]] = [
        *((s, "required") for s in job.get("required_skills", [])),
        *((s, "nice_to_have") for s in job.get("nice_to_have_skills", [])),
    ]
    if not wanted:
        raise ValueError("The job offer lists no skills to compare.")

    profile = _Profile(
        listed={normalize(s): s for s in candidate.get("skills", []) if s.strip()},
        experiences=[
            (exp, normalize(f"{exp.get('title', '')} {exp.get('summary', '')}"))
            for exp in candidate.get("experiences", [])
        ],
        headline=normalize(candidate.get("headline") or ""),
    )
    skills = [_match_one(skill, importance, profile) for skill, importance in wanted]

    total = sum(IMPORTANCE_WEIGHT[s.importance] for s in skills)
    earned = sum(IMPORTANCE_WEIGHT[s.importance] * LEVEL_VALUE[s.level] for s in skills)
    required = [s for s in skills if s.importance == "required"]
    ordered = sorted(skills, key=lambda s: s.importance != "required")  # required first
    return MatchResult(
        score=round(100 * earned / total),
        skills=skills,
        required_covered=sum(1 for s in required if s.level in ("strong", "basic")),
        required_total=len(required),
        strengths=[s.skill for s in ordered if s.level == "strong"],
        gaps=[s.skill for s in ordered if s.level in ("missing", "partial")],
    )


@dataclass
class _Profile:
    listed: dict[str, str]  # normalized skill → as written in the CV
    experiences: list[tuple[dict[str, Any], str]]  # experience, normalized text
    headline: str


def _match_one(skill: str, importance: Importance, profile: _Profile) -> SkillMatch:
    best = SkillMatch(skill=skill, importance=importance, level="missing")
    for alt in alternatives(skill):
        found = _match_all_of(alt, profile) or _match_inside(examples(alt)[0], profile)
        if found and LEVEL_VALUE[found[0]] > LEVEL_VALUE[best.level]:
            best = SkillMatch(skill, importance, *found)
    return best


Found = tuple[Level, str | None, str | None]  # level, matched_with, evidence


def _match_all_of(alt: str, profile: _Profile) -> Found | None:
    parts = [p for p in _split_outside_parentheses(alt, _AND) if any(examples(p))]
    if len(parts) <= 1:
        return _match_single(alt, profile)
    results = [_match_single(part, profile) for part in parts]
    matched = [r for r in results if r is not None]
    if not matched:
        return None
    if len(matched) < len(results):  # only some of what's needed
        return ("partial", matched[0][1], matched[0][2])
    weakest = min(matched, key=lambda r: LEVEL_VALUE[r[0]])
    return (weakest[0], None, next((r[2] for r in matched if r[2]), None))


def _match_single(part: str, profile: _Profile) -> Found | None:
    main, shown_by = examples(part)
    alt = main or shown_by[0]
    accepted = {  # the skill, a specific kind of it, or one of the offer's examples
        a for skill in (main, *shown_by) if skill for a in (skill, *CATEGORIES.get(skill, set()))
    }
    listed_as = next((profile.listed[n] for n in profile.listed if n in accepted), None)
    used_in = next(
        (exp for exp, text in profile.experiences if any(mentions(text, a) for a in accepted)),
        None,
    )
    evidence = used_in.get("title") if used_in else None
    if listed_as:
        return ("strong" if used_in else "basic", listed_as, evidence)
    if used_in or any(mentions(profile.headline, a) for a in accepted):
        return ("basic", None, evidence)
    related = next((orig for norm, orig in profile.listed.items() if _related(alt, norm)), None)
    return ("partial", related, None) if related else None


def _match_inside(alt: str, profile: _Profile) -> Found | None:
    """'evaluation of RAG systems': the candidate has RAG, not necessarily its evaluation."""
    if " " not in alt:
        return None
    for norm, original in profile.listed.items():
        if mentions(alt, norm):
            return ("partial", original, None)
    for term in VOCABULARY:
        if mentions(alt, term):
            used_in = next((e for e, text in profile.experiences if mentions(text, term)), None)
            if used_in:
                return ("partial", None, used_in.get("title"))
    return None


# Every skill name the matcher knows, to spot one inside a longer phrase.
VOCABULARY = sorted(
    {*ALIASES.values(), *CATEGORIES, *(s for group in CATEGORIES.values() for s in group)}
    | {s for group in RELATED for s in group},
    key=len,
    reverse=True,
)
