"""Interface translation: English (default) and Arabic, with RTL.

The English string is the key. A missing key falls back to English, so a new
string shows up untranslated rather than blank - visible, and easy to fix.

What is translated: the interface chrome (navigation, headings, labels, table
headers, buttons, badges, footers) and the whole About page, because that page
carries the disclosures. What is not translated: the generated explanation
sentences, the evidence values and the corridor and district names, which come
from the data. The About page says so in both languages.
"""
from __future__ import annotations

LANGS = {"en": {"label": "English", "dir": "ltr", "switch": "العربية"},
         "ar": {"label": "العربية", "dir": "rtl", "switch": "English"}}

AR = {
    # shell
    "RoadGuard AI": "RoadGuard AI",
    "SAP internship": "تدريب SAP",
    "Risk overview": "نظرة عامة على المخاطر",
    "Maintenance plan": "خطة الصيانة",
    "SAP orders": "أوامر SAP",
    "Audit trail": "سجل التدقيق",
    "Mock SAP API": "واجهة SAP التجريبية",
    "About the data": "عن البيانات",
    "Simulated data": "بيانات محاكاة",
    "Road geometry from OpenStreetMap. Every risk signal, incident, cost and crew is synthetic.":
        "هندسة الطرق من OpenStreetMap. كل إشارات المخاطر والحوادث والتكاليف وأطقم العمل مُحاكاة.",
    "RoadGuard AI - decision support prototype for the SAP internship project. The priority index is a percentile of predicted risk inside this simulated network, not an accident probability. Road geometry © OpenStreetMap contributors (ODbL). All operational data is simulated.":
        "RoadGuard AI - نموذج أولي لدعم القرار لمشروع تدريب SAP. مؤشر الأولوية هو رتبة مئوية للمخاطر المتوقعة داخل هذه الشبكة المُحاكاة، وليس احتمال وقوع حادث. هندسة الطرق © مساهمو OpenStreetMap (ODbL). جميع البيانات التشغيلية مُحاكاة.",
    "What is real, what is simulated, and the limits": "ما هو حقيقي وما هو مُحاكى، والحدود",

    # index
    "Road network risk": "مخاطر شبكة الطرق",
    "Simulated": "محاكاة",
    "Model: outcome-calibrated": "النموذج: معايَر على النتائج",
    "Critical segments": "مقاطع حرجة",
    "Expected incidents / 6 months": "الحوادث المتوقعة / ٦ أشهر",
    "Segments with data gaps": "مقاطع بها فجوات بيانات",
    "Mean confidence": "متوسط الثقة",
    "3 stars or better (iRAP-style)": "٣ نجوم أو أفضل (على طريقة iRAP)",
    "more in the high tier": "وغيرها في الفئة العالية",
    "model estimate across the network": "تقدير النموذج على مستوى الشبكة",
    "missing or stale surveys": "مسوحات مفقودة أو قديمة",
    "completeness and freshness": "الاكتمال وحداثة البيانات",
    "segments rated": "مقطع تم تقييمه",
    "Risk map": "خريطة المخاطر",
    "click a segment for evidence": "اضغط على مقطع لعرض الأدلة",
    "Critical": "حرج",
    "High": "عالٍ",
    "Medium": "متوسط",
    "Low": "منخفض",
    "Top priority now": "الأولوية الآن",
    "build a plan": "أنشئ خطة",
    "Ranked segments": "المقاطع المرتّبة",
    "All": "الكل",
    "Segment": "المقطع",
    "Corridor": "الطريق",
    "District": "المنطقة",
    "Score": "الدرجة",
    "Tier": "الفئة",
    "Incidents 12m": "حوادث ١٢ شهراً",
    "Predicted 6m": "المتوقع ٦ أشهر",
    "iRAP": "iRAP",
    "Conf.": "الثقة",
    "Data": "البيانات",
    "open": "فتح",
    "gaps": "فجوات",
    "complete": "مكتمل",

    # plan
    "Choose the set of orders that removes the most risk under a budget, crew-day and crew-skill constraint.":
        "اختر مجموعة الأوامر التي تُزيل أكبر قدر من المخاطر في حدود الميزانية وأيام العمل ومهارات الأطقم.",
    "Planning controls": "إعدادات التخطيط",
    "solved exactly (MILP)": "يُحل حلاً دقيقاً (MILP)",
    "Measured effects": "الآثار المقيسة",
    "closed loop, before/after": "حلقة مغلقة، قبل/بعد",
    "Selected orders": "الأوامر المختارة",
    "Planner comparison": "مقارنة المخططات",
    "same budget and crew days": "بنفس الميزانية وأيام العمل",
    "Budget": "الميزانية",
    "Crew days available": "أيام العمل المتاحة",
    "Run planner": "شغّل المخطط",
    "Orders in plan": "الأوامر في الخطة",
    "Budget used": "الميزانية المستخدمة",
    "Crew days used": "أيام العمل المستخدمة",
    "Incidents avoided": "حوادث تم تجنبها",
    "Create order drafts": "إنشاء مسودات الأوامر",
    "Method": "الطريقة",
    "Planner": "المخطط",
    "Rank-and-fix baseline": "خط الأساس: الترتيب ثم الإصلاح",
    "Exact constrained optimum (MILP)": "الحل الأمثل المقيّد (MILP)",
    "Greedy: best effect per EGP": "الجشع: أفضل أثر لكل جنيه",
    "Intervention": "التدخل",
    "Cost": "التكلفة",
    "Days": "الأيام",
    "Crew": "الطاقم",
    "Effect": "الأثر",
    "Predicted": "المتوقع",
    "Observed": "المرصود",
    "Simulated costs and crews": "تكاليف وأطقم مُحاكاة",
    "No orders fit these constraints.": "لا توجد أوامر تحقق هذه القيود.",
    "Governance rule not fully met": "قاعدة الحوكمة غير محققة بالكامل",

    # orders
    "RoadGuard proposes drafts. A maintenance manager approves. Approval creates the order in the mock SAP API.":
        "يقترح RoadGuard مسودات، ويعتمدها مدير الصيانة. الاعتماد يُنشئ الأمر في واجهة SAP التجريبية.",
    "Mock SAP system": "نظام SAP تجريبي",
    "Order drafts": "مسودات الأوامر",
    "Draft": "المسودة",
    "Status": "الحالة",
    "SAP order": "أمر SAP",
    "Created": "أُنشئ",
    "Approve": "اعتماد",
    "Reject": "رفض",
    "API": "الواجهة البرمجية",

    # audit
    "Every score, plan, draft, approval and rejection is appended to a hash chain.":
        "كل درجة وخطة ومسودة واعتماد ورفض يُضاف إلى سلسلة تجزئة.",
    "Events": "الأحداث",
    "Verify chain": "تحقق من السلسلة",
    "Chain status": "حالة السلسلة",
    "Append-only": "إضافة فقط",
    "Head hash": "التجزئة الأخيرة",
    "latest event": "أحدث حدث",
    "since first start": "منذ أول تشغيل",
    "Time": "الوقت",
    "Actor": "المنفّذ",
    "Subject": "الموضوع",
    "Event": "الحدث",
    "Detail": "التفصيل",
    "Hash": "التجزئة",
    "SHA-256 over previous hash": "SHA-256 على التجزئة السابقة",
    "No events yet.": "لا توجد أحداث بعد.",
    "Yes": "نعم",

    # segment
    "Why this score": "لماذا هذه الدرجة",
    "Evidence": "الأدلة",
    "every figure carries its source and timestamp": "كل رقم يحمل مصدره وطابعه الزمني",
    "Incident history": "تاريخ الحوادث",
    "reported incidents per month, last 24 months": "الحوادث المُبلّغ عنها شهرياً، آخر ٢٤ شهراً",
    "Recommended action": "الإجراء الموصى به",
    "Explanation": "التفسير",
    "Real or simulated": "حقيقي أم مُحاكى",
    "per field": "لكل حقل",
    "Data quality": "جودة البيانات",
    "Confidence": "الثقة",
    "Assigned crew": "الطاقم المخصص",
    "Estimated cost": "التكلفة المقدرة",
    "Crew days": "أيام العمل",
    "Design effect": "أثر التصميم",
    "Create SAP order draft": "إنشاء مسودة أمر SAP",
    "As of": "بتاريخ",
    "All required surveys present and current.": "جميع المسوحات المطلوبة موجودة وحديثة.",
}


def translate(text: str, lang: str) -> str:
    """English string in, Arabic out when lang is 'ar'. Unknown keys pass through."""
    if lang == "ar":
        return AR.get(text, text)
    return text


def lang_meta(lang: str) -> dict:
    return LANGS.get(lang, LANGS["en"])
