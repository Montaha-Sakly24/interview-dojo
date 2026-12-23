"""Offline AI: deterministic stand-ins for every model, enabled with AI_BACKEND=offline.

For end-to-end tests (Playwright runs the real web app and API, without Ollama)
and for trying the app without downloading a model. Nothing here pretends to be
smart: the answers are simple, predictable rules, so a test can rely on them.

- Analysis: skills are the known skill names found in the text.
- Interviewer: one question per topic; Evaluator: scores from the answer's length
  (under 12 words, or containing "vague", is weak and gets a follow-up).
- Coach, Career Advisor, report: short texts built from the numbers.
- Transcriber: a fixed sentence (the audio is not read); captions reveal it word by word.
- Embeddings: a bag of words hashed into a vector.

Refused when ENVIRONMENT=production (see Settings).
"""

import hashlib
import math
import re
from typing import Any

from dojo.ai.delivery import DeliveryStats
from dojo.ai.embeddings import EMBEDDING_DIMENSIONS
from dojo.ai.interview.agents import InterviewContext
from dojo.ai.interview.references import ReferenceQuestion
from dojo.ai.interview.schemas import Evaluation, Feedback, InterviewPlan, Question, Scores
from dojo.ai.interview.state import Turn
from dojo.ai.live import BYTES_PER_SECOND, CaptionSegment
from dojo.ai.matching import MatchAdvice, Recommendation
from dojo.ai.reports import CoachReport
from dojo.ai.schemas import CandidateProfile, Experience, JobRequirements
from dojo.ai.speech import Transcription

OFFLINE_TRANSCRIPT = "I would add an index on the filtered column and check the plan with EXPLAIN."

# Skill names the offline analyzer can recognize in a CV or an offer.
KNOWN_SKILLS = [
    "Python", "FastAPI", "Django", "Flask", "SQL", "PostgreSQL", "MySQL", "Redis", "Docker",
    "Kubernetes", "AWS", "Git", "GitHub Actions", "Pytest", "REST API", "GraphQL", "Kafka",
    "RabbitMQ", "JavaScript", "TypeScript", "React", "Next.js", "Node.js", "Java", "Go",
    "Linux", "LangChain", "LangGraph", "RAG", "Machine Learning", "CI/CD", "Terraform",
]  # fmt: skip

DEFAULT_TOPICS = ["Python basics", "API design", "Databases", "Testing", "Teamwork"]


def _found_skills(text: str) -> list[str]:
    return [s for s in KNOWN_SKILLS if re.search(rf"(?<![\w.]){re.escape(s)}(?![\w])", text, re.I)]


class OfflineAnalyzer:
    def analyze_cv(self, text: str) -> CandidateProfile:
        lines = [line.strip() for line in text.splitlines() if line.strip()]
        skills = _found_skills(text)
        return CandidateProfile(
            full_name=lines[0][:80] if lines else None,
            headline=lines[1][:120] if len(lines) > 1 else "Software developer",
            seniority="junior",
            skills=skills,
            experiences=[
                Experience(title="Developer", summary=f"Worked with {', '.join(skills[:4])}.")
            ]
            if skills
            else [],
        )

    def analyze_job_offer(self, text: str) -> JobRequirements:
        skills = _found_skills(text) or ["Python"]
        title = next((line.strip() for line in text.splitlines() if line.strip()), "Developer")
        return JobRequirements(
            role=title[:80],
            seniority="mid",
            required_skills=skills[:6],
            nice_to_have_skills=skills[6:9],
            responsibilities=["Build and maintain services"],
            interview_focus=skills[:4],
        )


class OfflineInterviewAgents:
    def plan(self, ctx: InterviewContext, count: int) -> InterviewPlan:
        focus = (ctx.job or {}).get("interview_focus") or DEFAULT_TOPICS
        topics = [*focus, *(t for t in DEFAULT_TOPICS if t not in focus)]
        return InterviewPlan(topics=topics[:count])

    def ask(
        self,
        ctx: InterviewContext,
        topic: str,
        transcript: list[Turn],
        follow_up_on: Turn | None,
        references: list[ReferenceQuestion] | None = None,
    ) -> Question:
        if follow_up_on:
            return Question(question=f"Can you give a concrete example about {topic}?")
        return Question(question=f"How have you used {topic} in a project?")

    def evaluate(self, ctx: InterviewContext, question: str, answer: str) -> Evaluation:
        words = len(answer.split())
        if words < 12 or "vague" in answer.lower():
            return Evaluation(
                scores=Scores(relevance=3, depth=1, structure=2, communication=3),
                strengths=["You answered the question."],
                weaknesses=["Too short: no concrete example."],
                needs_follow_up=True,
            )
        depth = 5 if words >= 40 else 4
        return Evaluation(
            scores=Scores(relevance=5, depth=depth, structure=4, communication=4),
            strengths=["Clear and concrete answer."],
            weaknesses=["Mention a trade-off."],
            needs_follow_up=False,
        )

    def coach(
        self, ctx: InterviewContext, question: str, answer: str, evaluation: Evaluation
    ) -> Feedback:
        if evaluation.needs_follow_up:
            return Feedback(
                feedback="A good start, but too short to show what you know.",
                tips=["Give one concrete example from a project.", "Explain why you chose it."],
            )
        return Feedback(
            feedback="Well explained, with a concrete example.",
            tips=["Add one trade-off to show judgment."],
        )


class OfflineMatchAdvisor:
    def advise(
        self,
        match: dict[str, Any],
        candidate: dict[str, Any],
        job: dict[str, Any],
        language: str = "en",
    ) -> MatchAdvice:
        gaps = match.get("gaps", [])[:3]
        return MatchAdvice(
            summary=f"Your profile covers {match.get('score', 0)}% of what this offer asks for.",
            recommendations=[
                Recommendation(skill=gap, action=f"Build a small project that uses {gap}.")
                for gap in gaps
            ],
            focus_topics=gaps or ["System design"],
        )


class OfflineReportWriter:
    def write(
        self,
        scores: dict[str, Any],
        transcript: list[dict[str, Any]],
        job: dict[str, Any] | None,
        language: str = "en",
    ) -> CoachReport:
        overall = scores.get("overall", 0)
        return CoachReport(
            summary=f"You answered {len(transcript)} questions with an overall score of {overall}.",
            strengths=["You answered every question."],
            improvements=["Back each answer with a concrete example."],
            next_steps=["Practice the weakest topic again."],
        )


class OfflineTranscriber:
    def load(self) -> None:
        pass

    def transcribe(
        self, audio: bytes, *, language: str | None = None, context: str | None = None
    ) -> Transcription:
        words = len(OFFLINE_TRANSCRIPT.split())
        return Transcription(
            text=OFFLINE_TRANSCRIPT,
            language=language or "en",
            duration=6.0,
            delivery=DeliveryStats(words=words, speaking_seconds=5.0, fillers={"um": 1}),
        )


class OfflineCaptioner:
    def load(self) -> None:
        pass

    def caption(self, pcm: bytes, *, language: str, context: str) -> list[CaptionSegment]:
        seconds = len(pcm) / BYTES_PER_SECOND
        words = OFFLINE_TRANSCRIPT.split()[: int(seconds * 2)]
        return [CaptionSegment(" ".join(words), seconds)] if words else []


class OfflineEmbedder:
    model_name = "offline-hash"

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [self.embed_query(t) for t in texts]

    def embed_query(self, text: str) -> list[float]:
        vector = [0.0] * EMBEDDING_DIMENSIONS
        for word in re.findall(r"[a-z0-9]+", text.lower()):
            vector[int(hashlib.md5(word.encode()).hexdigest(), 16) % EMBEDDING_DIMENSIONS] += 1.0
        norm = math.sqrt(sum(v * v for v in vector))
        return [v / norm for v in vector] if norm else [1.0] + [0.0] * (EMBEDDING_DIMENSIONS - 1)
