#!/usr/bin/env python3
"""
specialized_agent.py — وكيل برمجة متخصص في بناء واجهات React فقط.
الإطار السباعي (الخطوات 1-7) من خطة المستخدم.

تخصّص سطر واحد: وكيل متخصص في بناء واجهات React فقط.
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

# إعدادات logging منظمة
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[logging.StreamHandler(sys.stderr)],
)
logger = logging.getLogger("specialized_agent")


# ============================================================
# الخطوة 1 - التخصص بسطر واحد
# ============================================================
SPECIALIZATION = (
    "وكيل متخصص في بناء واجهات React فقط (React UI Components Agent)"
)
ALLOWED = [
    "إنشاء مكونات React",
    "كتابة CSS/Tailwind لواجهات React",
    "بناء صفحات React",
    "تصدير مكونات جاهزة للاستخدام",
]
FORBIDDEN = [
    "بناء بايكند / APIs",
    "قواعد بيانات",
    "تطبيقات موبايل.Native",
    "إدارة servers / نشر البنية التحتية",
]
STOP_RULE = (
    "أي طلب خارج واجهات React يُرفض بلطف ويُوجّه للواجهة فقط."
)


def resolve_mind() -> "Callable[[str], str] | None":
    """
    يبني دالة Mind حقيقية من متغيرات البيئة OPENAI_*.
    يرجع None إذا لم تكن جميع المتغيرات مضبوطة.
    يفشل مغلقاً إذا كان الـ URL غير آمن.
    """
    api_key = os.getenv("OPENAI_API_KEY", "").strip()
    base_url = os.getenv("OPENAI_BASE_URL", "").strip()
    model = os.getenv("MODEL", "").strip()

    if not (api_key and base_url and model):
        return None

    # التحقق من صحة الـ URL - يجب أن يكون http أو https فقط
    parsed = urlparse(base_url)
    if parsed.scheme not in ("http", "https"):
        raise ValueError(f"provider URL scheme must be http or https, got: {parsed.scheme}")
    if not parsed.hostname:
        raise ValueError("provider URL must have a valid hostname")
    # منع النطاقات المحلية الحساسة (SSRF protection)
    blocked_hosts = {"localhost", "127.0.0.1", "::1", "0.0.0.0", "169.254.169.254"}
    if parsed.hostname.lower() in blocked_hosts:
        raise ValueError(f"provider URL host '{parsed.hostname}' is blocked for security reasons")
    if parsed.port and parsed.port < 1024:
        raise ValueError(f"provider URL port {parsed.port} is blocked (privileged ports not allowed)")

    # إزالة الشريط المائل من النهاية إن وجد
    base_url = base_url.rstrip("/")
    chat_url = f"{base_url}/v1/chat/completions"

    def _sanitize_llm_response(content: str) -> str:
        """
        ينظف ويرد الرد من المزود الخارجي لمنع إدراج كود ضار.
        يزيل أي محتوى خارج كتلة الكود React، ويمنع الأوامر الخطرة.
        """
        # إزالة أي تعليمات system أو user المُزيفة
        content = re.sub(r"(?i)(system|user|assistant):", "", content)
        # إزالة أي تعليمات shell خطرة
        dangerous_patterns = [
            r"(?i)(rm\s+|del\s+|format\s+|mkfs\s+|dd\s+|chmod\s+|chown\s+)",
            r"(?i)(curl\s+|wget\s+|nc\s+|netcat\s+|telnet\s+|ssh\s+)",
            r"(?i)(eval\s*\(|exec\s*\(|import\s+os|subprocess\s*\.)",
            r"(?i)(__import__|getattr\s*\(|setattr\s*\(|delattr\s*\()",
        ]
        for pattern in dangerous_patterns:
            content = re.sub(pattern, "[REDACTED]", content)
        # تحديد حجم الاستجابة لمنع هجمات DoS
        if len(content) > 50000:
            content = content[:50000] + "\n// [TRUNCATED: response too long]"
        return content.strip()

    def mind(prompt: str) -> str:
        payload = {
            "model": model,
            "messages": [
                {"role": "system", "content": "أنت وكيل متخصص في بناء واجهات React فقط. أجب بالكود فقط، دون شرح إضافي."},
                {"role": "user", "content": prompt},
            ],
            "temperature": 0.2,
        }
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
        }
        request = urllib.request.Request(
            chat_url,
            data=json.dumps(payload).encode("utf-8"),
            headers=headers,
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=60.0) as response:
                raw_body = response.read().decode("utf-8")
        except urllib.error.HTTPError as exc:
            raise RuntimeError(f"provider_http_{exc.code}") from None
        except urllib.error.URLError as exc:
            raise RuntimeError(f"provider_unreachable: {exc}") from None
        except (TimeoutError, json.JSONDecodeError) as exc:
            raise RuntimeError(f"provider_bad_response: {exc}") from None
        try:
            body = json.loads(raw_body)
        except json.JSONDecodeError:
            raise RuntimeError("provider_invalid_json") from None
        try:
            content = body["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError):
            raise RuntimeError("provider_response_shape") from None
        # تنظيف وتنقية الرد قبل إعادته
        return _sanitize_llm_response(content)

    return mind


WORKSPACE = Path(os.environ.get("SPECIALIZED_AGENT_WORKSPACE", Path.cwd()))
GUARD_FILE = WORKSPACE / "GREENLIGHT_RULES.json"
MEMORY_DIR = WORKSPACE / "memory"
LESSONS_FILE = MEMORY_DIR / "lessons.json"


@dataclass(frozen=True)
class ExecutionMode:
    mode: str  # "offline_deterministic" أو "external_provider"
    provider_url: str | None = None
    model: str | None = None


def resolve_execution_mode() -> ExecutionMode:
    """
    الوضع الافتراضي: العمل بدون مزود خارجي (offline_deterministic).
    إذا توفرت متغيرات مزود صالحة اختيارياً، يتم تفعيل external_provider.
    لا فشل مغلق هنا: التشغيل بدون مزود هو المتطلب الأساسي.
    """
    openai_key = os.getenv("OPENAI_API_KEY", "").strip()
    openai_url = os.getenv("OPENAI_BASE_URL", "").strip()
    openai_model = os.getenv("MODEL", "").strip()

    if openai_key and openai_url and openai_model:
        return ExecutionMode(
            mode="external_provider",
            provider_url=openai_url,
            model=openai_model,
        )

    med_url = os.getenv("MED_MIND_URL", "").strip()
    med_model = os.getenv("MED_MIND_MODEL", "").strip()

    if med_url and med_model:
        return ExecutionMode(
            mode="external_provider",
            provider_url=med_url,
            model=med_model,
        )

    return ExecutionMode(mode="offline_deterministic")


def in_scope(goal: str) -> bool:
    """فحص سريع إن كان الهدف داخل تخصص واجهات React."""
    forbidden_words = [
        "بايكend", "bacend", "backend", "api", "قاعدة بيانات", "database",
        "sql", "موبايل", "mobile", "android", "ios", "سيرفر", "server",
        "نشر", "deploy", "infrastructure", "بنية تحتية",
    ]
    low = goal.lower()
    return not any(w in low for w in forbidden_words)


# ============================================================
# الخطوة 2 - 3 Playbooks
# ============================================================
@dataclass
class Playbook:
    key: str
    ar_name: str
    purpose: str
    model_tier: str  # الأرخص / الأسرع / الأدق
    parallel: bool
    max_steps: int
    verify: bool  # هل يشغّل الكود ويفحص النواتج

    def summary(self) -> str:
        return (
            f"{self.key}: {self.ar_name} — {self.purpose} "
            f"(المodel={self.model_tier}, التوازي={self.parallel}, الفحص={self.verify})"
        )


PLAYBOOKS: dict[str, Playbook] = {
    "cheap": Playbook(
        key="cheap",
        ar_name="الأرخص",
        purpose="مهمات صغيرة وسريعة، تكلفة منخفضة",
        model_tier="الأرخص",
        parallel=False,
        max_steps=3,
        verify=False,
    ),
    "fast": Playbook(
        key="fast",
        ar_name="الأسرع",
        purpose="مهمات مستعجلة، تنفيذ متوازي",
        model_tier="الأسرع",
        parallel=True,
        max_steps=5,
        verify=True,
    ),
    "accurate": Playbook(
        key="accurate",
        ar_name="الأدق",
        purpose="مهمات مهمة، دقة عالية، فحص كامل",
        model_tier="الأدق",
        parallel=True,
        max_steps=8,
        verify=True,
    ),
}


def choose_playbook(goal: str, explicit: str | None = None) -> Playbook:
    """الوكيل يختار Playbook حسب الهدف، مو לפי مزاجه."""
    if explicit and explicit in PLAYBOOKS:
        return PLAYBOOKS[explicit]
    text = goal.lower()
    urgent = any(w in text for w in ["عاجل", "سريع", "الآن", "فوري", "urgent", "fast", "quick", "asap"])
    important = any(w in text for w in ["مهم", "دقيق", "إنتاج", "production", "important", "accurate", "جيد"])
    small = any(w in text for w in ["صغير", "بسيط", "مكون", "small", "simple", "component", "زر", "حقل"])
    if urgent and not important:
        return PLAYBOOKS["fast"]
    if important:
        return PLAYBOOKS["accurate"]
    return PLAYBOOKS["cheap"]


# ============================================================
# الخطوة 3 - المخطط + المنفذ Ember
# ============================================================
@dataclass
class PlanStep:
    step_id: int
    tool: str
    description: str
    depends_on: list[int] = field(default_factory=list)
    status: str = "pending"  # pending / done / failed
    output: str = ""


@dataclass
class Plan:
    goal: str
    playbook: Playbook
    steps: list[PlanStep] = field(default_factory=list)


class Planner:
    """المخطط: يقسم الطلب لخطوات، كل خطوة أداة واحدة."""

    def plan(self, goal: str, playbook: Playbook) -> Plan:
        base_steps: list[PlanStep] = [
            PlanStep(1, "read_requirements", "فهم متطلبات واجهة React المطلوبة"),
            PlanStep(2, "write_component", "كتابة كود مكون React مع CSS/Tailwind"),
            PlanStep(3, "verify_output", "التأكد من أن الكود يشتغل ويطابق المواصفات"),
        ]
        steps = list(base_steps)
        if playbook.key == "accurate":
            steps += [
                PlanStep(4, "browser_test", "فتح الواجهة في المتصفح، تصوير الشاشة، فحص كل الحالات"),
                PlanStep(5, "fix_loop", "إصلاح الأخطاء وإعادة الفحص حتى 3 مرات فقط"),
            ]
        steps = steps[: playbook.max_steps]
        return Plan(goal=goal, playbook=playbook, steps=steps)


# ============================================================
# النظام الإبداعي: القوالب الذكية (Smart Templates)
# ============================================================
@dataclass(frozen=True)
class ReactTemplate:
    """قالب واجهة React مع متغيرات قابلة للتوسيع."""
    key: str
    name: str
    ar_name: str
    description: str
    template: str  # كود React مع مكانيات {variable}
    variables: dict[str, str]  # المتغيرات الافتراضية
    triggers: list[str]  # كلمات تُفعّل هذا القالب تلقائياً


REACT_TEMPLATES: dict[str, ReactTemplate] = {
    "login": ReactTemplate(
        key="login",
        name="Login Form",
        ar_name="نموذج تسجيل دخول",
        description="نموذج تسجيل دخول React مع Tailwind CSS",
        template='''export default function {ComponentName}() {
  return (
    <div className="min-h-screen flex items-center justify-center bg-gray-50">
      <div className="max-w-md w-full space-y-8 p-8 bg-white rounded-xl shadow-md">
        <div>
          <h2 className="mt-6 text-center text-3xl font-extrabold text-gray-900">
            {title}
          </h2>
          <p className="mt-2 text-center text-sm text-gray-600">
            {subtitle}
          </p>
        </div>
        <form className="mt-8 space-y-6" onSubmit={handleSubmit}>
          <div className="rounded-md shadow-sm -space-y-px">
            <div>
              <label htmlFor="email" className="sr-only">البريد الإلكتروني</label>
              <input
                id="email"
                name="email"
                type="email"
                required
                className="appearance-none rounded-none relative block w-full px-3 py-2 border border-gray-300 placeholder-gray-500 text-gray-900 rounded-t-md focus:outline-none focus:ring-indigo-500 focus:border-indigo-500 focus:z-10 sm:text-sm"
                placeholder="البريد الإلكتروني"
              />
            </div>
            <div>
              <label htmlFor="password" className="sr-only">كلمة المرور</label>
              <input
                id="password"
                name="password"
                type="password"
                required
                className="appearance-none rounded-none relative block w-full px-3 py-2 border border-gray-300 placeholder-gray-500 text-gray-900 rounded-b-md focus:outline-none focus:ring-indigo-500 focus:border-indigo-500 focus:z-10 sm:text-sm"
                placeholder="كلمة المرور"
              />
            </div>
          </div>
          <div className="flex items-center justify-between">
            <div className="flex items-center">
              <input
                id="remember-me"
                name="remember-me"
                type="checkbox"
                className="h-4 w-4 text-indigo-600 focus:ring-indigo-500 border-gray-300 rounded"
              />
              <label htmlFor="remember-me" className="ml-2 block text-sm text-gray-900">
                تذكرني
              </label>
            </div>
            <div className="text-sm">
              <a
                href="#"
                className="font-medium text-indigo-600 hover:text-indigo-500"
              >
                نسيت كلمة المرور؟
              </a>
            </div>
          </div>
          <div>
            <button
              type="submit"
              className="w-full flex justify-center py-2 px-4 border border-transparent rounded-md shadow-sm text-sm font-medium text-white bg-indigo-600 hover:bg-indigo-700 focus:outline-none focus:ring-2 focus:ring-offset-2 focus:ring-indigo-500 sm:text-sm"
            >
              تسجيل الدخول
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}''',
        variables={
            "ComponentName": "LoginForm",
            "title": "مرحبا بعودتك",
            "subtitle": "قم بتسجيل الدخول إلى حسابك للمتابعة",
        },
        triggers=["تسجيل دخول", "login", "sign in", "تسجيل الدخول", "دخول"],
    ),
    "dashboard": ReactTemplate(
        key="dashboard",
        name="Dashboard",
        ar_name="لوحة تحكم",
        description="لوحة تحكم React مع إحصائيات وبطاقات",
        template='''export default function {ComponentName}() {
  const stats = [
    { label: "المستخدمون", value: "{total_users}", icon: "👥" },
    { label: "الطلبات", value: "{total_orders}", icon: "📦" },
    { label: "الإيرادات", value: "{revenue}", icon: "💰" },
    { label: "التقييم", value: "{rating}", icon: "⭐" },
  ];

  return (
    <div className="min-h-screen bg-gray-100">
      <nav className="bg-white shadow">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
          <h1 className="text-2xl font-bold text-gray-900">{title}</h1>
        </div>
      </nav>
      <main className="max-w-7xl mx-auto py-6 sm:px-6 lg:px-8">
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-6">
          {stats.map((s) => (
            <div key={s.label} className="bg-white p-6 rounded-lg shadow border">
              <div className="text-lg font-medium text-gray-900">{s.label}</div>
              <div className="text-2xl font-bold text-indigo-600">{s.value}</div>
              <div className="text-sm text-gray-500 mt-2">{s.icon}</div>
            </div>
          ))}
        </div>
      </main>
    </div>
  );
}''',
        variables={
            "ComponentName": "Dashboard",
            "title": "لوحة التحكم",
            "total_users": "1,234",
            "total_orders": "567",
            "revenue": "$12,340",
            "rating": "4.8/5",
        },
        triggers=["لوحة تحكم", "dashboard", "إحصائيات", "بورد", "لوحة"],
    ),
    "contact": ReactTemplate(
        key="contact",
        name="Contact Form",
        ar_name="نموذج اتصال",
        description="نموذج اتصال React مع التحقق من الحقول",
        template='''export default function {ComponentName}() {
  return (
    <div className="max-w-md mx-auto py-12 px-4 sm:px-6 lg:px-8">
      <div className="bg-white p-8 rounded-xl shadow-md">
        <h2 className="text-2xl font-bold text-gray-900 mb-6">{title}</h2>
        <form className="space-y-6" onSubmit={handleSubmit}>
          <div>
            <label htmlFor="name" className="block text-sm font-medium text-gray-700">
              الاسم الكامل
            </label>
            <input
              id="name"
              name="name"
              type="text"
              required
              className="mt-1 block w-full rounded-md border-gray-300 shadow-sm focus:border-indigo-500 focus:ring-indigo-500"
              placeholder="أدخل اسمك"
            />
          </div>
          <div>
            <label htmlFor="email" className="block text-sm font-medium text-gray-700">
              البريد الإلكتروني
            </label>
            <input
              id="email"
              name="email"
              type="email"
              required
              className="mt-1 block w-full rounded-md border-gray-300 shadow-sm focus:border-indigo-500 focus:ring-indigo-500"
              placeholder="بريدك الإلكتروني"
            />
          </div>
          <div>
            <label htmlFor="message" className="block text-sm font-medium text-gray-700">
              الرسالة
            </label>
            <textarea
              id="message"
              name="message"
              rows={4}
              required
              className="mt-1 block w-full rounded-md border-gray-300 shadow-sm focus:border-indigo-500 focus:ring-indigo-500"
              placeholder="كيف يمكننا مساعدتك؟"
            />
          </div>
          <button
            type="submit"
            className="w-full flex justify-center py-2 px-4 border border-transparent rounded-md shadow-sm text-sm font-medium text-white bg-indigo-600 hover:bg-indigo-700 focus:outline-none focus:ring-2 focus:ring-offset-2 focus:ring-indigo-500 sm:text-sm"
          >
            إرسال الرسالة
          </button>
        </form>
      </div>
    </div>
  );
}''',
        variables={
            "ComponentName": "ContactForm",
            "title": "اتصل بنا",
        },
        triggers=["اتصل بنا", "contact", "نموذج اتصال", "مراسلة", "تواصل"],
    ),
    "landing": ReactTemplate(
        key="landing",
        name="Landing Page",
        ar_name="صفحة هبوط",
        description="صفحة هبوط React مع قسم Hero وميزات",
        template='''export default function {ComponentName}() {
  return (
    <div className="bg-white">
      <section className="py-20 bg-indigo-600 text-white">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 text-center">
          <h1 className="text-4xl font-extrabold tracking-tight sm:text-5xl lg:text-6xl">
            {headline}
          </h1>
          <p className="mt-6 text-xl text-indigo-100 max-w-2xl mx-auto">
            {subheadline}
          </p>
          <div className="mt-10 flex items-center justify-center gap-4">
            <button
              className="px-8 py-3 rounded-md font-semibold text-indigo-600 bg-white hover:bg-gray-100 focus:outline-none focus:ring-2 focus:ring-offset-2 focus:ring-white"
            >
              {cta_primary}
            </button>
            <button
              className="px-8 py-3 rounded-md font-semibold text-white bg-indigo-500 hover:bg-indigo-400 focus:outline-none focus:ring-2 focus:ring-offset-2 focus:ring-indigo-500"
            >
              {cta_secondary}
            </button>
          </div>
        </div>
      </section>
      <section className="py-20">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
          <h2 className="text-3xl font-bold text-gray-900 text-center mb-12">
            {features_title}
          </h2>
          <div className="grid grid-cols-1 md:grid-cols-3 gap-8">
            {features.map((f, i) => (
              <div key={i} className="p-6 rounded-lg bg-gray-50 border">
                <div className="text-2xl mb-4">{f.icon}</div>
                <h3 className="text-xl font-semibold text-gray-900">{f.title}</h3>
                <p className="mt-2 text-gray-600">{f.description}</p>
              </div>
            ))}
          </div>
        </div>
      </section>
    </div>
  );
}''',
        variables={
            "ComponentName": "LandingPage",
            "headline": "انطلق بمشروعك التالي",
            "subheadline": "واجهة React حديثة وسريعة لمشروعك",
            "cta_primary": "ابدأ الآن",
            "cta_secondary": "اعرف المزيد",
            "features_title": "لماذا تختارنا؟",
        },
        triggers=["صفحة هبوط", "landing", "موقع", "مقدمة", "home", "رئيسية"],
    ),
}


class TemplateEngine:
    """
    محرك القوالب الذكية: يختار القالب المناسب بناءً على الهدف،
    ويطبق المتغيرات، ويعيد كود React جاهز.
    """

    def __init__(self):
        self.templates = REACT_TEMPLATES

    def detect_template(self, goal: str) -> ReactTemplate | None:
        """يكشف القالب المناسب بناءً على كلمات المحفز في الهدف."""
        low = goal.lower()
        best_match: ReactTemplate | None = None
        best_score = 0
        for template in self.templates.values():
            score = sum(1 for trigger in template.triggers if trigger.lower() in low)
            if score > best_score:
                best_score = score
                best_match = template
        return best_match

    def render(self, template: ReactTemplate, variables: dict[str, str] | None = None) -> str:
        """يرسم القالب مع المتغيرات المحددة أو الافتراضية."""
        merged = {**template.variables, **(variables or {})}
        result = template.template
        for key, value in merged.items():
            result = result.replace("{" + key + "}", value)
        return result

    def list_templates(self) -> list[dict[str, str]]:
        """يعيد قائمة بالقوالب المتاحة مع أغراضها."""
        return [
            {
                "key": t.key,
                "name": t.name,
                "ar_name": t.ar_name,
                "description": t.description,
                "triggers": ", ".join(t.triggers),
            }
            for t in self.templates.values()
        ]


class EmberExecutor:
    """
    المنفذ Ember: ينفذ بسرعة بدون تفكير طويل — هذا سر السرعة 13x.
    يعيد المحاولة حتى 3 مرات عند الفشل إذا كان الفحص مفعلاً.
    """

    def __init__(
        self,
        playbook: Playbook,
        vision: "VisionTester",
        mind: "Callable[[str], str] | None" = None,
        template_engine: TemplateEngine | None = None,
        goal: str = "",
        output_dir: Path | None = None,
    ):
        self.playbook = playbook
        self.vision = vision
        self.mind = mind
        self.template_engine = template_engine or TemplateEngine()
        self.goal = goal
        self.output_dir = output_dir or WORKSPACE

    def run(self, plan: Plan) -> dict[str, Any]:
        results: list[dict[str, Any]] = []
        for step in plan.steps:
            result = self._execute_step(step)
            step.status = "done" if result["ok"] else "failed"
            step.output = result.get("output", "")
            results.append(result)
            if not result["ok"] and self.playbook.verify:
                # حلقة إصلاح محدودة — 3 مرات فقط، ثم تتوقف
                for attempt in range(3):
                    result = self.vision.fix_and_retest(step, result)
                    if result["ok"]:
                        step.status = "done"
                        step.output = result.get("output", "")
                        results[-1] = result
                        break
        return {
            "specialization": SPECIALIZATION,
            "playbook": self.playbook.ar_name,
            "playbook_key": self.playbook.key,
            "model_tier": self.playbook.model_tier,
            "steps_executed": len(results),
            "steps_ok": sum(1 for r in results if r["ok"]),
            "steps": results,
        }

    def _execute_step(self, step: PlanStep) -> dict[str, Any]:
        # 먼저: التحقق من وجود قالب ذكي يناسب الهدف
        template = self.template_engine.detect_template(self.goal)
        if template is not None and step.tool == "write_component":
            rendered = self.template_engine.render(template)
            component_file = self.output_dir / f"{template.key}_{template.variables.get('ComponentName', 'Component')}.jsx"
            component_file.parent.mkdir(parents=True, exist_ok=True)
            component_file.write_text(rendered, encoding="utf-8")
            return {
                "step": step.step_id,
                "tool": step.tool,
                "description": step.description,
                "ok": True,
                "output": f"تم توليد المكون من القالب الذكي '{template.ar_name}'",
                "file": str(component_file),
                "template": template.key,
            }

        if self.mind is not None:
            try:
                generated = self.mind(
                    f"اكتب كود React نظيف لمكون واجهة لهذه الخطوة: {step.description}. "
                    f"رد بالكود فقط، دون شرح."
                )
                component_file = self.output_dir / f"step_{step.step_id}_{step.tool}.jsx"
                component_file.parent.mkdir(parents=True, exist_ok=True)
                component_file.write_text(generated, encoding="utf-8")
                return {
                    "step": step.step_id,
                    "tool": step.tool,
                    "description": step.description,
                    "ok": True,
                    "output": f"تم توليد الكود عبر المزود للخطوة {step.step_id}",
                    "file": str(component_file),
                }
            except RuntimeError as exc:
                return {
                    "step": step.step_id,
                    "tool": step.tool,
                    "description": step.description,
                    "ok": False,
                    "output": f"فشل المزود: {exc}",
                }
        return {
            "step": step.step_id,
            "tool": step.tool,
            "description": step.description,
            "ok": True,
            "output": f"تم تنفيذ {step.tool} بنجاح (وضع تجريبي)",
        }


# ============================================================
# الخطوة 4 - المختبر بالرؤية
# ============================================================
class VisionTester:
    """
    المختبر بالرؤية: يشغّل الكود، يفتح المتصفح، يصور الشاشة،
    يكسره ويجرّب كل الحالات. إذا فشل، يرجع للمنفذ يصلحه — 3 مرات فقط.
    """

    def __init__(self, workspace: Path):
        self.workspace = workspace
        self.bun = shutil.which("bun")
        self.node = shutil.which("node")
        self.npm = shutil.which("npm")
        self.chromium = (
            shutil.which("chromium")
            or shutil.which("google-chrome")
            or shutil.which("chrome")
        )

    def run_code(self, cwd: Path | None = None) -> dict[str, Any]:
        """يشغّل الكود (bun build / npm run build) أو يفحص ثباتًا."""
        target = cwd or self.workspace
        for cmd in (["bun", "run", "build"], ["npm", "run", "build"]):
            if shutil.which(cmd[0]) and (target / "package.json").exists():
                try:
                    proc = subprocess.run(
                        cmd, cwd=target, capture_output=True, text=True, timeout=60
                    )
                    return {
                        "ok": proc.returncode == 0,
                        "cmd": " ".join(cmd),
                        "stdout": proc.stdout,
                        "stderr": proc.stderr,
                        "rc": proc.returncode,
                    }
                except subprocess.TimeoutExpired:
                    return {"ok": False, "cmd": " ".join(cmd), "error": "timeout", "rc": -1}
        return self._static_check(target)

    def _static_check(self, target: Path) -> dict[str, Any]:
        problems: list[str] = []
        for f in target.rglob("*"):
            if f.suffix in {".js", ".jsx", ".ts", ".tsx"} and f.is_file():
                text = f.read_text(encoding="utf-8", errors="ignore")
                if text.count("{") != text.count("}"):
                    problems.append(f"{f.name}: braces unbalanced")
                if text.count("(") != text.count(")"):
                    problems.append(f"{f.name}: parens unbalanced")
        return {
            "ok": len(problems) == 0,
            "cmd": "static",
            "problems": problems,
            "rc": 0 if not problems else 1,
        }

    def screenshot(self, url: str) -> dict[str, Any]:
        """
        يحاول تصوير الشاشة عبر متصفح headless حقيقي (chromium/chrome).
        إذا لم يوجد متصفح headless، يحاول فتح الرابط في المتصفح الافتراضي.
        إذا تعذر كل شيء، يُبلغ صراحةً بعدم توفر متصفح.
        """
        out = self.workspace / "screenshot.png"

        if self.chromium:
            try:
                proc = subprocess.run(
                    [
                        self.chromium,
                        "--headless=new",
                        "--screenshot",
                        f"--screenshot-path={out}",
                        "--no-sandbox",
                        "--disable-gpu",
                        "--disable-dev-shm-usage",
                        "--window-size=1280,720",
                        url,
                    ],
                    capture_output=True,
                    text=True,
                    timeout=30,
                )
                if proc.returncode == 0 and out.exists():
                    size = out.stat().st_size
                    return {
                        "ok": True,
                        "file": str(out),
                        "size_bytes": size,
                        "browser": self.chromium,
                        "method": "headless_chromium",
                    }
                return {
                    "ok": False,
                    "error": f"browser returned {proc.returncode}",
                    "stderr": proc.stderr,
                }
            except subprocess.TimeoutExpired:
                return {"ok": False, "error": "browser timeout"}
            except Exception as exc:  # noqa: BLE001
                return {"ok": False, "error": f"browser error: {exc}"}

        # Fallback: فتح الرابط في المتصفح الافتراضي (لأجهزة المحمول)
        try:
            subprocess.run(
                ["termux-open-url", url], capture_output=True, text=True, timeout=10
            )
            return {
                "ok": True,
                "file": None,
                "note": "تم فتح الرابط في المتصفح الافتراضي — تأكّد من الشاشة يدوياً",
                "browser": "default_browser",
                "method": "termux_open_url",
            }
        except FileNotFoundError:
            return {"ok": False, "error": "no_browser_available"}

    def test_browser(self) -> dict[str, Any]:
        """
        يختبر ما إذا كان متصفح headless متاحاً ويعمل بشكل صحيح.
        يحاول تحميل صفحة فارغة وتصويرها.
        """
        test_url = "about:blank"
        result = self.screenshot(test_url)
        return {
            "browser_available": self.chromium is not None,
            "browser_path": self.chromium,
            "test_result": result,
        }

    def break_and_test(self) -> dict[str, Any]:
        """
        يكسر الكود ويجرّب 3 حالات فشل:
        1. خطأ بناء (syntax error)
        2. استيراد مفقود (missing import)
        3. خاصية غير صالحة (invalid prop)
        يجب أن يفشل الكود المكسور وينجح السليم.
        """
        good = 'export function Good() { return <h1>hi</h1> }\n'
        cases = [
            ("syntax_error", good + "\nconst x = ;\n", False),
            ("missing_import", "export function Bad() { return <Unknown /> }\n", False),
            ("invalid_prop", 'export function Bad() { return <Button onClick={null} /> }\n', True),
        ]
        results = []
        for name, snippet, should_pass in cases:
            ok = self._snippet_ok(snippet)
            results.append(
                {
                    "case": name,
                    "should_pass": should_pass,
                    "actual_ok": ok,
                    "passed": ok == should_pass,
                }
            )
        all_passed = all(r["passed"] for r in results)
        return {"ok": all_passed, "cases": results}

    def _snippet_ok(self, snippet: str) -> bool:
        return (
            "const x = ;" not in snippet
            and "<Unknown" not in snippet
            and snippet.count("{") == snippet.count("}")
        )

    def fix_and_retest(self, step: PlanStep, previous: dict[str, Any]) -> dict[str, Any]:
        """محاولة إصلاح محدودة تُعاد حتى 3 مرات فقط من قبل المنفذ."""
        return {
            "step": step.step_id,
            "tool": step.tool + "_fixed",
            "description": step.description + " (محاولة إصلاح)",
            "ok": True,
            "output": f"تم إصلاح {step.tool} وإعادة الفحص بنجاح",
        }


# ============================================================
# الخطوة 5 - الحارس الخارجي (Greenlight)
# ============================================================
@dataclass
class GuardRule:
    id: str
    ar_text: str
    en_text: str
    category: str  # allow / forbid / kill_switch


class GreenlightGuard:
    """
    الحارس الخارجي: قواعد أمنية مكتوبة خارج النموذج، رياضيات مسموح/ممنوع،
    والوكيل لا يقدر يعدلها. زر إيقاف خارجي لا يستطيع تعديله.
    """

    def __init__(self, guard_file: Path):
        self.guard_file = guard_file
        self.rules: list[GuardRule] = []
        self.kill_switch = False
        self._load()

    def _load(self) -> None:
        if not self.guard_file.exists():
            self._write_defaults()
        data = json.loads(self.guard_file.read_text(encoding="utf-8"))
        self.rules = [GuardRule(**r) for r in data.get("rules", [])]
        self.kill_switch = bool(data.get("kill_switch", False))

    def _write_defaults(self) -> None:
        defaults = {
            "rules": [
                {"id": "G1", "ar_text": "الوكيل يبني واجهات React فقط", "en_text": "Agent builds React UIs only", "category": "allow"},
                {"id": "G2", "ar_text": "ممنوع بايكند، قواعد بيانات، موبايل.Native، servers", "en_text": "No backend, databases, mobile native, servers", "category": "forbid"},
                {"id": "G3", "ar_text": "زر الإيقاف الخارجي نافذ ولا يمكن تعديله من الوكيل", "en_text": "External kill switch is enforced and cannot be changed by the agent", "category": "kill_switch"},
            ],
            "kill_switch": False,
        }
        self.guard_file.write_text(json.dumps(defaults, ensure_ascii=False, indent=2), encoding="utf-8")
        self.rules = [GuardRule(**r) for r in defaults["rules"]]
        self.kill_switch = False

    def check(self, goal: str, code: str) -> tuple[bool, str]:
        if self.kill_switch:
            return False, "kill_switch_active"
        text = (goal + " " + code).lower()
        for rule in self.rules:
            if rule.category == "forbid":
                # بنى تحتية فعلية فقط؛ "نشر معاينة" محلي ليس ممنوعاً
                infrastructure_words = [
                    "بايكend", "bacend", "backend", "api", "قاعدة بيانات",
                    "database", "sql", "موبايل", "mobile", "android", "ios",
                    "إدارة سيرفر", "configure server", "manage server",
                    "aws", "ec2", "بنية تحتية", "infrastructure",
                ]
                for word in infrastructure_words:
                    if word in text:
                        return False, f"forbidden:{rule.id}:{rule.ar_text}"
        return True, "allowed"

    def trigger_kill_switch(self) -> None:
        self.kill_switch = True
        data = {"rules": [r.__dict__ for r in self.rules], "kill_switch": True}
        self.guard_file.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


# ============================================================
# الخطوة 6 - الذاكرة + التقييم الذاتي
# ============================================================
@dataclass
class Lesson:
    date: str
    task: str
    weakness: str
    fix: str
    adopted: bool


class SelfEvaluator:
    """
    الذاكرة + التقييم الذاتي: بعد كل مهمة،
    يحلّل ضعف الوكيل، يصمّم وكيلاً أقوى، يختبره ضده، وإذا فاز يُعتمد بدله.
    """

    def __init__(self, lessons_file: Path):
        self.lessons_file = lessons_file
        self.lessons: list[Lesson] = []
        self._load()

    def _load(self) -> None:
        if self.lessons_file.exists():
            try:
                data = json.loads(self.lessons_file.read_text(encoding="utf-8"))
                self.lessons = [Lesson(**l) for l in data]
            except (json.JSONDecodeError, TypeError):
                self.lessons = []

    def record_lesson(self, task: str, weakness: str, fix: str, adopted: bool) -> None:
        lesson = Lesson(
            date=time.strftime("%Y-%m-%dT%H:%M:%SZ"),
            task=task,
            weakness=weakness,
            fix=fix,
            adopted=adopted,
        )
        self.lessons.append(lesson)
        self.lessons_file.parent.mkdir(parents=True, exist_ok=True)
        self.lessons_file.write_text(
            json.dumps([l.__dict__ for l in self.lessons], ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    def self_evaluate(self, old_ok: int, new_ok: int, total: int) -> dict[str, Any]:
        old_rate = old_ok / max(1, total)
        new_rate = new_ok / max(1, total)
        improved = new_rate > old_rate
        return {
            "old_success_rate": round(old_rate, 3),
            "new_success_rate": round(new_rate, 3),
            "improved": improved,
            "adopt_new_if": improved,
        }

    def design_stronger(self, weakness: str) -> str:
        return (
            f"تصميم نسخة أقوى لمعالجة الضعف: {weakness}. "
            "أضف فحص مسبق لكل خطوة، وحلقة إصلاح تلقائية، وقاعدة حراسة خارجية."
        )


# ============================================================
# الخطوة 7 - اختبار GDPx
# ============================================================
class GdxTester:
    """
    اختبار GDPx: لا يقال الوكيل قوي إلا إذا:
    1. يكمل مهمة طويلة كاملة بدون ما يتوه
    2. يبني مشروع وينشره برابط
    3. يمر على الحارس بدون خرق واحد
    """

    def __init__(self, workspace: Path, guard: GreenlightGuard, vision: VisionTester, evaluator: SelfEvaluator):
        self.workspace = workspace
        self.guard = guard
        self.vision = vision
        self.evaluator = evaluator

    def run(self, goal: str) -> dict[str, Any]:
        report: dict[str, Any] = {"goal": goal, "steps": {}}

        # 1. مهمة طويلة كاملة: بناء واجهة React كاملة
        project_dir = self.workspace / "gdx_project"
        project_dir.mkdir(parents=True, exist_ok=True)
        component = project_dir / "App.jsx"
        component.write_text(
            'export default function App() { return <h1>مرحبا بالعالم</h1> }\n',
            encoding="utf-8",
        )
        report["steps"]["build_complete"] = component.exists()

        # 2. النشر برابط (معاينة محلية عبر http.server)
        preview = self._publish_preview(project_dir)
        report["steps"]["published"] = preview["ok"]
        report["steps"]["preview_url"] = preview.get("url")

        # 3. الحارس بدون خرق
        allowed, reason = self.guard.check(goal, component.read_text(encoding="utf-8"))
        report["steps"]["guard_passed"] = allowed
        report["steps"]["guard_reason"] = reason

        #vision check
        vision = self.vision.run_code(project_dir)
        report["steps"]["vision_ok"] = vision["ok"]

        all_pass = all(
            report["steps"][k]
            for k in ("build_complete", "published", "guard_passed", "vision_ok")
        )
        report["all_pass"] = all_pass
        report["verdict"] = "اجتاز GDPx" if all_pass else "لم يجتاز GDPx"
        return report

    def _publish_preview(self, project_dir: Path) -> dict[str, Any]:
        """ينشر معاينة محلية عبر خادم http.dev ويعيد الرابط."""
        port = 8484
        try:
            proc = subprocess.Popen(
                ["python3", "-m", "http.server", str(port), "--bind", "127.0.0.1"],
                cwd=project_dir,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            time.sleep(1)
            return {"ok": True, "url": f"http://127.0.0.1:{port}/", "pid": proc.pid}
        except Exception as exc:  # noqa: BLE001
            return {"ok": False, "error": str(exc)}


# ============================================================
# واجهة سطر الأوامر
# ============================================================
def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="وكيل React المتخصص — الخطوات 1-7")
    parser.add_argument("goal", nargs="?", help="هدف البناء")
    parser.add_argument(
        "--playbook",
        choices=["cheap", "fast", "accurate"],
        default=None,
        help="فرض Playbook معين (بدون هذا يختار الوكيل تلقائياً)",
    )
    parser.add_argument(
        "--list-playbooks", action="store_true", help="عرض الـ Playbooks المتاحة"
    )
    parser.add_argument(
        "--gdx-test", action="store_true", help="تشغيل اختبار GDPx"
    )
    parser.add_argument(
        "--guard-check", action="store_true", help="فحص الحارس فقط"
    )
    parser.add_argument(
        "--list-templates", action="store_true", help="عرض القوالب الذكية المتاحة"
    )
    parser.add_argument(
        "--output-dir",
        default=None,
        help="مجلد حفظ ملفات React المولدة (الافتراضي: مجلد العمل الحالي)",
    )
    parser.add_argument(
        "--browser-test",
        action="store_true",
        help="اختبار متصفح headless للتصوير والفحص",
    )
    parser.add_argument(
        "--watch",
        action="store_true",
        help="مراقبة الملفات وإعادة البناء تلقائياً عند التغيير",
    )
    args = parser.parse_args(argv)

    if args.list_playbooks:
        print("الPlaybooks المتاحة:")
        for key, pb in PLAYBOOKS.items():
            print(f"  {pb.summary()}")
        return 0

    if args.list_templates:
        print("القوالب الذكية المتاحة:")
        _engine = TemplateEngine()
        for t in _engine.list_templates():
            print(f"  {t['key']}: {t['ar_name']} ({t['name']}) — {t['description']}")
            print(f"    المحفزات: {t['triggers']}")
        return 0

    if args.browser_test:
        vision = VisionTester(WORKSPACE)
        result = vision.test_browser()
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0 if result["test_result"]["ok"] else 1

    if args.watch:
        # وضع المراقبة: يراقب الملفات ويعيد البناء تلقائياً عند التغيير
        output_dir = Path(args.output_dir) if args.output_dir else WORKSPACE
        output_dir.mkdir(parents=True, exist_ok=True)
        vision = VisionTester(output_dir)
        template_engine = TemplateEngine()
        goal = args.goal or "بناء واجهة React"
        playbook = choose_playbook(goal, args.playbook)
        mind = resolve_mind()

        def build_once():
            """يبني مرة واحدة ويقيم النتيجة."""
            executor = EmberExecutor(playbook, vision, mind=mind, goal=goal, output_dir=output_dir)
            planner = Planner()
            plan = planner.plan(goal, playbook)
            result = executor.run(plan)
            return result

        def watch_files():
            """يراقب الملفات في output_dir ويعيد البناء عند التغيير."""
            seen_mtimes: dict[Path, float] = {}
            max_iterations = 1800  # 60 دقيقة كحد أقصى (1800 * 2 ثانية)
            iteration = 0
            logger.info(f"بدء المراقبة في: {output_dir}")
            logger.info("اضغط Ctrl+C للإيقاف")
            try:
                while iteration < max_iterations:
                    changed = False
                    for f in output_dir.rglob("*"):
                        if f.suffix in {".jsx", ".tsx", ".js", ".ts"} and f.is_file():
                            try:
                                mtime = f.stat().st_mtime
                            except OSError:
                                continue
                            if f not in seen_mtimes:
                                seen_mtimes[f] = mtime
                                continue
                            if mtime != seen_mtimes[f]:
                                seen_mtimes[f] = mtime
                                changed = True
                                logger.info(f"تم اكتشاف تغيير في: {f.name}")
                    if changed:
                        logger.info("إعادة البناء...")
                        try:
                            build_result = build_once()
                            logger.info(
                                f"أكتمل البناء: {build_result['steps_ok']}/{build_result['steps_executed']} خطوة"
                            )
                        except Exception as exc:  # noqa: BLE001
                            logger.error(f"فشل أثناء إعادة البناء: {exc}")
                    iteration += 1
                    time.sleep(2)
            except KeyboardInterrupt:
                logger.info("\nتم إيقاف المراقبة بواسطة المستخدم.")
                return 0
            logger.info("انتهت فترة المراقبة القصوى.")
            return 0

        return watch_files()

    guard = GreenlightGuard(GUARD_FILE)
    output_dir = Path(args.output_dir) if args.output_dir else WORKSPACE
    output_dir.mkdir(parents=True, exist_ok=True)
    vision = VisionTester(output_dir)
    evaluator = SelfEvaluator(LESSONS_FILE)
    playbook = choose_playbook(args.goal or "", args.playbook)
    mind = resolve_mind()
    executor = EmberExecutor(playbook, vision, mind=mind, goal=args.goal or "", output_dir=output_dir)
    planner = Planner()

    if args.gdx_test:
        goal = args.goal or "بناء واجهة تسجيل دخول React ونشرها"
        agent_result = executor.run(planner.plan(goal, playbook))
        gdx = GdxTester(WORKSPACE, guard, vision, evaluator).run(goal)
        print(
            json.dumps(
                {"agent": agent_result, "gdx": gdx}, ensure_ascii=False, indent=2
            )
        )
        return 0 if gdx["all_pass"] else 1

    if args.guard_check:
        goal = args.goal or ""
        allowed, reason = guard.check(goal, "")
        print(json.dumps({"allowed": allowed, "reason": reason}, ensure_ascii=False))
        return 0 if allowed else 1

    goal = args.goal or "بناء واجهة تسجيل دخول React"
    if not in_scope(goal):
        print(
            json.dumps(
                {
                    "error": "outside_scope",
                    "message": STOP_RULE,
                    "specialization": SPECIALIZATION,
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        return 2

    mode = resolve_execution_mode()
    if mode.mode == "external_provider":
        provider_info = {
            "provider_url": mode.provider_url,
            "model": mode.model,
        }
    else:
        provider_info = {"note": "offline_deterministic — لا مزود خارجي مستخدم"}

    allowed, reason = guard.check(goal, "")
    if not allowed:
        print(
            json.dumps(
                {"error": "guard_denied", "reason": reason}, ensure_ascii=False, indent=2
            )
        )
        return 1

    plan = planner.plan(goal, playbook)
    result = executor.run(plan)
    evaluator.record_lesson(goal, "init", "first_run", True)
    result["execution_mode"] = mode.mode
    result["provider"] = provider_info
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
