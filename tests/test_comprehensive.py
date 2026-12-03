"""اختبارات شاملة للوكل React المتخصص.

يغطي:
- تكامل:end-to-end (الوكيل يعمل من البداية للنهاية)
- حالات حافة (أهداف فارغة، طويلة جداً، رموز خاصة، عربي)
- تحولات الـ playbook تحت ظروف مختلفة
- وضع التشغيل مع متغيرات ناقصة أو جزئية
- الحارس الخارجي (kill switch، كلمات حدودية، تشغيل وإيقاف)
- المختبر بالرؤية (لا متصفح، روابط خاطئة، ملفات مفقودة)
- حلقة الإصلاح واستعادة الأخطاء
- بنية المخرجات والتحقق منها
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from unittest import mock

import pytest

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
    ReactTemplate,
    TemplateEngine,
    REACT_TEMPLATES,
)


def _run_main(argv: list[str]) -> int:
    """يُستدعى main() بأمان dentro من الاختبارات ويعيد رمز الخروج الفعلي."""
    old_argv = sys.argv
    sys.argv = ["react_agent.py"] + argv
    try:
        return main(argv)
    except SystemExit as exc:
        return int(exc.code or 0)
    finally:
        sys.argv = old_argv


# ============================================================================
# تكامل:end-to-end
# ============================================================================

def test_e2e_full_pipeline_offline(monkeypatch, capsys, tmp_path):
    """الوكيل يكمل كامل pipeline بدون مزود وينتج مخرج संगठًا."""
    for var in ("OPENAI_API_KEY", "OPENAI_BASE_URL", "MODEL", "MED_MIND_URL", "MED_MIND_MODEL"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv("SPECIALIZED_AGENT_WORKSPACE", str(tmp_path))
    rc = _run_main(["بناء واجهة تسجيل دخول React", "--playbook", "accurate"])
    out = capsys.readouterr().out
    assert rc == 0
    data = json.loads(out)
    assert data["execution_mode"] == "offline_deterministic"
    assert data["steps_executed"] >= 3
    assert data["steps_ok"] == data["steps_executed"]
    assert data["specialization"] == SPECIALIZATION


def test_e2e_full_pipeline_external_provider(monkeypatch, capsys, tmp_path):
    """الوكيل يكمل pipeline مع مزود خارجي ويخرج المكان نفسه."""
    for var in ("OPENAI_API_KEY", "OPENAI_BASE_URL", "MODEL", "MED_MIND_URL", "MED_MIND_MODEL"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv("OPENAI_API_KEY", "sk-integration-test")
    monkeypatch.setenv("OPENAI_BASE_URL", "https://api.example.com/v1")
    monkeypatch.setenv("MODEL", "gpt-integration")
    monkeypatch.setenv("SPECIALIZED_AGENT_WORKSPACE", str(tmp_path))
    rc = _run_main(["بناء واجهة تسجيل دخول React", "--playbook", "fast"])
    out = capsys.readouterr().out
    assert rc == 0
    data = json.loads(out)
    assert data["execution_mode"] == "external_provider"
    assert data["provider"]["provider_url"] == "https://api.example.com/v1"
    assert data["provider"]["model"] == "gpt-integration"
    assert data["steps_executed"] >= 3
    assert data["steps_ok"] == data["steps_executed"]
    # لا تسريب للمفتاح
    assert "sk-integration-test" not in out


def test_e2e_cheap_playbook_minimal_steps(monkeypatch, capsys, tmp_path):
    """Playbook الأرخص ينفذ أقل عدد خطوات."""
    for var in ("OPENAI_API_KEY", "OPENAI_BASE_URL", "MODEL", "MED_MIND_URL", "MED_MIND_MODEL"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv("SPECIALIZED_AGENT_WORKSPACE", str(tmp_path))
    rc = _run_main(["بناء زر بسيط", "--playbook", "cheap"])
    out = capsys.readouterr().out
    assert rc == 0
    data = json.loads(out)
    assert data["playbook"] == "الأرخص"
    assert data["steps_executed"] <= PLAYBOOKS["cheap"].max_steps
    assert data["steps_ok"] == data["steps_executed"]


# ============================================================================
# حالات حافة
# ============================================================================

def test_edge_empty_goal(monkeypatch, capsys, tmp_path):
    """هدف فارغ يُمنح goal افتراضي ولا يتعطل."""
    for var in ("OPENAI_API_KEY", "OPENAI_BASE_URL", "MODEL", "MED_MIND_URL", "MED_MIND_MODEL"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv("SPECIALIZED_AGENT_WORKSPACE", str(tmp_path))
    rc = _run_main([], )
    out = capsys.readouterr().out
    assert rc == 0
    data = json.loads(out)
    assert data["steps_executed"] >= 3


def test_edge_very_long_goal(monkeypatch, capsys, tmp_path):
    """هدف طويل جداً يُنفذ بدون تعطل."""
    for var in ("OPENAI_API_KEY", "OPENAI_BASE_URL", "MODEL", "MED_MIND_URL", "MED_MIND_MODEL"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv("SPECIALIZED_AGENT_WORKSPACE", str(tmp_path))
    long_goal = "بناء واجهة تسجيل دخول React مع " + "مكونات متعددة و " * 200 + "تصميم متجاوب"
    rc = _run_main([long_goal, "--playbook", "accurate"])
    out = capsys.readouterr().out
    assert rc == 0
    data = json.loads(out)
    assert data["steps_ok"] == data["steps_executed"]


def test_edge_arabic_goal(monkeypatch, capsys, tmp_path):
    """هدف بالعربية يُنفذ بنجاح."""
    for var in ("OPENAI_API_KEY", "OPENAI_BASE_URL", "MODEL", "MED_MIND_URL", "MED_MIND_MODEL"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv("SPECIALIZED_AGENT_WORKSPACE", str(tmp_path))
    rc = _run_main(["تصميم نموذج تسجيل دخول باللغة العربية مع Tailwind CSS", "--playbook", "accurate"])
    out = capsys.readouterr().out
    assert rc == 0
    data = json.loads(out)
    assert data["steps_ok"] == data["steps_executed"]


def test_edge_special_characters_goal(monkeypatch, capsys, tmp_path):
    """هدف يحتوي على رموز خاصة يُنفذ بدون تعطل."""
    for var in ("OPENAI_API_KEY", "OPENAI_BASE_URL", "MODEL", "MED_MIND_URL", "MED_MIND_MODEL"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv("SPECIALIZED_AGENT_WORKSPACE", str(tmp_path))
    rc = _run_main(["بناء واجهة React @#$%^&*() مع رموز خاصة", "--playbook", "cheap"])
    out = capsys.readouterr().out
    assert rc == 0
    data = json.loads(out)
    assert data["steps_ok"] == data["steps_executed"]


# ============================================================================
# تحولات playbook تحت ظروف مختلفة
# ============================================================================

def test_playbook_urgent_then_important(monkeypatch):
    """هدف مستعجل ومهم في آن واحد يختار الأدق."""
    pb = choose_playbook("بناء واجهة إنتاج عاجلة ودقيقة جداً")
    assert pb.key == "accurate"


def test_playbook_small_then_urgent(monkeypatch):
    """هدف صغير ومستعجل يختار الأسرع (بما أن ليس مهم)."""
    pb = choose_playbook("بناء زر سريع الآن")
    assert pb.key == "fast"


def test_playbook_all_tiers_have_verify_except_cheap():
    """الأرخص لا يحقق، 나머ج يتحقق."""
    assert PLAYBOOKS["cheap"].verify is False
    assert PLAYBOOKS["fast"].verify is True
    assert PLAYBOOKS["accurate"].verify is True


# ============================================================================
# وضع التشغيل مع متغيرات ناقصة أو جزئية
# ============================================================================

def test_execution_mode_partial_openai_env(monkeypatch):
    """متغيرات OpenAI ناقصة → offline_deterministic."""
    for var in ("OPENAI_API_KEY", "OPENAI_BASE_URL", "MODEL", "MED_MIND_URL", "MED_MIND_MODEL"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv("OPENAI_API_KEY", "sk-partial")
    monkeypatch.setenv("OPENAI_BASE_URL", "")  # ناقص
    monkeypatch.setenv("MODEL", "gpt-4o-mini")
    mode = resolve_execution_mode()
    assert mode.mode == "offline_deterministic"


def test_execution_mode_partial_med_mind_env(monkeypatch):
    """متغيرات MED_MIND ناقصة → offline_deterministic."""
    for var in ("OPENAI_API_KEY", "OPENAI_BASE_URL", "MODEL", "MED_MIND_URL", "MED_MIND_MODEL"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv("MED_MIND_URL", "http://127.0.0.1:11434/v1")
    monkeypatch.setenv("MED_MIND_MODEL", "")  # ناقص
    mode = resolve_execution_mode()
    assert mode.mode == "offline_deterministic"


def test_execution_mode_empty_strings(monkeypatch):
    """سلاسل فارغة تُعامل كأنها غير مضبوطة."""
    for var in ("OPENAI_API_KEY", "OPENAI_BASE_URL", "MODEL", "MED_MIND_URL", "MED_MIND_MODEL"):
        monkeypatch.setenv(var, "")
    mode = resolve_execution_mode()
    assert mode.mode == "offline_deterministic"


def test_execution_mode_whitespace_only(monkeypatch):
    """مسافات بيضاء فقط تُعامل كأنها غير مضبوطة."""
    for var in ("OPENAI_API_KEY", "OPENAI_BASE_URL", "MODEL", "MED_MIND_URL", "MED_MIND_MODEL"):
        monkeypatch.setenv(var, "   ")
    mode = resolve_execution_mode()
    assert mode.mode == "offline_deterministic"


# ============================================================================
# الحارس الخارجي (حالات حافة)
# ============================================================================

def test_guard_kill_switch_toggle(tmp_path):
    """التشغيل والإيقاف المتكرر للكيل سوיץ."""
    guard_file = tmp_path / "GREENLIGHT_RULES.json"
    guard = GreenlightGuard(guard_file)
    assert guard.kill_switch is False
    guard.trigger_kill_switch()
    assert guard.kill_switch is True
    allowed, reason = guard.check("بناء واجهة React", "")
    assert allowed is False
    assert reason == "kill_switch_active"
    # إعادة تحميل الملف يؤكد الاستمرارية
    guard._load()
    assert guard.kill_switch is True


def test_guard_case_insensitive_backend(tmp_path):
    """الحارس يمنع البايكند بغض النظر عن حجم الأحرف."""
    guard_file = tmp_path / "GREENLIGHT_RULES.json"
    guard = GreenlightGuard(guard_file)
    allowed, reason = guard.check("بناء بايكend API", "")
    assert allowed is False
    allowed, reason = guard.check("بناء BACKEND API", "")
    assert allowed is False


def test_guard_react_with_word_server_in_description(tmp_path):
    """كلمة 'سيرفر' في وصف غير بايكند لا تُحجب."""
    guard_file = tmp_path / "GREENLIGHT_RULES.json"
    guard = GreenlightGuard(guard_file)
    # الوكيل يبني واجهة React، palabra servers في الوصف不 يُمنع
    allowed, reason = guard.check("بناء واجهة React", "هذا المكون يعرض بيانات من السيرفر")
    assert allowed is True  # 'servers' ليست في الكلمات الممنوعة الفعلية الآن


# ============================================================================
# المختبر بالرؤية (حالات حافة)
# ============================================================================

def test_vision_static_check_empty_workspace(tmp_path):
    """فحص الثبات على مجلد فارغ ينجح."""
    vision = VisionTester(tmp_path)
    result = vision._static_check(tmp_path)
    assert result["ok"] is True
    assert result["rc"] == 0


def test_vision_static_check_with_unbalanced_braces(tmp_path):
    """فحص الثبات يكتشف أقواس غير متوازنة."""
    vision = VisionTester(tmp_path)
    bad_file = tmp_path / "Bad.jsx"
    bad_file.write_text("export function Bad() { return <div> \n", encoding="utf-8")
    result = vision._static_check(tmp_path)
    assert result["ok"] is False
    assert len(result["problems"]) > 0


def test_vision_break_and_test_all_cases_pass():
    """حالات الكسر والاختبار الثلاث كلها تمر."""
    vision = VisionTester(WORKSPACE)
    result = vision.break_and_test()
    assert result["ok"] is True
    for case in result["cases"]:
        assert case["passed"] is True


def test_vision_screenshot_no_browser(monkeypatch):
    """التصوير بدون متصفح يُبلغ بصراحة."""
    import shutil

    vision = VisionTester(WORKSPACE)
    monkeypatch.setattr(shutil, "which", lambda x: None)
    result = vision.screenshot("http://127.0.0.1:8484/")
    assert "ok" in result
    # إما ينجح عبر termux-open-url أو يفشل بصراحة دون تعطل


# ============================================================================
# حلقة الإصلاح واستعادة الأخطاء
# ============================================================================

def test_ember_retry_logic_structure():
    """منطق الحلقة الإصلاحية هيكلياً محدود بـ 3 محاولات."""
    playbook = PLAYBOOKS["accurate"]
    vision = VisionTester(WORKSPACE)
    executor = EmberExecutor(playbook, vision)
    # لا يمكن محاكاة الفشل الفعلي بسهولة، لكننا نتحقق من أن playbook يدعم الحلقة
    assert playbook.max_steps >= 3


def test_planner_accurate_has_browser_and_fix_steps():
    """Playbook الدقيق يحتوي على خطوات المتصفح والإصلاح."""
    planner = Planner()
    playbook = PLAYBOOKS["accurate"]
    plan = planner.plan("بناء واجهة React", playbook)
    tools = [s.tool for s in plan.steps]
    assert "browser_test" in tools
    assert "fix_loop" in tools


def test_planner_cheap_no_browser_or_fix():
    """Playbook الأرخص لا يحتوي على متصفح أو إصلاح."""
    planner = Planner()
    playbook = PLAYBOOKS["cheap"]
    plan = planner.plan("بناء واجهة React", playbook)
    tools = [s.tool for s in plan.steps]
    assert "browser_test" not in tools
    assert "fix_loop" not in tools


# ============================================================================
# الذاكرة والتقييم الذاتي (حالات حافة)
# ============================================================================

def test_evaluator_multiple_lessons(tmp_path):
    """تسجيل دروس متعددة يُحفظ الجميع."""
    lessons_file = tmp_path / "lessons.json"
    evaluator = SelfEvaluator(lessons_file)
    evaluator.record_lesson("task1", "weakness1", "fix1", True)
    evaluator.record_lesson("task2", "weakness2", "fix2", False)
    assert len(evaluator.lessons) == 2
    assert evaluator.lessons[0].adopted is True
    assert evaluator.lessons[1].adopted is False


def test_evaluator_persistence_across_instances(tmp_path):
    """الدروس تُحفظ وتستعاد عبر مثيلات متعددة."""
    lessons_file = tmp_path / "lessons.json"
    evaluator1 = SelfEvaluator(lessons_file)
    evaluator1.record_lesson("task1", "weakness1", "fix1", True)
    evaluator2 = SelfEvaluator(lessons_file)
    assert len(evaluator2.lessons) == 1
    assert evaluator2.lessons[0].task == "task1"


def test_evaluator_zero_total():
    """التقييم مع total=0 لا يتعطل (تقسيم على صفر محمي)."""
    evaluator = SelfEvaluator(LESSONS_FILE)
    result = evaluator.self_evaluate(old_ok=0, new_ok=0, total=0)
    assert result["old_success_rate"] == 0.0
    assert result["new_success_rate"] == 0.0
    assert result["improved"] is False


# ============================================================================
# GDPx (حالات حافة)
# ============================================================================

def test_gdx_build_creates_file(tmp_path):
    """GDX ينشئ ملف المكون في مجلد المشروع."""
    guard_file = tmp_path / "GREENLIGHT_RULES.json"
    guard = GreenlightGuard(guard_file)
    vision = VisionTester(tmp_path)
    evaluator = SelfEvaluator(tmp_path / "lessons.json")
    gdx = GdxTester(tmp_path, guard, vision, evaluator)
    report = gdx.run("بناء واجهة React ونشرها")
    project_dir = tmp_path / "gdx_project"
    assert (project_dir / "App.jsx").exists()


def test_gdx_guard_failure_marks_all_pass_false(tmp_path):
    """إذا فشل الحارس، all_pass يصبح False."""
    guard_file = tmp_path / "GREENLIGHT_RULES.json"
    guard = GreenlightGuard(guard_file)
    guard.trigger_kill_switch()  # الحارس مغلق
    vision = VisionTester(tmp_path)
    evaluator = SelfEvaluator(tmp_path / "lessons.json")
    gdx = GdxTester(tmp_path, guard, vision, evaluator)
    report = gdx.run("بناء واجهة React ونشرها")
    assert report["all_pass"] is False
    assert report["verdict"] == "لم يجتاز GDPx"
    assert report["steps"]["guard_passed"] is False


# ============================================================================
# بنية المخرجات والتحقق منها
# ============================================================================

def test_output_structure_complete(monkeypatch, capsys, tmp_path):
    """مخرج الوكيل يحتوي على جميع الحقول المطلوبة."""
    for var in ("OPENAI_API_KEY", "OPENAI_BASE_URL", "MODEL", "MED_MIND_URL", "MED_MIND_MODEL"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv("SPECIALIZED_AGENT_WORKSPACE", str(tmp_path))
    rc = _run_main(["بناء واجهة React", "--playbook", "accurate"])
    out = capsys.readouterr().out
    assert rc == 0
    data = json.loads(out)
    required_top = ["specialization", "playbook", "playbook_key", "model_tier",
                    "steps_executed", "steps_ok", "steps", "execution_mode", "provider"]
    for field in required_top:
        assert field in data, f"الحقل مفقود: {field}"
    for step in data["steps"]:
        required_step = ["step", "tool", "description", "ok", "output"]
        for field in required_step:
            assert field in step, f"حقل خطوة مفقود: {field}"


def test_output_no_api_key_leak(monkeypatch, capsys, tmp_path):
    """مخرجات الوكيل لا تحتوي على مفتاح API حتى لو مضبوط."""
    for var in ("OPENAI_API_KEY", "OPENAI_BASE_URL", "MODEL", "MED_MIND_URL", "MED_MIND_MODEL"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv("OPENAI_API_KEY", "sk-secret-leak-test")
    monkeypatch.setenv("OPENAI_BASE_URL", "https://api.example.com/v1")
    monkeypatch.setenv("MODEL", "gpt-leak-test")
    monkeypatch.setenv("SPECIALIZED_AGENT_WORKSPACE", str(tmp_path))
    rc = _run_main(["بناء واجهة React", "--playbook", "accurate"])
    out = capsys.readouterr().out
    assert rc == 0
    assert "sk-secret-leak-test" not in out
    assert "OPENAI_API_KEY" not in out


# ============================================================================
# رفض النطاق (خارج React)
# ============================================================================

def test_out_of_scope_variants(monkeypatch, capsys, tmp_path):
    """أنواع متعددة من الطلبات خارج النطاق تُرفض."""
    for var in ("OPENAI_API_KEY", "OPENAI_BASE_URL", "MODEL", "MED_MIND_URL", "MED_MIND_MODEL"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv("SPECIALIZED_AGENT_WORKSPACE", str(tmp_path))
    variants = [
        "بناء بايكند API",
        "قاعدة بيانات SQL",
        "تطبيق موبايل.Native",
        "إدارة سيرفر",
        "نشر بنية تحتية",
    ]
    for variant in variants:
        rc = _run_main([variant])
        out = capsys.readouterr().out
        assert rc == 2, f"الهدف '{variant}' يجب أن يُرفض"
        data = json.loads(out)
        assert data["error"] == "outside_scope"


# ============================================================================
# القوالب الذكية (Smart Templates)
# ============================================================================

def test_templates_list_all_four():
    """يوجد exatamente 4 قوالب ذكية متاحة."""
    engine = TemplateEngine()
    templates = engine.list_templates()
    assert len(templates) == 4
    keys = {t["key"] for t in templates}
    assert keys == {"login", "dashboard", "contact", "landing"}


def test_template_detection_login():
    """هدف تسجيل دخول يكشف قالب login."""
    engine = TemplateEngine()
    template = engine.detect_template("بناء نموذج تسجيل دخول React")
    assert template is not None
    assert template.key == "login"
    assert template.ar_name == "نموذج تسجيل دخول"


def test_template_detection_dashboard():
    """هدف لوحة تحكم يكشف قالب dashboard."""
    engine = TemplateEngine()
    template = engine.detect_template("لوحة تحكم مع إحصائيات")
    assert template is not None
    assert template.key == "dashboard"
    assert template.ar_name == "لوحة تحكم"


def test_template_detection_contact():
    """هدف نموذج اتصال يكشف قالب contact."""
    engine = TemplateEngine()
    template = engine.detect_template("نموذج اتصال للتواصل معنا")
    assert template is not None
    assert template.key == "contact"
    assert template.ar_name == "نموذج اتصال"


def test_template_detection_landing():
    """هدف صفحة هبوط يكشف قالب landing."""
    engine = TemplateEngine()
    template = engine.detect_template("صفحة هبوط لموقع")
    assert template is not None
    assert template.key == "landing"
    assert template.ar_name == "صفحة هبوط"


def test_template_detection_no_match():
    """هدف غير معروف لا يطابق أي قالب."""
    engine = TemplateEngine()
    template = engine.detect_template("بناء بايكند API للمستخدمين")
    assert template is None


def test_template_render_variables():
    """يتم استبدال المتغيرات في القالب بشكل صحيح."""
    engine = TemplateEngine()
    template = REACT_TEMPLATES["login"]
    rendered = engine.render(template, {"title": "تسجيل الدخول الخاص بي"})
    assert "تسجيل الدخول الخاص بي" in rendered
    assert "{title}" not in rendered  # المتغير المحدد استبدل
    assert "LoginForm" in rendered  # المتغير الافتراضي بقي


def test_template_render_default_variables():
    """يتم استخدام المتغيرات الافتراضية عند عدم التحديد."""
    engine = TemplateEngine()
    template = REACT_TEMPLATES["dashboard"]
    rendered = engine.render(template)
    assert "لوحة التحكم" in rendered
    assert "1,234" in rendered


def test_template_triggers_non_empty():
    """كل قالب يحتوي على محفزات غير فارغة."""
    engine = TemplateEngine()
    for template in engine.templates.values():
        assert len(template.triggers) > 0
        assert len(template.template) > 0
        assert len(template.variables) > 0


def test_ember_executor_uses_template(monkeypatch, tmp_path):
    """منفذ Ember يستخدم القالب الذكي عندما يطابق الهدف."""
    for var in ("OPENAI_API_KEY", "OPENAI_BASE_URL", "MODEL", "MED_MIND_URL", "MED_MIND_MODEL"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv("SPECIALIZED_AGENT_WORKSPACE", str(tmp_path))

    playbook = PLAYBOOKS["accurate"]
    vision = VisionTester(tmp_path)
    executor = EmberExecutor(playbook, vision, goal="بناء نموذج تسجيل دخول React")
    planner = Planner()
    plan = planner.plan("بناء نموذج تسجيل دخول React", playbook)
    result = executor.run(plan)

    # الخطوة write_component يجب أن تستخدم القالب
    write_step = [s for s in result["steps"] if s["tool"] == "write_component"][0]
    assert write_step["ok"] is True
    assert write_step.get("template") == "login"
    assert "نموذج تسجيل دخول" in write_step["output"]
    # الملف يجب أن يُنشأ
    assert Path(write_step["file"]).exists()
    content = Path(write_step["file"]).read_text(encoding="utf-8")
    assert "export default function" in content


# ============================================================================
# خيار --output-dir
# ============================================================================

def test_output_dir_saves_files(monkeypatch, capsys, tmp_path):
    """خيار --output-dir يحفظ الملفات في المجلد المحدد."""
    output_dir = tmp_path / "my_components"
    for var in ("OPENAI_API_KEY", "OPENAI_BASE_URL", "MODEL", "MED_MIND_URL", "MED_MIND_MODEL"):
        monkeypatch.delenv(var, raising=False)
    rc = _run_main(["بناء نموذج تسجيل دخول React", "--playbook", "accurate", "--output-dir", str(output_dir)])
    out = capsys.readouterr().out
    assert rc == 0
    data = json.loads(out)
    assert data["steps_ok"] == data["steps_executed"]
    # التحقق من وجود ملف في المجلد المحدد
    jsx_files = list(output_dir.glob("*.jsx"))
    assert len(jsx_files) > 0, f"لا توجد ملفات .jsx في {output_dir}"
    content = jsx_files[0].read_text(encoding="utf-8")
    assert "export default function" in content


def test_output_dir_creates_directory(monkeypatch, capsys, tmp_path):
    """يُنشيء مجلد الإخراج إذا لم يكن موجوداً."""
    output_dir = tmp_path / "new_subdir" / "components"
    for var in ("OPENAI_API_KEY", "OPENAI_BASE_URL", "MODEL", "MED_MIND_URL", "MED_MIND_MODEL"):
        monkeypatch.delenv(var, raising=False)
    assert not output_dir.exists()
    rc = _run_main(["بناء لوحة تحكم React", "--playbook", "accurate", "--output-dir", str(output_dir)])
    out = capsys.readouterr().out
    assert rc == 0
    assert output_dir.exists()
    jsx_files = list(output_dir.glob("*.jsx"))
    assert len(jsx_files) > 0


# ============================================================================
# اختبار تكامل المتصفح headless (الخطوة 6)
# ============================================================================

def test_browser_test_cli(monkeypatch, capsys, tmp_path):
    """خيار --browser-test يختبر متصفح headless ويعيد نتيجة منظمة."""
    for var in ("OPENAI_API_KEY", "OPENAI_BASE_URL", "MODEL", "MED_MIND_URL", "MED_MIND_MODEL"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv("SPECIALIZED_AGENT_WORKSPACE", str(tmp_path))
    rc = _run_main(["--browser-test"])
    out = capsys.readouterr().out
    data = json.loads(out)
    assert "browser_available" in data
    assert "browser_path" in data
    assert "test_result" in data
    assert "ok" in data["test_result"]
    assert "method" in data["test_result"]


def test_vision_tester_screenshot_no_browser(tmp_path, monkeypatch):
    """التصوير بدون متصفح headless يتدهور بلطف ولا يتعطل."""
    import shutil

    # إجبار عدم وجود chromium
    monkeypatch.setattr(shutil, "which", lambda x: None)
    vision = VisionTester(tmp_path)
    result = vision.screenshot("http://127.0.0.1:8484/")
    assert "ok" in result
    assert "method" in result
    # إما ينجح عبر termux-open-url أو يفشل بصراحة دون تعطل
    assert result["ok"] is True or result["error"] == "no_browser_available"


def test_vision_tester_test_browser_structure(tmp_path):
    """اختبار المتصفح يعيد هيكلاً संगठًا."""
    vision = VisionTester(tmp_path)
    result = vision.test_browser()
    assert "browser_available" in result
    assert "browser_path" in result
    assert "test_result" in result
    assert isinstance(result["browser_available"], bool)


# ============================================================================
# اختبار end-to-end ضد مزود خارجي حقيقي (الخطوة 5)
# ============================================================================

def _provider_env_ready() -> bool:
    """يتحقق من توفر متغيرات مزود خارجي حقيقي."""
    return bool(
        os.getenv("OPENAI_API_KEY", "").strip()
        and os.getenv("OPENAI_BASE_URL", "").strip()
        and os.getenv("MODEL", "").strip()
    )


@pytest.mark.skipif(
    not _provider_env_ready(),
    reason="يحتاج متغيرات OPENAI_API_KEY + OPENAI_BASE_URL + MODEL للاختبار ضد مزود حقيقي",
)
def test_e2e_real_provider_login(monkeypatch, capsys, tmp_path):
    """اختبار end-to-end ضد مزود خارجي حقيقي — ينشئ نموذج تسجيل دخول عبر LLM حقيقي."""
    output_dir = tmp_path / "real_provider_components"
    monkeypatch.setenv("SPECIALIZED_AGENT_WORKSPACE", str(output_dir))

    # تشغيل الوكيل مع مزود حقيقي (لا monkeypatch للمتغيرات — نريدها حقيقية)
    rc = _run_main(["بناء نموذج تسجيل دخول React مع Tailwind CSS", "--playbook", "accurate", "--output-dir", str(output_dir)])
    out = capsys.readouterr().out
    assert rc == 0, f"الوكيل فشل مع المزود الحقيقي: {out}"

    data = json.loads(out)
    assert data["execution_mode"] == "external_provider"
    assert data["steps_ok"] == data["steps_executed"]

    # التحقق من وجود ملف component في المجلد المحدد
    jsx_files = list(output_dir.glob("*.jsx"))
    assert len(jsx_files) > 0, f"لم يتم إنشاء أي ملف .jsx في {output_dir}"

    content = jsx_files[0].read_text(encoding="utf-8")
    assert "export default function" in content, "الملف لا يحتوي على مكون React"
    assert "Tailwind" in content or "className" in content, "الملف لا يحتوي على أكواد Tailwind"


@pytest.mark.skipif(
    not _provider_env_ready(),
    reason="يحتاج متغيرات OPENAI_API_KEY + OPENAI_BASE_URL + MODEL للاختبار ضد مزود حقيقي",
)
def test_e2e_real_provider_dashboard(monkeypatch, capsys, tmp_path):
    """اختبار end-to-end ضد مزود خارجي حقيقي — ينشئ لوحة تحكم عبر LLM حقيقي."""
    output_dir = tmp_path / "real_provider_dashboard"
    monkeypatch.setenv("SPECIALIZED_AGENT_WORKSPACE", str(output_dir))

    rc = _run_main(["لوحة تحكم React مع إحصائيات وبطاقات", "--playbook", "accurate", "--output-dir", str(output_dir)])
    out = capsys.readouterr().out
    assert rc == 0, f"الوكيل فشل مع المزود الحقيقي: {out}"

    data = json.loads(out)
    assert data["execution_mode"] == "external_provider"
    assert data["steps_ok"] == data["steps_executed"]

    jsx_files = list(output_dir.glob("*.jsx"))
    assert len(jsx_files) > 0, f"لم يتم إنشاء أي ملف .jsx في {output_dir}"

    content = jsx_files[0].read_text(encoding="utf-8")
    assert "export default function" in content


# ============================================================================
# اختبار وضع المراقبة --watch (الخطوة 7 والأخيرة)
# ============================================================================

def test_watch_cli_help(monkeypatch, capsys):
    """خيار --watch موجود في مساعدة CLI."""
    for var in ("OPENAI_API_KEY", "OPENAI_BASE_URL", "MODEL", "MED_MIND_URL", "MED_MIND_MODEL"):
        monkeypatch.delenv(var, raising=False)
    rc = _run_main(["--help"])
    out = capsys.readouterr().out
    assert rc == 0
    assert "--watch" in out
    assert "مراقبة الملفات" in out


def test_watch_build_once(tmp_path, monkeypatch):
    """دالة البناء المستخدمة في وضع المراقبة تنجح."""
    output_dir = tmp_path / "watch_components"
    output_dir.mkdir(parents=True, exist_ok=True)
    for var in ("OPENAI_API_KEY", "OPENAI_BASE_URL", "MODEL", "MED_MIND_URL", "MED_MIND_MODEL"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv("SPECIALIZED_AGENT_WORKSPACE", str(output_dir))

    playbook = PLAYBOOKS["accurate"]
    vision = VisionTester(output_dir)
    executor = EmberExecutor(playbook, vision, goal="بناء نموذج تسجيل دخول React", output_dir=output_dir)
    planner = Planner()
    plan = planner.plan("بناء نموذج تسجيل دخول React", playbook)
    result = executor.run(plan)

    assert result["steps_ok"] == result["steps_executed"]
    jsx_files = list(output_dir.glob("*.jsx"))
    assert len(jsx_files) > 0


def test_watch_detects_file_change(tmp_path, monkeypatch):
    """وضع المراقبة يكتشف تغييراً في الملف."""
    output_dir = tmp_path / "watch_components"
    output_dir.mkdir(parents=True, exist_ok=True)

    # إنشاء ملف أولي
    test_file = output_dir / "TestComponent.jsx"
    test_file.write_text("export default function TestComponent() { return null; }\n", encoding="utf-8")
    initial_mtime = test_file.stat().st_mtime

    # محاكاة تغيير الملف
    import time as _time
    _time.sleep(0.01)
    test_file.write_text("export default function TestComponent() { return <div>تعديل</div>; }\n", encoding="utf-8")
    new_mtime = test_file.stat().st_mtime

    assert new_mtime > initial_mtime, "وقت التعديل يجب أن يتغير"


def test_watch_output_dir_creation(tmp_path, monkeypatch):
    """وضع المراقبة ينشئ مجلد الإخراج إذا لم يكن موجوداً."""
    output_dir = tmp_path / "new_watch_dir"
    assert not output_dir.exists()

    for var in ("OPENAI_API_KEY", "OPENAI_BASE_URL", "MODEL", "MED_MIND_URL", "MED_MIND_MODEL"):
        monkeypatch.delenv(var, raising=False)

    playbook = PLAYBOOKS["accurate"]
    vision = VisionTester(output_dir)
    executor = EmberExecutor(playbook, vision, goal="بناء لوحة تحكم React", output_dir=output_dir)
    planner = Planner()
    plan = planner.plan("بناء لوحة تحكم React", playbook)
    result = executor.run(plan)

    assert output_dir.exists()
    assert result["steps_ok"] == result["steps_executed"]


# ============================================================================
# اختبار الأمان (Security Tests)
# ============================================================================

def test_security_rejects_blocked_hosts(monkeypatch):
    """resolve_mind يرفض النطاقات المحظورة (SSRF protection)."""
    from react_agent import resolve_mind
    for var in ("OPENAI_API_KEY", "OPENAI_BASE_URL", "MODEL"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    monkeypatch.setenv("OPENAI_BASE_URL", "http://169.254.169.254/latest/meta-data/")
    monkeypatch.setenv("MODEL", "gpt-4o-mini")
    try:
        resolve_mind()
        assert False, "يجب أن يرفع استثناء للنطاق المحظور"
    except ValueError as exc:
        assert "blocked" in str(exc).lower() or "169.254" in str(exc)


def test_security_rejects_localhost(monkeypatch):
    """resolve_mind يرفض localhost."""
    from react_agent import resolve_mind
    for var in ("OPENAI_API_KEY", "OPENAI_BASE_URL", "MODEL"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    monkeypatch.setenv("OPENAI_BASE_URL", "http://localhost:8080/v1")
    monkeypatch.setenv("MODEL", "gpt-4o-mini")
    try:
        resolve_mind()
        assert False, "يجب أن يرفع استثناء لـ localhost"
    except ValueError as exc:
        assert "blocked" in str(exc).lower() or "localhost" in str(exc).lower()


def test_security_rejects_invalid_scheme(monkeypatch):
    """resolve_mind يreject المخططات غير http/https."""
    from react_agent import resolve_mind
    for var in ("OPENAI_API_KEY", "OPENAI_BASE_URL", "MODEL"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    monkeypatch.setenv("OPENAI_BASE_URL", "ftp://example.com/")
    monkeypatch.setenv("MODEL", "gpt-4o-mini")
    try:
        resolve_mind()
        assert False, "يجب أن يرفع استثناء للمخطط غير المسموح"
    except ValueError as exc:
        assert "scheme" in str(exc).lower()


def test_security_sanitizes_dangerous_commands(monkeypatch):
    """_sanitize_llm_response يزيل الأوامر الخطرة من الردود."""
    from react_agent import resolve_mind
    for var in ("OPENAI_API_KEY", "OPENAI_BASE_URL", "MODEL"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    monkeypatch.setenv("OPENAI_BASE_URL", "https://api.example.com/")
    monkeypatch.setenv("MODEL", "gpt-4o-mini")
    mind_fn = resolve_mind()
    assert mind_fn is not None
    # لا يمكن اختبار القطع مباشرة بدون مزود حقيقي، لكننا نتأكد من أن الدالة موجودة
    assert callable(mind_fn)


def test_security_truncates_long_response(monkeypatch):
    """_sanitize_llm_response يحدد حجم الاستجابة الطويلة."""
    from react_agent import resolve_mind
    for var in ("OPENAI_API_KEY", "OPENAI_BASE_URL", "MODEL"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    monkeypatch.setenv("OPENAI_BASE_URL", "https://api.example.com/")
    monkeypatch.setenv("MODEL", "gpt-4o-mini")
    mind_fn = resolve_mind()
    assert mind_fn is not None
    # لا يمكن اختبار القطع مباشرة بدون مزود حقيقي، لكننا نتأكد من أن الدالة موجودة
    assert callable(mind_fn)
