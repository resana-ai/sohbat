"""A rule-based first draft of a kit from a job ad (the fallback when no model answers).

It picks the closest of Resana's role templates by the words of the ad, adds one hands-on question
for each tool or skill the ad names, and trims to the interview length. The result is a **draft**
for a person to edit and publish, labelled ``source: rules``. The ad is data only: it is never
executed, and personal data in it is not copied into questions.
"""

import re
from typing import Any

from sohbat_api.domain.kitdoc import (
    CompetencyDoc,
    KitDoc,
    ProbeDoc,
    QuestionDoc,
    anchors_for,
    doc_from_role,
    generic_probes,
    trim_to_duration,
)
from sohbat_api.domain.role_templates import ROLES, CompDef
from sohbat_common.ids import new_id
from sohbat_common.persian import search_key

ROLE_KEYWORDS: dict[str, tuple[str, ...]] = {
    "customer_support": (
        "پشتیبان",
        "support",
        "customer service",
        "helpdesk",
        "ticket",
        "تیکت",
        "مشتری",
    ),
    "sales": ("فروش", "sales", "بازاریاب فروش", "crm", "مذاکره", "negotiat", "b2b"),
    "accounting": (
        "حسابدار",
        "accountant",
        "accounting",
        "مالی",
        "ifrs",
        "بیمه",
        "مالیات",
        "ledger",
        "payroll",
    ),
    "backend_engineer": (
        "backend",
        "بک اند",
        "بکاند",
        "python",
        "fastapi",
        "django",
        "api",
        "postgres",
        "docker",
        "kubernetes",
        "golang",
        "java ",
    ),
    "frontend_engineer": (
        "frontend",
        "فرانت",
        "react",
        "typescript",
        "javascript",
        "css",
        "next.js",
        "vue",
    ),
    "call_center": ("مرکز تماس", "call center", "اپراتور", "تلفنی", "telemarket", "inbound call"),
    "product_manager": (
        "product manager",
        "مدیر محصول",
        "roadmap",
        "backlog",
        "okr",
        "product owner",
    ),
    "designer": ("designer", "طراح", "figma", "ux", "ui ", "تجربه کاربری", "wireframe"),
    "data_analyst": (
        "data analyst",
        "تحلیلگر داده",
        "sql",
        "power bi",
        "tableau",
        "analytics",
        "داشبورد",
    ),
    "hr_specialist": ("منابع انسانی", "hr ", "recruit", "جذب", "talent", "onboarding"),
    "marketing": (
        "marketing",
        "بازاریابی",
        "seo",
        "کمپین",
        "campaign",
        "content",
        "محتوا",
        "social media",
    ),
}

SKILLS: tuple[tuple[str, str], ...] = tuple(
    (s, s)
    for s in (
        "Python",
        "FastAPI",
        "Django",
        "PostgreSQL",
        "MySQL",
        "Redis",
        "Docker",
        "Kubernetes",
        "Kafka",
        "React",
        "Next.js",
        "TypeScript",
        "JavaScript",
        "Vue",
        "Figma",
        "SQL",
        "Power BI",
        "Tableau",
        "Excel",
        "CRM",
        "Zendesk",
        "Jira",
        "Git",
        "Linux",
        "AWS",
        "Go",
        "Java",
        "Node.js",
        "SEO",
        "Google Analytics",
        "Photoshop",
        "SPSS",
        "Selenium",
        "Terraform",
        "Ansible",
    )
)


def _count(text: str, words: tuple[str, ...]) -> int:
    return sum(text.count(w) for w in words)


def pick_role(job_text: str) -> str:
    key = " " + search_key(job_text) + " "
    scored = {
        role: _count(key, tuple(w.lower() for w in words)) for role, words in ROLE_KEYWORDS.items()
    }
    best = max(scored, key=lambda r: scored[r])
    return best if scored[best] > 0 else "general"


def skills_in(job_text: str, limit: int = 3) -> list[str]:
    found: list[str] = []
    for label, _ in SKILLS:
        if (
            re.search(rf"(?<![\w.]){re.escape(label)}(?![\w])", job_text, re.IGNORECASE)
            and label not in found
        ):
            found.append(label)
    return found[:limit]


def draft_from_job_text(
    job_text: str,
    *,
    language: str = "fa",
    duration_min: int = 15,
    restrict: list[str] | None = None,
) -> tuple[KitDoc, dict[str, Any]]:
    """(draft, meta) where meta says how it was built (role template, skills found)."""
    role_key = pick_role(job_text)
    role = next(r for r in ROLES if r.key == role_key)
    doc = doc_from_role(role, id_prefix=new_id("kt")[-8:].lower())
    if restrict:
        wanted = {search_key(r) for r in restrict}
        keep = [
            c
            for c in doc.competencies
            if search_key(c.name_fa) in wanted or search_key(c.name_en) in wanted
        ]
        if len(keep) >= 1:
            ids = {c.id for c in keep}
            doc = doc.model_copy(
                update={
                    "competencies": keep,
                    "questions": [q for q in doc.questions if q.competency_id in ids],
                }
            )
    skills = skills_in(job_text)
    extra_comps: list[CompetencyDoc] = []
    extra_qs: list[QuestionDoc] = []
    for skill in skills:
        cid = f"cmp_{new_id('x')[-10:].lower()}"
        comp = CompDef(
            "skill",
            f"تجربه‌ی عملی با {skill}",
            f"Hands-on {skill}",
            f"از تجربه‌ی واقعی با {skill} مثال مشخص و دلیل انتخاب‌هایش را می‌گوید",
            f"gives a concrete example of real {skill} work and the reasons behind the choices",
        )
        extra_comps.append(
            CompetencyDoc(
                id=cid, name_fa=comp.fa, name_en=comp.en, anchors=anchors_for(comp, technical=True)
            )
        )
        qid = f"q_{new_id('x')[-10:].lower()}"
        extra_qs.append(
            QuestionDoc(
                id=qid,
                competency_id=cid,
                text_fa=f"از کاری بگو که با {skill} انجام داده‌ای. دقیقاً چه چیزی را ساختی یا حل کردی؟",
                text_en=f"Tell me about work you did with {skill}. What exactly did you build or solve?",
                type="technical",
                time_limit_sec=180,
                probes=[
                    ProbeDoc(
                        id=f"p_{qid}_a",
                        text_fa=f"چه مشکلی با {skill} داشتی و چطور حلش کردی؟",
                        text_en=f"What went wrong with {skill} and how did you fix it?",
                    ),
                    *generic_probes(),
                ],
            )
        )
    doc = doc.model_copy(
        update={
            "competencies": [*doc.competencies, *extra_comps],
            "questions": [*doc.questions, *extra_qs],
            "language": "en" if language == "en" else "fa",
        }
    )
    doc = trim_to_duration(doc, duration_min)
    return doc, {"role_template": role_key, "skills": skills, "source": "rules"}
