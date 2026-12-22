"""Unit tests for CV ↔ job offer skill matching: pure functions, no DB, no LLM."""

import pytest

from dojo.modules.matches.matching import match_profile, normalize

CANDIDATE = {
    "headline": "Full-stack developer and AI enthusiast",
    "skills": ["Python", "React.js", "LangChain", "Qdrant", "PostgreSQL", "Docker"],
    "experiences": [
        {"title": "AI intern", "summary": "Built a RAG assistant with LangChain and Qdrant"},
        {"title": "Web project", "summary": "A React app with a Node.js API"},
    ],
}


def levels(job: dict) -> dict[str, str]:
    return {m.skill: m.level for m in match_profile(CANDIDATE, job).skills}


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("Node.js", "node"),
        ("React.js", "react"),
        ("LLMs", "large language model"),
        ("Vector databases", "vector database"),
        ("Kubernetes", "kubernetes"),  # not a plural
        ("Redis", "redis"),
        ("Libraries", "library"),
        ("A backend framework", "backend framework"),
        ("CI/CD", "ci/cd"),
    ],
)
def test_normalize(raw: str, expected: str) -> None:
    assert normalize(raw) == expected


def test_listed_and_used_is_strong_listed_only_is_basic() -> None:
    result = levels({"required_skills": ["LangChain", "Docker"]})

    assert result == {"LangChain": "strong", "Docker": "basic"}


def test_a_specific_tool_proves_its_category() -> None:
    result = levels({"required_skills": ["Vector databases", "LLMs", "SQL", "JavaScript"]})

    # Qdrant is a vector DB, LangChain is LLM work, PostgreSQL is SQL, React is JavaScript.
    assert result == {
        "Vector databases": "strong",
        "LLMs": "strong",
        "SQL": "basic",
        "JavaScript": "strong",
    }


def test_mentioned_in_an_experience_only_is_basic_with_evidence() -> None:
    match = match_profile(CANDIDATE, {"required_skills": ["Node.js"]}).skills[0]

    assert match.level == "basic"
    assert match.evidence == "Web project"


def test_related_skill_is_partial() -> None:
    match = match_profile(CANDIDATE, {"required_skills": ["MySQL"]}).skills[0]

    assert match.level == "partial"
    assert match.matched_with == "PostgreSQL"


def test_alternatives_take_the_best_level() -> None:
    assert levels({"required_skills": ["Java or Python"]}) == {"Java or Python": "basic"}
    assert levels({"required_skills": ["Rust / LangChain"]}) == {"Rust / LangChain": "strong"}


def test_missing_skill() -> None:
    assert levels({"required_skills": ["Terraform"]}) == {"Terraform": "missing"}


def test_score_weighs_required_skills_twice() -> None:
    # Required LangChain (strong: 2 × 1.0) + nice-to-have Terraform (missing: 1 × 0) → 2 / 3.
    result = match_profile(
        CANDIDATE, {"required_skills": ["LangChain"], "nice_to_have_skills": ["Terraform"]}
    )

    assert result.score == 67
    assert (result.required_covered, result.required_total) == (1, 1)
    assert result.strengths == ["LangChain"]
    assert result.gaps == ["Terraform"]


def test_gaps_list_required_skills_first() -> None:
    result = match_profile(
        CANDIDATE, {"required_skills": ["MySQL", "Terraform"], "nice_to_have_skills": ["Rust"]}
    )

    assert result.gaps == ["MySQL", "Terraform", "Rust"]


def test_offer_without_skills_is_rejected() -> None:
    with pytest.raises(ValueError):
        match_profile(CANDIDATE, {"required_skills": [], "nice_to_have_skills": []})


# Real LLM output is phrased more loosely than skill lists.


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("Experience with Docker", "docker"),
        ("Solid knowledge of SQL", "sql"),
        ("another backend framework", "backend framework"),
        ("Hands-on experience in Python", "python"),
    ],
)
def test_normalize_drops_filler_words(raw: str, expected: str) -> None:
    assert normalize(raw) == expected


def test_all_of_needs_every_part() -> None:
    # LangChain is strong, Terraform is missing: only part of what is asked.
    assert levels({"required_skills": ["LangChain and Terraform"]}) == {
        "LangChain and Terraform": "partial"
    }
    assert levels({"required_skills": ["LangChain, Qdrant"]}) == {"LangChain, Qdrant": "strong"}


def test_a_known_skill_inside_a_longer_phrase_is_partial() -> None:
    match = match_profile(CANDIDATE, {"required_skills": ["Evaluation of RAG systems"]}).skills[0]

    assert match.level == "partial"
    assert match.evidence == "AI intern"  # the RAG assistant


def test_or_another_framework() -> None:
    candidate = {**CANDIDATE, "skills": [*CANDIDATE["skills"], "Django"]}
    job = {"required_skills": ["FastAPI or another backend framework"]}

    match = match_profile(candidate, job).skills[0]

    assert (match.level, match.matched_with) == ("basic", "Django")


def test_advice_drops_greetings_and_falls_back_to_facts() -> None:
    from dojo.ai.matching import MatchAdvice, Recommendation, fallback_summary

    advice = MatchAdvice(
        summary="Bonjour ! Je suis ravi de vous aider. Votre profil est solide en RAG. "
        "Voici une analyse détaillée :",
        recommendations=[Recommendation(skill="SQL", action="Write ten joins. " + "word " * 60)],
        focus_topics=["SQL joins"],
    )

    assert advice.summary == "Votre profil est solide en RAG."
    assert advice.recommendations[0].action == "Write ten joins."
    assert MatchAdvice(summary="Hello!", recommendations=[], focus_topics=[]).summary == ""
    match = {"required_covered": 4, "required_total": 5, "score": 63, "gaps": ["CI/CD"]}
    assert fallback_summary(match, "fr") == (
        "Votre profil couvre 4 des 5 compétences requises (63 %). À travailler en priorité : CI/CD."
    )


def test_examples_in_parentheses_prove_the_skill() -> None:
    # A real offer and CV that scored 25% before: the details in parentheses were ignored.
    candidate = {
        "skills": ["FastAPI", "PostgreSQL", "Docker", "GitHub Actions", "Pytest", "Redis"],
        "experiences": [
            {
                "title": "Backend Developer",
                "summary": "Built FastAPI services and PostgreSQL schemas",
            },
        ],
    }
    job = {
        "required_skills": [
            "3+ years of backend development in Python (FastAPI or Django)",
            "PostgreSQL (schema design, indexing, query optimization, transactions)",
            "Docker and CI/CD (GitHub Actions)",
            "Experience with Kubernetes and message queues (Kafka or RabbitMQ)",
        ],
    }
    result = {s.skill.split(" (")[0]: s.level for s in match_profile(candidate, job).skills}

    assert result == {
        "3+ years of backend development in Python": "strong",  # FastAPI listed and used
        "PostgreSQL": "strong",
        "Docker and CI/CD": "basic",  # both listed, GitHub Actions is a CI/CD tool
        "Experience with Kubernetes and message queues": "partial",  # Docker is related
    }


def test_examples_split_on_or_and_commas() -> None:
    from dojo.modules.matches.matching import alternatives, examples

    assert examples("message queues (e.g. Kafka or RabbitMQ)") == (
        "message queue",
        ["kafka", "rabbitmq"],
    )
    assert alternatives("Python (FastAPI / Django) or Go") == ["Python (FastAPI / Django)", "Go"]
