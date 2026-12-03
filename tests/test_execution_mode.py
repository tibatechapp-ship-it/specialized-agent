"""اختبارات لوضعي التشغيل في وكيل React المتخصص.

يغطي:
- offline_deterministic (الافتراضي بدون مزود): مخرجات غير فارغة ومOrganizationية، رمز خروج 0.
- external_provider: يُفعّل فقط عند توفر المتغيرات، لا تسريب لمفاتيح API في المخرجات.
"""

from __future__ import annotations

import json
import os
import sys
from unittest import mock

import pytest

from react_agent import (
    ExecutionMode,
    resolve_execution_mode,
    resolve_mind,
    in_scope,
    choose_playbook,
    main,
)


def _run_main(argv: list[str]) -> int:
    """يُستدعى main() بأمان dentro من الاختبارات ويعيد رمز الخروج الفعلي."""
    old_argv = sys.argv
    sys.argv = ["react_agent.py"] + argv
    try:
        return main()
    except SystemExit as exc:
        return int(exc.code or 0)
    finally:
        sys.argv = old_argv


# ---------------------------------------------------------------------------
# اختبار الدالة المباشرة resolve_execution_mode()
# ---------------------------------------------------------------------------

def test_resolve_offline_when_no_env(monkeypatch):
    """بدون أي متغيرات مزود → الوضع افتراضياً offline_deterministic."""
    for var in ("OPENAI_API_KEY", "OPENAI_BASE_URL", "MODEL", "MED_MIND_URL", "MED_MIND_MODEL"):
        monkeypatch.delenv(var, raising=False)
    mode = resolve_execution_mode()
    assert mode.mode == "offline_deterministic"
    assert mode.provider_url is None
    assert mode.model is None


def test_resolve_external_provider_openai(monkeypatch):
    """عند توفر OPENAI_* → external_provider مع القيم الصحيحة."""
    for var in ("OPENAI_API_KEY", "OPENAI_BASE_URL", "MODEL", "MED_MIND_URL", "MED_MIND_MODEL"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test123")
    monkeypatch.setenv("OPENAI_BASE_URL", "https://api.openai.com/v1")
    monkeypatch.setenv("MODEL", "gpt-4o-mini")
    mode = resolve_execution_mode()
    assert mode.mode == "external_provider"
    assert mode.provider_url == "https://api.openai.com/v1"
    assert mode.model == "gpt-4o-mini"


def test_resolve_external_provider_med_mind(monkeypatch):
    """عند توفر MED_MIND_* → external_provider."""
    for var in ("OPENAI_API_KEY", "OPENAI_BASE_URL", "MODEL", "MED_MIND_URL", "MED_MIND_MODEL"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv("MED_MIND_URL", "http://127.0.0.1:11434/v1")
    monkeypatch.setenv("MED_MIND_MODEL", "qwen-local")
    mode = resolve_execution_mode()
    assert mode.mode == "external_provider"
    assert mode.provider_url == "http://127.0.0.1:11434/v1"
    assert mode.model == "qwen-local"


def test_resolve_prefers_openai_over_med_mind(monkeypatch):
    """إذا توفرت مجموعتا المتغيرات، يُختار OpenAI أولوية."""
    for var in ("OPENAI_API_KEY", "OPENAI_BASE_URL", "MODEL", "MED_MIND_URL", "MED_MIND_MODEL"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test123")
    monkeypatch.setenv("OPENAI_BASE_URL", "https://api.openai.com/v1")
    monkeypatch.setenv("MODEL", "gpt-4o-mini")
    monkeypatch.setenv("MED_MIND_URL", "http://127.0.0.1:11434/v1")
    monkeypatch.setenv("MED_MIND_MODEL", "qwen-local")
    mode = resolve_execution_mode()
    assert mode.mode == "external_provider"
    assert mode.provider_url == "https://api.openai.com/v1"
    assert mode.model == "gpt-4o-mini"


# ---------------------------------------------------------------------------
# اختبار دالة النطاق in_scope()
# ---------------------------------------------------------------------------

def test_in_scope_react_only():
    assert in_scope("بناء واجهة تسجيل دخول React") is True
    assert in_scope("مكون زر React مع Tailwind") is True


def test_in_scope_blocks_backend():
    assert in_scope("بناء بايكند API للمستخدمين") is False
    assert in_scope("قاعدة بيانات SQL") is False
    assert in_scope("تطبيق موبايل.Native") is False


# ---------------------------------------------------------------------------
# اختبار choose_playbook()
# ---------------------------------------------------------------------------

def test_choose_playbook_default_cheap():
    pb = choose_playbook("بناء زر بسيط")
    assert pb.key == "cheap"


def test_choose_playbook_explicit_accurate():
    pb = choose_playbook("أي هدف", explicit="accurate")
    assert pb.key == "accurate"


# ---------------------------------------------------------------------------
# اختبار main() في وضع offline_deterministic (بدون مزود)
# ---------------------------------------------------------------------------

def test_main_offline_deterministic(monkeypatch, capsys):
    """يجب أن ينجح بدون مزود، مع مخرجات منظمة وغير فارغة لكل خطوة."""
    for var in ("OPENAI_API_KEY", "OPENAI_BASE_URL", "MODEL", "MED_MIND_URL", "MED_MIND_MODEL"):
        monkeypatch.delenv(var, raising=False)
    rc = _run_main(["بناء واجهة تسجيل دخول React", "--playbook", "accurate"])
    out = capsys.readouterr().out
    data = json.loads(out)
    assert rc == 0
    assert data["execution_mode"] == "offline_deterministic"
    assert data["provider"]["note"] == "offline_deterministic — لا مزود خارجي مستخدم"
    assert data["steps_executed"] == 5
    assert data["steps_ok"] == 5
    # كل خطوة مخرجها غير فارغ ومOrganizationي
    for step in data["steps"]:
        assert step["ok"] is True
        assert step["output"], f"الخطوة {step['step']} مخرجها فارغ"
        assert step["tool"], f"الخطوة {step['step']} لا تحتوي على أداة"
        assert step["description"], f"الخطوة {step['step']} لا تحتوي على وصف"
    # لا تسريب لمفاتيح API في المخرجات
    assert "sk-" not in out
    assert "API_KEY" not in out


# ---------------------------------------------------------------------------
# اختبار main() في وضع external_provider (مع متغيرات وهمية)
# ---------------------------------------------------------------------------

def test_main_external_provider(monkeypatch, capsys):
    """عند توفر المتغيرات → external_provider، وينفذ النجاح بدون استدعاء شبكة فعلي."""
    for var in ("OPENAI_API_KEY", "OPENAI_BASE_URL", "MODEL", "MED_MIND_URL", "MED_MIND_MODEL"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv("OPENAI_API_KEY", "sk-dummy-test")
    monkeypatch.setenv("OPENAI_BASE_URL", "https://api.openai.com/v1")
    monkeypatch.setenv("MODEL", "gpt-4o-mini")
    rc = _run_main(["بناء واجهة تسجيل دخول React", "--playbook", "accurate"])
    out = capsys.readouterr().out
    data = json.loads(out)
    assert rc == 0
    assert data["execution_mode"] == "external_provider"
    assert data["provider"]["provider_url"] == "https://api.openai.com/v1"
    assert data["provider"]["model"] == "gpt-4o-mini"
    assert data["steps_executed"] == 5
    assert data["steps_ok"] == 5
    # لا تسريب للمفتاح في المخرجات رغم وجوده في البيئة
    assert "sk-dummy-test" not in out


# ---------------------------------------------------------------------------
# اختبار resolve_mind()
# ---------------------------------------------------------------------------

def test_resolve_mind_none_without_env(monkeypatch):
    """بدون متغيرات OPENAI_* → resolve_mind يُرجع None."""
    for var in ("OPENAI_API_KEY", "OPENAI_BASE_URL", "MODEL"):
        monkeypatch.delenv(var, raising=False)
    assert resolve_mind() is None


def test_resolve_mind_callable_with_env(monkeypatch):
    """مع متغيرات OPENAI_* كاملة → resolve_mind يُرجع دالة قابلة للاستدعاء."""
    for var in ("OPENAI_API_KEY", "OPENAI_BASE_URL", "MODEL"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test-mind")
    monkeypatch.setenv("OPENAI_BASE_URL", "https://api.openai.com/v1")
    monkeypatch.setenv("MODEL", "gpt-4o-mini")
    mind = resolve_mind()
    assert mind is not None
    assert callable(mind)


def test_resolve_mind_partial_env_returns_none(monkeypatch):
    """متغيرات ناقصة → resolve_mind يُرجع None."""
    for var in ("OPENAI_API_KEY", "OPENAI_BASE_URL", "MODEL"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv("OPENAI_API_KEY", "sk-partial")
    monkeypatch.setenv("OPENAI_BASE_URL", "")
    monkeypatch.setenv("MODEL", "gpt-4o-mini")
    assert resolve_mind() is None


# ---------------------------------------------------------------------------
# اختبار الرفض خارج النطاق (خارج تخصص React)
# ---------------------------------------------------------------------------

def test_main_outside_scope(monkeypatch, capsys):
    """الطلب خارج نطاق React يُرفض برمز خروج 2."""
    for var in ("OPENAI_API_KEY", "OPENAI_BASE_URL", "MODEL", "MED_MIND_URL", "MED_MIND_MODEL"):
        monkeypatch.delenv(var, raising=False)
    rc = _run_main(["بناء بايكند API للمستخدمين"])
    out = capsys.readouterr().out
    data = json.loads(out)
    assert rc == 2
    assert data["error"] == "outside_scope"
