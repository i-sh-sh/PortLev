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

## 4. הרצת בדיקות
```powershell
docker compose run --rm --no-deps backend pytest -q tests/test_assistant_recommend.py
```
או מקומית מתוך `backend/`:
```powershell
python -m unittest tests/test_assistant_recommend.py -v
```
