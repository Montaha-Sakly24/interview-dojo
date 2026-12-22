"""The MCP tools and prompt. Each tool is one or two REST calls, with compact results.

Results are trimmed to what an assistant needs (no internal ids it can't use, no
long texts), because every token of a tool result goes into the model's context.
"""

from typing import Annotated, Any, Literal

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations
from pydantic import Field

from dojo.mcp_server.api import DojoApi, DojoApiError

READ_ONLY = ToolAnnotations(readOnlyHint=True, openWorldHint=False)
WRITES = ToolAnnotations(readOnlyHint=False, destructiveHint=False, openWorldHint=False)

INSTRUCTIONS = """Interview Dojo is an AI interview simulator. With these tools you can run a
mock interview for the user (start_interview, then answer_question with the user's own
words), search the question bank, and read the user's skill progress and review plan.
Never answer interview questions on the user's behalf: ask the user, then submit their
answer exactly as they wrote it."""

Difficulty = Literal["beginner", "intermediate", "advanced"]
Language = Literal["en", "fr"]
InterviewType = Literal["mixed", "technical", "behavioral", "hr", "situational"]
Category = Literal["technical", "behavioral", "hr", "situational"]


def build_server(api: DojoApi) -> MCPServer:
    mcp = MCPServer(name="interview-dojo", instructions=INSTRUCTIONS)

    async def call(method: str, path: str, **kwargs: Any) -> Any:
        try:
            if method == "GET":
                return await api.get(path, **kwargs)
            return await api.post(path, kwargs.get("body"))
        except DojoApiError as exc:
            raise ToolError(str(exc)) from exc

    # --- setup ------------------------------------------------------------

    @mcp.tool(annotations=READ_ONLY)
    async def list_interview_options() -> dict[str, Any]:
        """What an interview can be based on: role templates, and the user's analyzed CVs
        and job offers (with the ids start_interview needs)."""
        templates = await call("GET", "/interviews/templates")
        documents = await call("GET", "/documents", limit=20)
        offers = await call("GET", "/job-offers", limit=20)
        return {
            "templates": [
                {"id": t["id"], "title": t["title"], "seniority": t["seniority"]} for t in templates
            ],
            "cvs": [
                {"id": d["id"], "filename": d["filename"], "headline": d["profile"].get("headline")}
                for d in documents["items"]
                if d["profile"]
            ],
            "job_offers": [
                {"id": o["id"], "title": o["title"], "company": o["company"]}
                for o in offers["items"]
                if o["requirements"]
            ],
        }

    # --- interviews -------------------------------------------------------

    @mcp.tool(annotations=WRITES)
    async def start_interview(
        template: Annotated[
            str | None, Field(description="A role template id, e.g. backend-developer")
        ] = None,
        job_offer_id: Annotated[str | None, Field(description="An analyzed job offer id")] = None,
        cv_id: Annotated[str | None, Field(description="An analyzed CV id")] = None,
        focus_topics: Annotated[
            list[str] | None, Field(description="Topics to cover, e.g. ['SQL', 'REST APIs']")
        ] = None,
        interview_type: InterviewType = "mixed",
        difficulty: Difficulty = "intermediate",
        language: Language = "en",
        max_topics: Annotated[int, Field(ge=1, le=8)] = 3,
        feedback_after_each_answer: Annotated[
            bool, Field(description="Practice mode; False = realistic, feedback only at the end")
        ] = True,
    ) -> dict[str, Any]:
        """Start a mock interview and return its first question."""
        topics = focus_topics or []
        body = {
            "template": template,
            "job_offer_id": job_offer_id,
            "document_id": cv_id,
            "focus_topics": topics,
            "interview_type": interview_type,
            "difficulty": difficulty,
            "language": language,
            "max_topics": max(max_topics, len(topics)),
            "mode": "practice" if feedback_after_each_answer else "realistic",
        }
        interview = await call("POST", "/interviews", body={k: v for k, v in body.items() if v})
        return {"interview_id": interview["id"], **_progress(interview)}

    @mcp.tool(annotations=WRITES)
    async def answer_question(
        interview_id: str,
        answer: Annotated[
            str, Field(min_length=1, max_length=5000, description="The user's own answer")
        ],
    ) -> dict[str, Any]:
        """Submit the user's answer to the current question. Returns the evaluation and
        feedback (in practice mode) and the next question, or says the interview is over."""
        interview = await call("GET", f"/interviews/{interview_id}")
        current = interview["current_question"]
        if current is None:
            raise ToolError(f"This interview is {interview['status']}: no question is waiting.")
        interview = await call(
            "POST",
            f"/interviews/{interview_id}/answers",
            body={"position": current["position"], "answer": answer},
        )
        answered = next(t for t in interview["turns"] if t["position"] == current["position"])
        return {"answered": _turn(answered), **_progress(interview)}

    @mcp.tool(annotations=READ_ONLY)
    async def get_interview(interview_id: str) -> dict[str, Any]:
        """An interview's settings and transcript (questions, answers, scores, feedback)."""
        interview = await call("GET", f"/interviews/{interview_id}")
        return {
            "id": interview["id"],
            "status": interview["status"],
            "topics": interview["topics"],
            "difficulty": interview["difficulty"],
            "language": interview["language"],
            "turns": [_turn(t) for t in interview["turns"]],
            **_progress(interview),
        }

    @mcp.tool(annotations=READ_ONLY)
    async def list_interviews(limit: Annotated[int, Field(ge=1, le=50)] = 10) -> list[dict]:
        """The user's interviews, most recent first."""
        page = await call("GET", "/interviews", limit=limit)
        return [
            {
                "id": i["id"],
                "status": i["status"],
                "topics": i["topics"],
                "template": i["template"],
                "difficulty": i["difficulty"],
                "created_at": i["created_at"],
            }
            for i in page["items"]
        ]

    @mcp.tool(annotations=WRITES)
    async def get_report(interview_id: str) -> dict[str, Any]:
        """The final report of a completed interview (generated on first request)."""
        try:
            report = await api.get(f"/interviews/{interview_id}/report")
        except DojoApiError as exc:
            if exc.status != 404:
                raise ToolError(str(exc)) from exc
            report = await call("POST", f"/interviews/{interview_id}/report")
        return {
            k: report[k]
            for k in (
                "overall_score",
                "criteria_scores",
                "topic_scores",
                "summary",
                "strengths",
                "improvements",
                "next_steps",
            )
        }

    # --- question bank and learning -----------------------------------------

    @mcp.tool(annotations=READ_ONLY)
    async def search_questions(
        query: Annotated[str, Field(min_length=2, max_length=300, description="A topic or skill")],
        category: Category | None = None,
        difficulty: Difficulty | None = None,
        limit: Annotated[int, Field(ge=1, le=20)] = 5,
    ) -> list[dict]:
        """Semantic search in the interview question bank (by meaning, not exact words).
        Each question comes with the key points a good answer covers."""
        hits = await call(
            "GET",
            "/question-bank/search",
            q=query,
            category=category,
            difficulty=difficulty,
            limit=limit,
        )
        return [
            {
                "question": h["question"]["text"],
                "category": h["question"]["category"],
                "difficulty": h["question"]["difficulty"],
                "skills": h["question"]["skills"],
                "key_points": h["question"]["key_points"],
                "similarity": h["similarity"],
            }
            for h in hits
        ]

    @mcp.tool(annotations=READ_ONLY)
    async def get_progress() -> dict[str, Any]:
        """The user's level in every skill practiced in interviews (weakest first), and
        in each answer criterion (relevance, depth, structure, communication)."""
        progress = await call("GET", "/learning/progress")
        return {
            "answered": progress["answered"],
            "skills": [
                {
                    "name": s["name"],
                    "mastery": s["mastery"],
                    "level": s["level"],
                    "answers": s["answers"],
                    "trend": s["trend"],
                    "due_for_review": s["due"],
                    "next_review": s["next_review"],
                }
                for s in progress["skills"]
            ],
            "criteria": progress["criteria"],
            "skills_due": progress["due"],
        }

    @mcp.tool(annotations=READ_ONLY)
    async def get_review_plan(limit: Annotated[int, Field(ge=1, le=10)] = 3) -> dict[str, Any]:
        """The skills due for review (spaced repetition) with practice questions, and the
        topics and difficulty to pass to start_interview for a review interview."""
        plan = await call("GET", "/learning/review", limit=limit)
        return {
            "due": [
                {
                    "skill": item["skill"]["name"],
                    "mastery": item["skill"]["mastery"],
                    "level": item["skill"]["level"],
                    "practice_questions": [q["text"] for q in item["questions"]],
                }
                for item in plan["items"]
            ],
            "focus_topics": plan["focus_topics"],
            "difficulty": plan["difficulty"],
            "next_review_at": plan["next_review_at"],
        }

    # --- prompt -------------------------------------------------------------

    @mcp.prompt()
    def mock_interview(role: str = "backend developer", language: str = "en") -> str:
        """Run a mock interview with the user, one question at a time."""
        return (
            f"Run a mock interview with Interview Dojo for this role: {role}. Language: "
            f"{'French' if language == 'fr' else 'English'}.\n"
            "1. Call list_interview_options and pick the closest role template (or ask me "
            "which CV and job offer to use).\n"
            "2. Call start_interview and show me the first question.\n"
            "3. Wait for MY answer. Never write an answer for me. Submit it unchanged with "
            "answer_question, then show the score, the feedback and the next question.\n"
            "4. When the interview is over, call get_report and summarize what to work on."
        )

    return mcp


def _turn(turn: dict[str, Any]) -> dict[str, Any]:
    result: dict[str, Any] = {
        "position": turn["position"],
        "topic": turn["topic"],
        "question": turn["question"],
        "is_follow_up": turn["is_follow_up"],
        "answer": turn["answer"],
    }
    if turn.get("evaluation"):
        e = turn["evaluation"]
        result["evaluation"] = {
            "overall": e["overall"],
            "scores": e["scores"],
            "strengths": e["strengths"],
            "weaknesses": e["weaknesses"],
        }
    if turn.get("feedback"):
        result["feedback"] = turn["feedback"]
    return result


def _progress(interview: dict[str, Any]) -> dict[str, Any]:
    current = interview.get("current_question")
    if interview["status"] != "in_progress" or current is None:
        result: dict[str, Any] = {"status": interview["status"], "next_question": None}
        if interview["status"] == "completed":
            result["hint"] = "The interview is over: call get_report for the final report."
        return result
    return {
        "status": "in_progress",
        "next_question": {
            "position": current["position"],
            "topic": current["topic"],
            "question": current["question"],
            "is_follow_up": current["is_follow_up"],
        },
    }
