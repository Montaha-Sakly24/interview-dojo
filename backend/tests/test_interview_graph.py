"""Unit tests of the LangGraph workflow itself: no HTTP, no database, no LLM."""

from langgraph.checkpoint.memory import InMemorySaver

from dojo.ai.interview.engine import InterviewEngine
from dojo.ai.interview.graph import FALLBACK_TOPICS
from tests.fake_agents import FakeInterviewAgents


def new_engine(agents: FakeInterviewAgents | None = None, saver=None) -> InterviewEngine:
    return InterviewEngine(agents or FakeInterviewAgents(), saver or InMemorySaver())


def start(engine: InterviewEngine, topics: int = 2, thread: str = "t1"):
    return engine.start(thread, job=None, candidate=None, max_topics=topics)


def test_start_plans_topics_and_pauses_on_first_question() -> None:
    step = start(new_engine())

    assert step.topics == ["Python basics", "API design"]
    assert step.next_question == {
        "position": 1,
        "topic": "Python basics",
        "question": "Question about Python basics?",
        "is_follow_up": False,
    }
    assert not step.done


def test_good_answers_move_through_topics_until_done() -> None:
    engine = new_engine()
    start(engine)

    second = engine.answer("t1", "A solid answer with an example.")
    assert second.next_question["topic"] == "API design"
    first_turn = second.turns[0]
    assert first_turn["answer"] == "A solid answer with an example."
    assert first_turn["evaluation"]["overall"] == 4.5
    assert first_turn["feedback"]["feedback"] == "Good effort."

    last = engine.answer("t1", "Another solid answer.")
    assert last.done
    assert len(last.turns) == 2


def test_vague_answer_triggers_one_follow_up_on_same_topic() -> None:
    engine = new_engine()
    start(engine)

    step = engine.answer("t1", "Something vague.")

    assert step.next_question["topic"] == "Python basics"
    assert step.next_question["is_follow_up"] is True
    assert step.next_question["question"] == "Follow-up about Python basics?"


def test_never_more_than_one_follow_up_per_topic() -> None:
    engine = new_engine()
    start(engine)

    engine.answer("t1", "Something vague.")
    step = engine.answer("t1", "Still vague.")  # vague again, on the follow-up

    assert step.next_question["topic"] == "API design"
    assert step.next_question["is_follow_up"] is False


def test_code_overrides_follow_up_request_when_score_is_high() -> None:
    engine = new_engine()
    start(engine)

    step = engine.answer("t1", "Great answer, but flagged by the model.")

    assert step.next_question["topic"] == "API design"


def test_interview_survives_a_restart() -> None:
    """A new engine on the same checkpointer resumes the paused interview."""
    saver = InMemorySaver()
    start(new_engine(saver=saver))

    restarted = new_engine(saver=saver)
    step = restarted.answer("t1", "A solid answer.")

    assert step.next_question["position"] == 2


def test_interviews_are_isolated_by_thread() -> None:
    engine = new_engine()
    start(engine, thread="a")
    start(engine, thread="b")

    engine.answer("a", "A solid answer.")
    step_b = engine.answer("b", "Something vague.")

    assert step_b.next_question["is_follow_up"] is True
    assert len(step_b.turns) == 2


def test_empty_plan_falls_back_to_default_topics() -> None:
    step = start(new_engine(FakeInterviewAgents(topics=["   "])), topics=3)

    assert step.topics == FALLBACK_TOPICS[:3]


def test_retry_after_llm_failure_continues_where_it_stopped() -> None:
    from dojo.core.exceptions import ServiceUnavailableError

    class FlakyAgents(FakeInterviewAgents):
        failures = 1

        def evaluate(self, ctx, question, answer):
            if self.failures:
                self.failures -= 1
                raise ServiceUnavailableError("Ollama crashed")
            return super().evaluate(ctx, question, answer)

    engine = new_engine(FlakyAgents())
    start(engine)

    try:
        engine.answer("t1", "My first answer.")
    except ServiceUnavailableError:
        pass

    step = engine.answer("t1", "My first answer.")  # the candidate retries

    assert step.turns[0]["answer"] == "My first answer."
    assert step.turns[0]["evaluation"] is not None
    assert step.next_question["position"] == 2


def test_short_plan_is_padded_and_paragraph_topics_are_trimmed() -> None:
    paragraph = (
        "Building an LLM Assistant: Can you walk me through your approach to building an "
        "LLM assistant? How would you implement a RAG pipeline?"
    )
    step = start(new_engine(FakeInterviewAgents(topics=[paragraph])), topics=3)

    assert step.topics == ["Building an LLM Assistant", *FALLBACK_TOPICS[:2]]


def test_clean_topic_caps_length_on_a_word_boundary() -> None:
    from dojo.ai.interview.graph import MAX_TOPIC_CHARS, clean_topic

    topic = clean_topic("word " * 40)

    assert len(topic) <= MAX_TOPIC_CHARS
    assert not topic.endswith(" ")
    assert topic.split() == ["word"] * len(topic.split())


def test_coach_feedback_is_cleaned_of_placeholders_and_dangling_list_intro() -> None:
    from dojo.ai.interview.schemas import Feedback

    feedback = Feedback(
        feedback="Hey [Candidate's Name], good start. Add more depth. Here are some tips:",
        tips=["Give an example."],
    )

    assert feedback.feedback == "Hey, good start. Add more depth."


def test_coach_tips_are_unnumbered_and_capped_at_three() -> None:
    from dojo.ai.interview.schemas import Feedback

    feedback = Feedback(
        feedback="Ok.", tips=["1. **Clarify** the context", "2) Be concise", "", "c", "d"]
    )

    assert feedback.tips == ["**Clarify** the context", "Be concise", "c"]


# --- Question bank (RAG) -----------------------------------------------------


class FakeRetriever:
    def __init__(self, fail: bool = False) -> None:
        self.fail = fail
        self.calls: list[dict] = []

    def similar(self, query, *, category, difficulty, language, exclude, limit):
        from dojo.ai.interview.references import ReferenceQuestion

        if self.fail:
            raise ConnectionError("embedding model down")
        self.calls.append(
            {
                "query": query,
                "category": category,
                "difficulty": difficulty,
                "language": language,
                "exclude": exclude,
            }
        )
        n = len(self.calls)
        return [
            ReferenceQuestion(
                id=f"ref-{n}", text=f"Bank question {n}", key_points=[], similarity=0.8
            )
        ]


def test_interviewer_gets_bank_references_for_new_questions_only() -> None:
    agents = FakeInterviewAgents()
    retriever = FakeRetriever()
    engine = InterviewEngine(agents, InMemorySaver(), retriever)
    engine.start("t1", job={"role": "AI Engineer"}, candidate=None, max_topics=2)

    step = engine.answer("t1", "vague")  # triggers a follow-up
    engine.answer("t1", "A solid answer with an example.")

    assert [len(r) for r in agents.references] == [1, 0, 1]  # none for the follow-up
    assert retriever.calls[0]["query"] == "Python basics"  # the topic alone, not the role
    assert retriever.calls[0]["language"] == "en"
    assert retriever.calls[0]["category"] is None  # mixed interview: any category
    assert retriever.calls[1]["exclude"] == ["ref-1"]  # never reuse a reference
    assert step.turns[0]["reference_ids"] == ["ref-1"]


def test_interview_type_filters_the_bank_category() -> None:
    from dojo.ai.interview.settings import InterviewSettings

    retriever = FakeRetriever()
    engine = InterviewEngine(FakeInterviewAgents(), InMemorySaver(), retriever)
    settings = InterviewSettings(interview_type="behavioral", difficulty="advanced")
    engine.start("t1", job=None, candidate=None, max_topics=1, settings=settings)

    assert retriever.calls[0]["category"] == "behavioral"
    assert retriever.calls[0]["difficulty"] == "advanced"


def test_retrieval_failure_never_stops_the_interview() -> None:
    agents = FakeInterviewAgents()
    engine = InterviewEngine(agents, InMemorySaver(), FakeRetriever(fail=True))

    step = engine.start("t1", job=None, candidate=None, max_topics=1)

    assert step.next_question["question"] == "Question about Python basics?"
    assert agents.references == [[]]


def test_coach_output_is_bounded_in_the_schema_sent_to_the_model() -> None:
    """Seen live: the model looped on one word for two minutes, then returned broken JSON."""
    from dojo.ai.interview.schemas import MAX_FEEDBACK_CHARS, Feedback

    fields = Feedback.model_json_schema()["properties"]
    assert fields["feedback"]["maxLength"] == MAX_FEEDBACK_CHARS
    assert fields["tips"]["maxItems"] == 3
    assert fields["tips"]["items"]["maxLength"] > 0


def test_coach_feedback_cut_by_the_limit_ends_on_a_whole_sentence() -> None:
    from dojo.ai.interview.schemas import Feedback

    whole = "You explained the index well. " * 15
    cut = Feedback(feedback=(whole + "You could also have ment").ljust(460, "x"), tips=[])
    assert cut.feedback == whole.strip()

    # Feedback saved before the limit existed is still readable, and complete.
    old = "You explained the index well. " * 30
    assert Feedback(feedback=old, tips=[]).feedback == old.strip()
