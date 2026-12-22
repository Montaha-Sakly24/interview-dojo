"""Ready-made roles to practice for when the candidate has no job offer at hand.

A template plays the part of an analyzed job offer: same shape as JobRequirements,
so the agents need no special case.
"""

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class RoleTemplate:
    id: str
    title: str
    description: str
    seniority: str
    required_skills: list[str]
    responsibilities: list[str]
    interview_focus: list[str]
    nice_to_have_skills: list[str] = field(default_factory=list)

    def as_job(self) -> dict[str, Any]:
        """The template in the format the agents expect for a job offer."""
        return {
            "title": self.title,
            "role": self.title,
            "seniority": self.seniority,
            "required_skills": self.required_skills,
            "nice_to_have_skills": self.nice_to_have_skills,
            "responsibilities": self.responsibilities,
            "interview_focus": self.interview_focus,
        }


TEMPLATES: dict[str, RoleTemplate] = {
    t.id: t
    for t in [
        RoleTemplate(
            id="ai-engineer",
            title="AI Engineer",
            description="LLM applications, RAG, agents and model evaluation.",
            seniority="junior",
            required_skills=["Python", "LLMs", "RAG", "LangChain", "Vector databases", "APIs"],
            nice_to_have_skills=["LangGraph", "Fine-tuning", "MLOps", "Docker"],
            responsibilities=[
                "Build LLM-powered features and assistants",
                "Design retrieval pipelines and evaluate answer quality",
                "Ship AI services behind reliable APIs",
            ],
            interview_focus=["RAG design", "Evaluation of LLM output", "Prompting", "Agents"],
        ),
        RoleTemplate(
            id="backend-developer",
            title="Backend Developer",
            description="APIs, databases, performance and reliability.",
            seniority="junior",
            required_skills=["Python or Java", "REST APIs", "SQL", "Git", "Testing"],
            nice_to_have_skills=["Docker", "Caching", "Message queues", "Cloud"],
            responsibilities=[
                "Design and build REST APIs",
                "Model data and write efficient queries",
                "Write tests and keep services reliable",
            ],
            interview_focus=["API design", "Databases", "Authentication", "Testing", "Scaling"],
        ),
        RoleTemplate(
            id="frontend-developer",
            title="Frontend Developer",
            description="Modern web apps with React, state, accessibility and performance.",
            seniority="junior",
            required_skills=["JavaScript", "TypeScript", "React", "HTML", "CSS"],
            nice_to_have_skills=["Next.js", "Testing Library", "Accessibility", "Design systems"],
            responsibilities=[
                "Build accessible, responsive user interfaces",
                "Integrate APIs and manage client state",
                "Keep the app fast and maintainable",
            ],
            interview_focus=["React", "State management", "Performance", "Accessibility"],
        ),
        RoleTemplate(
            id="full-stack-developer",
            title="Full-Stack Developer",
            description="End-to-end features: UI, API and database.",
            seniority="junior",
            required_skills=["JavaScript or TypeScript", "React", "A backend framework", "SQL"],
            nice_to_have_skills=["Docker", "CI/CD", "Cloud deployment"],
            responsibilities=[
                "Deliver features from database to UI",
                "Design APIs consumed by the frontend",
                "Deploy and monitor applications",
            ],
            interview_focus=["System design", "API design", "Frontend architecture", "Databases"],
        ),
        RoleTemplate(
            id="data-scientist",
            title="Data Scientist",
            description="Data analysis, machine learning models and communicating results.",
            seniority="junior",
            required_skills=["Python", "pandas", "Statistics", "Machine learning", "SQL"],
            nice_to_have_skills=["Deep learning", "Experiment design", "Data visualization"],
            responsibilities=[
                "Explore data and build predictive models",
                "Evaluate models with the right metrics",
                "Explain results to non-technical people",
            ],
            interview_focus=["ML fundamentals", "Model evaluation", "Feature engineering"],
        ),
        RoleTemplate(
            id="devops-engineer",
            title="DevOps Engineer",
            description="CI/CD, containers, infrastructure and observability.",
            seniority="junior",
            required_skills=["Linux", "Docker", "CI/CD", "Git", "Scripting"],
            nice_to_have_skills=["Kubernetes", "Terraform", "A cloud provider", "Monitoring"],
            responsibilities=[
                "Automate builds, tests and deployments",
                "Run and monitor services in production",
                "Improve reliability and incident response",
            ],
            interview_focus=["CI/CD pipelines", "Containers", "Monitoring", "Incident handling"],
        ),
    ]
}
