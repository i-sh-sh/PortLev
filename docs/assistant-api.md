# חוזה API ומנוע ההמלצות של העוזר האקדמי (`AB#175`, `AB#176`)

מסמך זה מתאר את חוזה הנתונים (`DTO`), בניית ההקשר המאובטח, מנוע הדירוג הדטרמיניסטי ונתיב ההמלצות של העוזר האקדמי. הוא משמש כבסיס לעבודת הממשק (`#177`) ולשילובים של עמית (`#8`, `#9`, `#13`).

## 1. נתיב API

`POST /api/assistant/recommend`

- **הזדהות:** חובה `Authorization: Bearer <Firebase ID Token>` (מוגן ב־`login_required` ב־`main.py`). בקשה ללא התחברות מחזירה `401`.
- **כותרות תשובה:** `Cache-Control: no-store`.
- **בידוד משתמש וסודות (`AB#175`):** זהות המשתמש נלקחת אך ורק מ־`CurrentUser` (`user.uid`). שדות לא מוכרים בבקשה (כגון `uid`, `moodleToken`, `wstoken`, `email`) נזרקים אוטומטית ב־Pydantic (`extra="ignore"`) ולעולם לא נשמרים או נשלחים ל־AI.

### גוף בקשה (`AssistantRecommendRequest`)
```json
{
  "question": "במה כדאי להתמקד השבוע?",
  "assignments": [
    {
      "id": 970467,
      "name": "תרגיל בית 8",
      "courseId": 150101,
      "due": 1798664400,
      "status": "new",
      "avgHours": 4.5,
      "reportsCount": 12
    }
  ],
  "courses": [
    { "id": 150101, "fullname": "150101.2.5787 - אוטומטים ושפות פורמליות" }
  ],
  "hiddenIds": [999999],
  "maxItems": 5
}
```
- תומך גם ב־`snake_case` (`course_id`, `course_name`, `hidden_ids`, `max_items`, `avg_hours`, `reports_count`) וגם ב־`camelCase` התואם ל־snapshot של Moodle ב־Frontend.
- מטלות מוסתרות (`hiddenIds`) ומטלות בסטטוס `submitted` מסוננות החוצה לפני הדירוג. מטלות בסטטוס `unknown` נשארות פתוחות.

### גוף תשובה (`AssistantRecommendResponse`)
```json
{
  "summary": "מצאתי 3 מטלות פתוחות. מומלץ להתחיל מ־תרגיל בית 8 (אוטומטים ושפות פורמליות) לפי סדר הדחיפות למטה.",
  "recommendations": [
    {
      "rank": 1,
      "id": 970467,
      "name": "תרגיל בית 8",
      "course": "אוטומטים ושפות פורמליות",
      "due": 1798664400,
      "due_display": "30.12.2026, 23:00",
      "urgency": "urgent",
      "days_left": 3,
      "status": "new",
      "avg_hours": 4.5,
      "reports_count": 12,
      "reason": "להגשה השבוע (30.12.2026, 23:00) — כדאי לתכנן לה זמן בקרוב (כ־4.5 שעות השקעה ממוצעות)."
    }
  ],
  "source": "ai",
  "data_version": "a1b2c3d4e5f60718",
  "total_open": 3
}
```
- `source`: `"ai"` (נימוקים מ־Gemini מאומתים), `"fallback"` (דירוג ונימוקים דטרמיניסטיים מהשרת במקרה של `mock`, timeout או תקלת ספק), או `"empty"` (אין מטלות פתוחות).
- `data_version`: גיבוב SHA-256 קצר של המטלות הפתוחות המאומתות, לזיהוי שינויי נתונים ב־`#6` וב־`#178` ללא cache מיושן.

## 2. כללי דירוג ומניעת הזיות (`AB#176`)

1. **סדר דחיפות יציב (שעון ישראל `Asia/Jerusalem`):**
   - `critical` (מועד עתידי בתוך 48 שעות) → `urgent` (בתוך 7 ימים) → `overdue` (מועד שעבר, מהחדש לישן) → `upcoming` (מעל 7 ימים) → `no_due` (ללא מועד).
   - בשוויון דדליין: מטלה עם `avg_hours` גבוה יותר קודמת, ולאחר מכן לפי `id` עולה (שובר שוויון יציב).
2. **השרת הוא מקור האמת היחיד לעובדות:** `id`, `name`, `course`, `due`, `due_display`, `urgency` והסדר נקבעים תמיד בשרת. Gemini מתבקש להחזיר **אך ורק** `{ summary, reasons: [{ id, reason }] }`.
3. **חסימת הזיות:** כל `id` ש־Gemini מחזיר ואינו קיים בהקשר המאומת נזרק מיד; עובדות המטלה לעולם לא נדרסות ע"י טקסט ה־LLM.
4. **תקציב זמן קשיח:** קריאת Gemini מוגבלת ל־`ASSISTANT_LLM_TIMEOUT_SECONDS` (ברירת מחדל `1.0` שנייה), ועוברת מיד ל־`fallback` דטרמיניסטי אם הספק איטי או נכשל.

## 3. נקודות הרחבה לצוות (`#8`, `#9`, `#13`)

- `build_assignment_context(...)` ב־`backend/app/assistant_context.py` מספקת `AssistantContext` נקי ומבודד לפי `user_uid`.
- `recommend_assignments(..., generate_fn=...)` ב־`backend/app/assistant_ranking.py` מקבלת `generate_fn` בר־החלפה, כך ש־`#13` יכול לעטוף את הקריאה בשכבת עמידות, ניטור ובידוד הקשר בלי לשנות את חוזה הנתיב.

## 4. ממשק המשתמש, שאלות מהירות, איפוס שיחה וביצועים (`AB#177`, `AB#178`, `AB#185`, `AB#186`)

- **מסך העוזר (`#/assistant`):** מומש ב־`frontend/src/pages/Assistant.svelte` וב־`frontend/src/lib/assistantState.js` (מופרד מ־UI לבדיקות יחידה ב־Node).
- **שאלות מהירות (`AB#185`, `AB#198`):** מוצגים שלושה כפתורים: **"במה כדאי להתמקד השבוע?"** (ניתוב למטלות), **"אילו שיעורים יש לי היום?"** (ניתוב למערכת השעות האישית) ו-**"מתי כדאי לי ללמוד השבוע?"** (המלצת זמן לימוד, `AB#191`).
- **מענה ממוקד לסדר יום ושיעורים (`AB#198`, `AB#199`, `AB#200`, `AB#201`):**
  - ב־`backend/app/assistant_schedule.py` מזוהות כוונות של שיעורים, היום/מחר/יום בשבוע ומיקום/חדר לפי שעון ישראל (`Asia/Jerusalem`). נתיב העוזר קורא ל־`get_user_schedule(user.uid, start_date, end_date)` שב־`schedule_service.py` (AB#151), אותו שירות שמשמש את `GET /api/schedule`.
  - `answer_schedule_question(..., read_schedule=...)` מקבלת פונקציה עם שני גבולות `date`, המחזירה `ScheduleResult` מחושב. הרחבת הסדרות, החריגים והביטולים מתבצעת בשירות המשותף בלבד; העוזר שומר את עיצוב השמות, התאריכים והחדרים וסינון הקורס. פרמטר `read_snapshot` הישן הוחלף ב־`read_schedule`.
  - התשובה מוחזרת באותו נתיב עם `intent: "schedule"` ומערך `lessons` ממוין כרונולוגית (שם קורס, תאריך, `start_time`, `end_time`, `room` ו-`room_display` עם `"מיקום לא ידוע"` כשחדר חסר — בלי להמציא מידע).
  - פועל גם כשרשימת המטלות ריקה או שכל המטלות הוגשו, ללא המלצות מטלות לא רלוונטיות. כשל בגישה ל־Firestore מחזיר `503` (ולא מערכת ריקה).
  - שעות ותאריכים מבודדים ב־`<bdi dir="ltr">` לתצוגה תקינה ב־RTL ובמובייל (`390x844`).
- **שיחה חדשה וביטול בקשות (`AB#186`):** לחיצה אחת על **"שיחה חדשה"** מגדילה `sessionId`, מנקה הודעות ושגיאות ומבטלת בקשה פתוחה דרך `AbortController`. תשובה מאוחרת מבקשה מבוטלת נזרקת ואינה מוחזרת לשיחה.
- **ביצועים ועומס (`AB#178`):**
  - Cache קצר (`30s`, מוגבל ל־`2048` רשומות) עם מפתח `(user_uid, data_version, question, max_items)` — כל שינוי במטלות משנה מיד את `data_version` ולכן לא מוצג מידע מיושן.
  - הגבלת מקביליות ל־LLM (`MAX_CONCURRENT_LLM_CALLS = 16`): תחת עומס חריג בקשות עודפות מקבלות מיד את הדירוג המקומי בלי להמתין בתור.
  - בדיקת עומס של `1,000` משתמשים מקבילים (cache קר) רצה מול ספק מדומה ללא צריכת מכסת Gemini אמיתית.

## 5. המלצת זמן לימוד (`AB#191`)

`backend/app/assistant_study.py` עונה על "מתי כדאי לי ללמוד, ועל מה?". הוא מחבר את חלונות הלימוד (`study_windows`, `AB#190`) עם המטלה הראשונה בדירוג (`rank_assignments`, `AB#176`). החישוב כולו בשרת, בלי AI ובלי cache, ולכן שינוי במערכת השעות משפיע כבר על השאלה הבאה.

ב-AB#151 החיבור לאחסון הועבר לשירות המשותף: `recommend_study_time(..., read_schedule=...)` מקבלת `ScheduleResult` עם מופעים מוכנים, כמו מסלול שאלות השיעורים. אין עוד תלות ב-`expand_schedule_snapshot` של מתאם התצוגה בעוזר. `schedule_is_empty` מחושב לפי המופעים בפועל בטווח, כולל ביטולים, ו-`schedule_version` מגיע מאותה קריאה.

**מתי מופעל:** שאלה עם "ללמוד" יחד עם "מתי" או "זמן", או שאלה עם "פנוי" או "חלון". שאלה על חדר או כיתה לא נכנסת לכאן. הבדיקה הזו קודמת לזיהוי שאלות על שיעורים. התאריכים נקבעים לפי השאלה: היום, מחר, מחרתיים, יום בשבוע או השבוע הבא. בלי תאריך בשאלה: מהיום עד סוף השבוע.

**איך נבחר החלון:**
1. זמן שכבר עבר יורד, וחלון של פחות מ-30 דקות לא נחשב.
2. נבחר החלון הארוך ביותר לפני מועד ההגשה של המטלה הדחופה, והוא נגמר לכל המאוחר במועד ההגשה. למטלה שמועדה עבר או שאין לה מועד אין הגבלה כזו.
3. בין חלונות שווים נבחר המוקדם.
4. ההצעה ללימוד: עד 3 שעות ברצף, הפסקה של 10 דקות ועוד מפגש אחד לכל היותר.

**תשובה:** `intent: "study"`, המטלה ב-`recommendations` (אחת או אף אחת) והחלון ב-`study`:
```json
{
  "date": "2026-12-29", "date_display": "29.12.2026", "weekday_label": "יום שלישי",
  "start_time": "16:15", "end_time": "22:30", "minutes": 375, "duration_display": "6 שעות ו־15 דקות",
  "sessions": [
    { "start_time": "16:15", "end_time": "19:15" },
    { "start_time": "19:25", "end_time": "22:25" }
  ]
}
```

| מצב | תשובה |
| --- | --- |
| אין מטלות פתוחות | מוצג החלון בלבד. |
| אין זמן פנוי | `study: null` והודעה מפורשת. |
| אין זמן פנוי לפני ההגשה | ההודעה אומרת זאת, ומוצג החלון הארוך שנשאר. |
| אין שיעורים במערכת לתאריכים האלה | `schedule_is_empty: true`, והמסך מסביר שכל השעות נחשבו פנויות. |
| מערכת השעות לא נטענה | `503`, ולא שבוע פנוי. |

בדיקות: `backend/tests/test_assistant_study.py`.

## 6. הרצת בדיקות
```powershell
# Backend unit tests
python -m unittest backend/tests/test_assistant_recommend.py -v
# או ב-Docker:
docker compose run --rm --no-deps backend pytest -q tests/test_assistant_recommend.py

# Load test (1,000 concurrent cold-cache users in mock mode, p95 <= 1.5s)
python backend/scripts/load_test_assistant.py

# Frontend tests
node --test frontend/tests/assistantState.test.js
```
