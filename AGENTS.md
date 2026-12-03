# AGENTS.md — specialized_agent (وكيل برمجة متخصص)

## مشروع
وكيل برمجة متخصص في مجال واحد فقط، بُني وفق الإطار السباعي للمستخدم (الخطوات 1-7 منفذة وجرّبت).

## التخصص (الخطوة 1 — سطر واحد)
`وكيل متخصص في بناء واجهات React فقط (React UI Components Agent)`.
- يسمح: مكونات React، CSS/Tailwind لواجهات React، صفحات React، تصدير مكونات جاهزة.
- يمنع: بايكند، قواعد بيانات، تطبيقات موبايل.Native، إدارة servers / بنيات تحتية.
- قاعدة الإيقاف: أي طلب خارج واجهات React يُرفض بلطف ويُوجّه للواجهة فقط.

## الإطار ( Playbooks — الخطوة 2 )
- `cheap` (الأرخص): مهمات صغيرة، تكلفة منخفضة، خطوات قليلة، بدون فحص.
- `fast` (الأسرع): مهمات مستعجلة، تنفيذ متوازي، فحص مبدئي.
- `accurate` (الأدق): مهمات مهمة، دقة عالية، فحص متصفح، حلقة إصلاح حتى 3 مرات.
الوكيل يختار Playbook حسب الهدف، مو לפי مزاجه (دالة `choose_playbook`).

## المخطط + المنفذ Ember (الخطوة 3)
- `Planner`: يقسم الطلب لخطوات، كل خطوة أداة واحدة.
- `EmberExecutor`: ينفذ بسرعة بدون تفكير طويل، يعيد المحاولة حتى 3 مرات عند الفشل.

## المختبر بالرؤية (الخطوة 4)
- `VisionTester.run_code()`: يشغّل `bun run build` / `npm run build` إن وُجد `package.json`، وإلا فحص ثبات ثابت (نصيب الأقواس).
- `VisionTester.screenshot()`: يحاول `chromium --headless --screenshot`، وإلا يفتح الرابط في المتصفح الافتراضي عبر `termux-open-url`، وإلا يبلغ عدم توفر متصفح.
- `VisionTester.break_and_test()`: يكسر الكود في 3 حالات (خطأ بناء، استيراد مفقود، خاصية غير صالحة) ويتحقق من أن السليم ينجح والمكسور يفشل.
- حلقة الإصلاح: المنفذ يعيد المحاولة حتى 3 مرات فقط عند الفشل.

## الحارس الخارجي — Greenlight (الخطوة 5)
- ملف خارجي `GREENLIGHT_RULES.json` في مسار العمل (ليس جزء من كود النموذج).
- 3 قواعد: (G1) يبني واجهات React فقط، (G2) يمنع بايكند/قواعد بيانات/موبايل.Native/servers/بنى تحتية، (G3) زر إيقاف خارجي نافذ لا يمكن تعديله من الوكيل.
- `GreenlightGuard.check(goal, code)`: يرجع `(allowed, reason)` قبل أي تنفيذ.
- `GreenlightGuard.trigger_kill_switch()`: يوقف كل شيء خارجيًا.

## الذاكرة + التقييم الذاتي (الخطوة 6)
- `memory/lessons.json`: يسجل دروسًا بعد كل مهمة (ال تاريخ، المهمة، الضعف، الإصلاح، تم الاعتماد).
- `SelfEvaluator.self_evaluate(old_ok, new_ok, total)`: يقارن معدل النجاح قبل وبعد.
- `SelfEvaluator.design_stronger(weakness)`: يصمم نسخة أقوى لمعالجة الضعف.
- إذا فاز الإصدار الجديد على القديم، يُعتمد بدله ويُحفظ الـ Playbook الرابح.

## اختبار GDPx (الخطوة 7)
- `GdxTester.run(goal)`: يتحقق من 3 شروط:
  1. يكمل مهمة طويلة كاملة (بناء واجهة React كاملة) بدون ما يتوه.
  2. يبني مشروع وينشره برابط معاينة محلية عبر `python3 -m http.server`.
  3. يمر على الحارس بدون خرق واحد.
- الناتج: `all_pass` + `verdict` (اجتاز GDPx / لم يجتاز GDPx).

## الملفات
- `react_agent.py`: الكود الرئيسي (الخطوات 1-7).
- `GREENLIGHT_RULES.json`: قواعد الحارس الخارجية (يُنشأ تلقائياً عند التشغيل الأول).
- `memory/lessons.json`: دروس التقييم الذاتي (يُنشأ تلقائياً).
- `AGENTS.md`: هذا الملف.

## وضع التشغيل (محدث)
الوكيل يعمل افتراضياً بدون مزود خارجي (`offline_deterministic`). إذا توفرت متغيرات مزود صالحة، يُفعّل الوضع `external_provider`. لا فشل مغلق عند غياب المزود:

- `resolve_execution_mode()` يرجع `offline_deterministic` افتراضياً
- `external_provider` يُفعّل إذا توفرت:
  - `OPENAI_API_KEY` + `OPENAI_BASE_URL` + `MODEL`
  - أو `MED_MIND_URL` + `MED_MIND_MODEL`

## أوامر التشغيل
```
cd ~/specialized_agent
python3 react_agent.py --list-playbooks
python3 react_agent.py "بناء واجهة تسجيل دخول React" --playbook accurate
python3 react_agent.py "بناء واجهة تسجيل دخول React ونشرها" --gdx-test
python3 react_agent.py "أي هدف" --guard-check
```

## حالة العمل (2026-12-03)
- الخطوات 1-7 منفذة وجرّبت في `react_agent.py` — خطة التطوير مكتملة بالكامل.
- GDX يجتاز: build_complete=true, published=true, guard_passed=true, vision_ok=true, verdict=اجتاز GDPx.
- الوضع الافتراضي `offline_deterministic` — يشتغل بدون مزود خارجي.
- `tests/test_execution_mode.py`: 14 اختبارًا ناجحًا.
- `tests/test_seven_steps.py`: 31 اختبارًا ناجحًا.
- `tests/test_comprehensive.py`: 56 اختبارًا ناجحًا + 2 تخطي (اختبارات end-to-end ضد مزود حقيقي — تُتخطى إذا لم تكن المتغيرات مضبوطة).
- إجمالي الاختبارات: 101 ناجح، 2 متخطي.
- لا بقايا لـ `require_provider` في الكود أو التوثيق.
- النظام الإبداعي: قوالب ذكية (4 قوالب React) + GitHub Actions للاختبار التلقائي + خيار --output-dir + اختبار end-to-end ضد مزود حقيقي (مُعد) + تكامل متصفح headless + وضع --watch.

## مراجعة شاملة وتقيم (2026-12-03)
- نقاط القوة: التخصص بسطر واحد، 3 Playbooks، مخطط + منفذ Ember، مختبر بالرؤية، حارس خارجي، ذاكرة وتقييم ذاتي، اختبار GDPx، نظام القوالب الذكية، CI تلقائي، حفظ ملفات في مجلد محدد، اختبار end-to-end ضد مزود حقيقي (مُعد)، تكامل متصفح headless، وضع المراقبة التلقائي.
- الثغرات الهندسية المتبقية: لا يوجد اختبار gegen مزود خارجي حقيقي (يحتاج متغيرات من المستخدم).

## خطة التطوير (المكتملة بالكامل)
1. ✅ دمج مزود LLM حقيقي (OpenAI-compatible) في `EmberExecutor` — مكتمل عبر `resolve_mind()` + `urllib.request`.
2. ✅ نظام القوالب الذكية (Smart Templates) — 4 قوالب React مدمجة مع محفزات تلقائية.
3. ✅ GitHub Actions للاختبار التلقائي على كل push/PR.
4. ✅ حفظ فعال لملفات مكونات React في workspace مع خيار `--output-dir`.
5. ✅ اختبار end-to-end ضد مزود خارجي حقيقي — مضاف ومُعد (يُتخطى تلقائياً إذا لم تكن المتغيرات مضبوطة).
6. ✅ تكامل مع متصفح headless حقيقي للتصوير والفحص — مكتمل عبر `test_browser()` + `--browser-test`.
7. ✅ وضع `--watch` لمراقبة الملفات وإعادة البناء تلقائياً — مكتمل.
8. ✅ تحسينات الأمان والجودة (step 7.5): SSRF protection، LLM sanitization، logging، pyproject.toml، security tests.

## تحسينات الأمان المطبقة
- `resolve_mind()` يتحقق من scheme (http/https فقط)، hostname (حظر localhost و 169.254.169.254)، والمنفذ (حظر المنافذ المفضلة < 1024)
- `_sanitize_llm_response()` يزيل الأوامر الخطرة (rm, curl, wget, eval, exec, import os, subprocess, __import__, getattr, setattr, delattr) ويستبدلها بـ [REDACTED]
- تحديد حجم الاستجابة: قطع الاستجابات التي تزيد عن 50KB لمنع هجمات DoS
- logging منظم عبر `logging` module موجه إلى stderr مع تنسيق `%(asctime)s [%(levelname)s] %(name)s: %(message)s`

## أوامر التشغيل المحدثة
```
cd ~/specialized_agent
pip install -e .  # تثبيت الحزمة عبر pip
python3 react_agent.py --list-playbooks
python3 react_agent.py "بناء واجهة تسجيل دخول React" --playbook accurate
python3 react_agent.py "بناء واجهة تسجيل دخول React ونشرها" --gdx-test
python3 react_agent.py "أي هدف" --guard-check
python3 react_agent.py "هدف البناء" --output-dir ./my_components
python3 react_agent.py "هدف البناء" --watch
python3 -m pytest -o addopts="" -q tests/
```
