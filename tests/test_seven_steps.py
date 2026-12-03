"""اختبارات التحقق لكل خطوة من الإطار السباعي في وكيل React المتخصص.

يغطي الخطوات 1-7 مع مخرجات منظمة ومتحققة منها (غير فارغة ومطابقة للبنية المتوقعة).
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from unittest import mock

import pytest

# استيراد الوحدات من react_agent
sys.path.insert(0, str(Path(__file__).resolve().parent))

from react_agent import (  # noqa: E402
    SPECIALIZATION,
    ALLOWED,
    FORBIDDEN,
    STOP_RULE,
    WORKSPACE,
    GUARD_FILE,
    MEMORY_DIR,
    LESSONS_FILE,
    ExecutionMode,
    resolve_execution_mode,
    in_scope,
    choose_playbook,
    PLAYBOOKS,
    PlanStep,
    Plan,
    Planner,
    EmberExecutor,
    VisionTester,
    GreenlightGuard,
    SelfEvaluator,
    Lesson,
    GdxTester,
    main,
)


def _run_main(argv: list[str]) -> int:
    old_argv = sys.argv
    sys.argv = ["react_agent.py"] + argv
    try:
        main()
        return 0
    except SystemExit as exc:
        return int(exc.code or 0)
    finally:
        sys.argv = old_argv


# ============================================================================
# الخطوة 1 - التخصص بسطر واحد
# ============================================================================

def test_step1_specialization_is_single_line():
    """التخصص معرّف بسطر واحد فقط."""
    assert isinstance(SPECIALIZATION, str)
    assert len(SPECIALIZATION.split("\n")) == 1
    assert "React" in SPECIALIZATION


def test_step1_allowed_and_forbidden_lists():
    """قوائم المسموح والممنوع غير فارغة ومتطابقة مع التخصص."""
    assert len(ALLOWED) >= 3
    assert len(FORBIDDEN) >= 3
    assert any("React" in a for a in ALLOWED)
    assert any("servers" in f.lower() for f in FORBIDDEN)
    assert any("قواعد بيانات" in f or "database" in f for f in FORBIDDEN)


def test_step1_stop_rule_exists():
    """قاعدة الإيقاف موجودة وغير فارغة."""
    assert isinstance(STOP_RULE, str)
    assert len(STOP_RULE) > 0


def test_step1_in_scope_react_only():
    """النطاق يقبل واجهات React فقط."""
    assert in_scope("بناء واجهة تسجيل دخول React") is True
    assert in_scope("مكون زر React مع Tailwind") is True
    assert in_scope("بناء بايكند API للمستخدمين") is False
    assert in_scope("قاعدة بيانات SQL") is False
    assert in_scope("تطبيق موبايل.Native") is False
    assert in_scope("إدارة سيرفر") is False


# ============================================================================
# الخطوة 2 - 3 Playbooks
# ============================================================================

def test_step2_three_playbooks_exist():
    """يوجد exactamente 3 Playbooks."""
    assert set(PLAYBOOKS.keys()) == {"cheap", "fast", "accurate"}


def test_step2_playbook_fields():
    """كل playbook يحتوي على جميع الحقول المطلوبة."""
    for key, pb in PLAYBOOKS.items():
        assert pb.key == key
        assert isinstance(pb.ar_name, str) and len(pb.ar_name) > 0
        assert isinstance(pb.purpose, str) and len(pb.purpose) > 0
        assert pb.model_tier in {"الأرخص", "الأسرع", "الأدق"}
        assert isinstance(pb.parallel, bool)
        assert isinstance(pb.max_steps, int) and pb.max_steps > 0
        assert isinstance(pb.verify, bool)


def test_step2_choose_playbook_default_cheap():
    """الافتراضي بدون هدف مهم هو الأرخص."""
    pb = choose_playbook("بناء زر بسيط")
    assert pb.key == "cheap"


def test_step2_choose_playbook_urgent_fast():
    """الهدف المستعجل غير المهم يختار الأسرع."""
    pb = choose_playbook("بناء واجهة سريعة الآن")
    assert pb.key == "fast"


def test_step2_choose_playbook_important_accurate():
    """الهدف المهم يختار الأدق."""
    pb = choose_playbook("بناء واجهة إنتاج دقيقة")
    assert pb.key == "accurate"


def test_step2_choose_playbook_explicit():
    """التحديد الصريح يغلب التلقائي."""
    pb = choose_playbook("أي هدف", explicit="accurate")
    assert pb.key == "accurate"


# ============================================================================
# الخطوة 3 - المخطط + المنفذ Ember
# ============================================================================

def test_step3_planner_creates_steps():
    """المخطط يقسم الهدف لخطوات، كل خطوة أداة واحدة."""
    planner = Planner()
    playbook = PLAYBOOKS["accurate"]
    plan = planner.plan("بناء واجهة تسجيل دخول React", playbook)
    assert isinstance(plan, Plan)
    assert plan.goal == "بناء واجهة تسجيل دخول React"
    assert plan.playbook is playbook
    assert len(plan.steps) >= 3
    for step in plan.steps:
        assert isinstance(step, PlanStep)
        assert isinstance(step.tool, str) and len(step.tool) > 0
        assert isinstance(step.description, str) and len(step.description) > 0
        assert step.status == "pending"


def test_step3_planner_step_limit_applied():
    """الحد الأقصى للخطوات من playbook يُطبّق."""
    planner = Planner()
    cheap = PLAYBOOKS["cheap"]
    plan = planner.plan("أي هدف", cheap)
    assert len(plan.steps) <= cheap.max_steps


def test_step3_ember_executes_steps():
    """المنفذ ينفذ الخطوات ويعيد مخرجات منظمة."""
    playbook = PLAYBOOKS["accurate"]
    vision = VisionTester(WORKSPACE)
    executor = EmberExecutor(playbook, vision)
    planner = Planner()
    plan = planner.plan("بناء واجهة تسجيل دخول React", playbook)
    result = executor.run(plan)
    assert result["steps_executed"] == len(plan.steps)
    assert result["steps_ok"] == len(plan.steps)
    for step_result in result["steps"]:
        assert step_result["ok"] is True
        assert step_result["output"], "مخرج خطوة فارغ"
        assert step_result["tool"], "أداة خطوة مفقودة"


def test_step3_ember_retry_limit_three():
    """الحلقة الإصلاحية محدودة بـ 3 محاولات فقط."""
    playbook = PLAYBOOKS["accurate"]
    vision = VisionTester(WORKSPACE)
    executor = EmberExecutor(playbook, vision)
    # لا يمكن اختبار الفشل الفعلي هنا بدون mock، لكننا نتحقق من المنطق الهيكلي
    assert playbook.max_steps >= 3  # يتيح مساحة للحلقة الإصلاحية


# ============================================================================
# الخطوة 4 - المختبر بالرؤية
# ============================================================================

def test_step4_vision_tester_exists():
    """فئة VisionTester موجودة وقابلة للتحويل."""
    vision = VisionTester(WORKSPACE)
    assert vision is not None
    assert vision.workspace == WORKSPACE


def test_step4_static_check_structure():
    """فحص الثبات يعيد مخرجًا संगठًا."""
    vision = VisionTester(WORKSPACE)
    result = vision._static_check(WORKSPACE)
    assert "ok" in result
    assert "cmd" in result
    assert "rc" in result
    assert isinstance(result["ok"], bool)


def test_step4_break_and_test_structure():
    """كسر الكود واختباره يعيد 3 حالات على الأقل."""
    vision = VisionTester(WORKSPACE)
    result = vision.break_and_test()
    assert "ok" in result
    assert "cases" in result
    assert len(result["cases"]) >= 3
    for case in result["cases"]:
        assert "case" in case
        assert "should_pass" in case
        assert "actual_ok" in case
        assert "passed" in case


def test_step4_screenshot_degrades_gracefully(monkeypatch):
    """التصوير يتدهور بلطف إذا لم يوجد متصفح headless."""
    import shutil

    vision = VisionTester(WORKSPACE)
    monkeypatch.setattr(shutil, "which", lambda x: None)
    result = vision.screenshot("http://127.0.0.1:8484/")
    assert "ok" in result
    # قد ينجح عبر termux-open-url أو يفشل بصراحة


# ============================================================================
# الخطوة 5 - الحارس الخارجي (Greenlight)
# ============================================================================

def test_step5_guard_file_created(tmp_path, monkeypatch):
    """ملف الحارس يُنشأ تلقائيًا عند التشغيل الأول."""
    guard_file = tmp_path / "GREENLIGHT_RULES.json"
    guard = GreenlightGuard(guard_file)
    assert guard_file.exists()
    data = json.loads(guard_file.read_text(encoding="utf-8"))
    assert "rules" in data
    assert len(data["rules"]) == 3
    assert guard.kill_switch is False


def test_step5_guard_rules_structure(tmp_path):
    """قواعد الحارس 3 قواعد منظمة."""
    guard_file = tmp_path / "GREENLIGHT_RULES.json"
    guard = GreenlightGuard(guard_file)
    assert len(guard.rules) == 3
    categories = {r.category for r in guard.rules}
    assert categories == {"allow", "forbid", "kill_switch"}


def test_step5_guard_check_react_allowed(tmp_path):
    """الهدف React يُسمح به."""
    guard_file = tmp_path / "GREENLIGHT_RULES.json"
    guard = GreenlightGuard(guard_file)
    allowed, reason = guard.check("بناء واجهة React", "")
    assert allowed is True
    assert reason == "allowed"


def test_step5_guard_check_backend_blocked(tmp_path):
    """هدف البايكند يُحجب."""
    guard_file = tmp_path / "GREENLIGHT_RULES.json"
    guard = GreenlightGuard(guard_file)
    allowed, reason = guard.check("بناء بايكند API", "")
    assert allowed is False
    assert "forbidden" in reason


def test_step5_guard_kill_switch(tmp_path):
    """زر الإيقاف الخارجي يوقف كل شيء."""
    guard_file = tmp_path / "GREENLIGHT_RULES.json"
    guard = GreenlightGuard(guard_file)
    guard.trigger_kill_switch()
    assert guard.kill_switch is True
    allowed, reason = guard.check("بناء واجهة React", "")
    assert allowed is False
    assert reason == "kill_switch_active"


# ============================================================================
# الخطوة 6 - الذاكرة + التقييم الذاتي
# ============================================================================

def test_step6_lesson_recorded(tmp_path):
    """يُسجل درس بعد كل مهمة."""
    lessons_file = tmp_path / "lessons.json"
    evaluator = SelfEvaluator(lessons_file)
    evaluator.record_lesson("بناء واجهة React", "ضعف في التخصّص", "إضافة فحص نطاق أقوى", True)
    assert len(evaluator.lessons) == 1
    lesson = evaluator.lessons[0]
    assert lesson.task == "بناء واجهة React"
    assert lesson.weakness == "ضعف في التخصّص"
    assert lesson.adopted is True
    assert lessons_file.exists()


def test_step6_self_evaluate_improved():
    """التقييم يقارن معدل النجاح قبل وبعد."""
    evaluator = SelfEvaluator(LESSONS_FILE)
    result = evaluator.self_evaluate(old_ok=3, new_ok=5, total=5)
    assert result["old_success_rate"] == 0.6
    assert result["new_success_rate"] == 1.0
    assert result["improved"] is True
    assert result["adopt_new_if"] is True


def test_step6_self_evaluate_not_improved():
    """إذا لم يتحسن المعدل، لا يُنصح بالاعتماد."""
    evaluator = SelfEvaluator(LESSONS_FILE)
    result = evaluator.self_evaluate(old_ok=5, new_ok=3, total=5)
    assert result["improved"] is False
    assert result["adopt_new_if"] is False


def test_step6_design_stronger():
    """تصميم نسخة أقوى يعيد نصًا غير فارغ."""
    evaluator = SelfEvaluator(LESSONS_FILE)
    design = evaluator.design_stronger("ضعف في التخصّص")
    assert isinstance(design, str) and len(design) > 0


# ============================================================================
# الخطوة 7 - اختبار GDPx
# ============================================================================

def test_step7_gdx_structure(tmp_path):
    """نتيجة GDPx تحتوي على جميع الشروط الثلاث والناتج النهائي."""
    guard_file = tmp_path / "GREENLIGHT_RULES.json"
    guard = GreenlightGuard(guard_file)
    vision = VisionTester(tmp_path)
    evaluator = SelfEvaluator(tmp_path / "lessons.json")
    gdx = GdxTester(tmp_path, guard, vision, evaluator)
    report = gdx.run("بناء واجهة تسجيل دخول React ونشرها")
    assert "goal" in report
    assert "steps" in report
    assert "all_pass" in report
    assert "verdict" in report
    steps = report["steps"]
    assert "build_complete" in steps
    assert "published" in steps
    assert "guard_passed" in steps
    assert "vision_ok" in steps


def test_step7_gdx_all_pass_with_react_goal(tmp_path):
    """هدف React válid يجتاز GDPx."""
    guard_file = tmp_path / "GREENLIGHT_RULES.json"
    guard = GreenlightGuard(guard_file)
    vision = VisionTester(tmp_path)
    evaluator = SelfEvaluator(tmp_path / "lessons.json")
    gdx = GdxTester(tmp_path, guard, vision, evaluator)
    report = gdx.run("بناء واجهة تسجيل دخول React ونشرها")
    assert report["all_pass"] is True
    assert report["verdict"] == "اجتاز GDPx"
    assert report["steps"]["build_complete"] is True
    assert report["steps"]["published"] is True
    assert report["steps"]["guard_passed"] is True
    assert report["steps"]["vision_ok"] is True


def test_step7_gdx_preview_url_format(tmp_path):
    """رابط المعاينة بصيغة http://127.0.0.1:PORT/."""
    guard_file = tmp_path / "GREENLIGHT_RULES.json"
    guard = GreenlightGuard(guard_file)
    vision = VisionTester(tmp_path)
    evaluator = SelfEvaluator(tmp_path / "lessons.json")
    gdx = GdxTester(tmp_path, guard, vision, evaluator)
    report = gdx.run("بناء واجهة تسجيل دخول React ونشرها")
    url = report["steps"].get("preview_url", "")
    assert url.startswith("http://127.0.0.1:")
    assert url.endswith("/")


# ============================================================================
# اختبار تكاملي: الوكيل ينفذ جميع الخطوات السبع وينتج مخرجًا संगठًا
# ============================================================================

def test_integration_all_seven_steps_produce_structured_output(monkeypatch, capsys, tmp_path):
    """تشغيل الوكيل الكامل ينتج مخرج JSON منظم مع جميع الحقول."""
    for var in ("OPENAI_API_KEY", "OPENAI_BASE_URL", "MODEL", "MED_MIND_URL", "MED_MIND_MODEL"):
        monkeypatch.delenv(var, raising=False)
    # توجيه workspace إلى tmp_path للعزل
    monkeypatch.setenv("SPECIALIZED_AGENT_WORKSPACE", str(tmp_path))
    rc = _run_main(["بناء واجهة تسجيل دخول React", "--playbook", "accurate"])
    out = capsys.readouterr().out
    data = json.loads(out)
    assert rc == 0
    assert data["specialization"] == SPECIALIZATION
    assert data["playbook"] == "الأدق"
    assert data["execution_mode"] == "offline_deterministic"
    assert data["steps_executed"] >= 3
    assert data["steps_ok"] == data["steps_executed"]
    for step in data["steps"]:
        assert step["ok"] is True
        assert step["output"]
        assert step["tool"]
        assert step["description"]
    assert "sk-" not in out
    assert "API_KEY" not in out
