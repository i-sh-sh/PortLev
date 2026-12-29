# תשתית AI משותפת ב־PortLev (`AB#273`)

מסמך זה מתאר את בחירת ספק ומודל ה־AI, הגדרות הסביבה ואבטחת המפתחות, ואת ממשק השרת המשותף (`backend/app/ai_client.py`) שבו משתמשים כל רכיבי ה־AI בפרויקט (`#5`, `#6`, `#7`, `#8`, `#9`, `#10`, `#11`, `#13`).

## 1. בחירת ספק ומודל והנימוקים

- **ספק:** Google Gemini Developer API (`https://generativelanguage.googleapis.com/v1beta`)
- **מודל ברירת מחדל (טקסט + תמונה/PDF):** `gemini-3.5-flash-lite`

**נימוקים:**
1. **מולטימודאליות מובנית במודל אחד:** תומך גם בשיחות טקסט בעברית (העוזר האקדמי `#5–#10`) וגם בפענוח צילומי מסך וקובצי PDF של מערכת שעות (`#11`) בלי להחזיק שני ספקים נפרדים. עדיין קיים `AI_VISION_MODEL` נפרד ב־`.env` אם יידרש להחליף מודל לתמונות בעתיד.
2. **תמיכה רשמית ב־Structured JSON:** דרך `responseMimeType: "application/json"` ו־`responseSchema`, כך שהשרת מקבל מבנה JSON צפוי ללא ניחושים.
3. **זמינות ומהירות פיתוח:** חינמי לפיתוח דרך Google AI Studio, זמן תגובה מהיר ואיכות גבוהה בעברית.
4. **אפס תלויות `pip` נוספות:** הקריאות מבוצעות ב־`urllib.request` מהספרייה הסטנדרטית של Python (בדומה ל־`moodle_client.py`), כך שלא נדרשת התקנת SDK כבד או בניית תמונת Docker מחדש אצל חברי הצוות.

## 2. משתני סביבה ואבטחת מפתחות

כל ההגדרות נשמרות ב־`.env` המקומי בלבד (לעולם לא ב־Git, לא ב־Frontend ולא בלוגים). ראו `.env.example`:

| משתנה | ברירת מחדל | הסבר |
| --- | --- | --- |
| `AI_PROVIDER` | `gemini` (ב־`.env.example`: `mock`) | `mock` לפיתוח/בדיקות ללא מפתח, או `gemini` מול API אמיתי. |
| `AI_API_KEY` | ריק | מפתח ה־API מ־Google AI Studio (תומך גם בשם החלופי `GEMINI_API_KEY`). |
| `AI_MODEL` | `gemini-3.5-flash-lite` | מודל ברירת מחדל לבקשות טקסט. |
| `AI_VISION_MODEL` | כמו `AI_MODEL` | מודל לבקשות עם קבצים מצורפים (תמונה / PDF). |
| `AI_BASE_URL` | `https://generativelanguage.googleapis.com/v1beta` | כתובת שירות ה־AI (חייבת להתחיל ב־`https://`). |
| `AI_TIMEOUT_SECONDS` | `20` | זמן המתנה מרבי בשניות לקריאה בודדת. |
| `ASSISTANT_LLM_TIMEOUT_SECONDS` | `3` | זמן ההמתנה של העוזר האקדמי. אחריו הוא עונה בלי AI (`AB#214`). |

**כללי אבטחה המיושמים ב־`ai_client.py`:**
- המפתח נשלח **רק** בכותרת `x-goog-api-key` ולעולם לא ב־URL.
- הפניות HTTP נחסמות (`NoRedirect`) כדי שהכותרת לא תועבר ליעד אחר.
- `AISettings.__repr__` ממסך את המפתח (`***`).
- שגיאות ספק/רשת מתורגמות ל־`AIClientError(status_code, message, retryable=...)` עם הודעות עברית קבועות, בלי לחשוף מפתחות או גוף שגיאה גולמי.

## 3. איך מחברים רכיב חדש לשירות (חוזה שימוש לצוות)

### א. קריאת טקסט (`#5`, `#7`, `#10`)
```python
from app.ai_client import AIClientError, generate_text

try:
    reply = generate_text(
        "מה המטלה הכי דחופה שלי השבוע?",
        system_instruction="אתה עוזר אקדמי לסטודנטים במרכז האקדמי לב. ענה בקצרה בעברית.",
    )
    answer_text = reply.text
except AIClientError as exc:
    # exc.status_code (400/422/429/502/503/504), str(exc) היא הודעה בטוחה ללקוח
    raise
```

### ב. קריאת תמונה / PDF עם JSON מובנה (`#11` פענוח מערכת שעות)

דוגמת הסכמה משתמשת בשמות ובסוגי השדות מתוך `docs/schedule-api.md` (AB#149), שהוא המפרט הקובע של מערכת השעות. זו טיוטת פענוח, ולא מסמך שמירה: `weekday` הוא מספר (0 = ראשון, 6 = שבת) לפני המרתו לתאריך הראשון של הסדרה. ערך שאינו מזוהה בוודאות יכול להיות `null`. שירות הייבוא אחראי לתיקוף הערכים, יצירת אזהרות והשלמת מבנה תשובת ה-API; אין לשמור ישירות את פלט המודל.

```python
from app.ai_client import AIAttachment, generate_json

SCHEDULE_SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "lessons": {
            "type": "ARRAY",
            "items": {
                "type": "OBJECT",
                "properties": {
                    "course_name": {"type": "STRING", "nullable": True},
                    "weekday": {"type": "INTEGER", "minimum": 0, "maximum": 6, "nullable": True},
                    "start_time": {"type": "STRING", "nullable": True},
                    "end_time": {"type": "STRING", "nullable": True},
                    "room": {"type": "STRING", "nullable": True},
                    "color": {"type": "STRING", "nullable": True},
                },
                "required": ["course_name", "weekday", "start_time", "end_time", "room", "color"],
            },
        }
    },
    "required": ["lessons"],
}

res = generate_json(
    "חלץ את כל השיעורים מהתמונה לפי הסכמה. יום ראשון הוא 0 ושבת 6. "
    "השעות בפורמט HH:mm. החזר null עבור מידע שאינו ידוע; אל תנחש.",
    SCHEDULE_SCHEMA,
    attachments=[AIAttachment(mime_type="image/png", data=image_bytes)],
)
lessons = res.data["lessons"]
```

סוגי הקבצים הנתמכים ב־`AIAttachment`: `image/png`, `image/jpeg`, `image/webp`, `application/pdf` (עד `10MB`).

זו רשימת היכולות של שכבת ה-AI הכללית. נתיב הייבוא הציבורי של מערכת השעות לפי AB#149 מקבל PNG, JPEG ו-PDF בלבד, ובודק גם את חתימת הקובץ והתוכן לפני העברתו ל-`AIAttachment`. מגבלת גודל בנתיב הייבוא ניתנת להגדרה אך לא יכולה לחרוג מהמגבלה של שכבת ה-AI. תמיכת WebP בשכבת ה-AI אינה התחייבות לתמיכה בנתיב הייבוא. יעד חמש השניות של פענוח מערכת שעות הוא יעד נפרד למדידה, ולא מובטח על ידי ברירת המחדל של 20 שניות לשירות ה-AI.

### ג. עבודה במקביל עם `mock` ללא מפתח
- הגדירו ב־`.env` את `AI_PROVIDER=mock` (אין צורך ב־`AI_API_KEY`).
- בקריאות `generate_json(...)` המערכת מסנתזת אוטומטית JSON תקין לפי ה־`response_schema` שנשלח, או מחזירה `mock_response` מותאם בבדיקות יחידה.
- פלט `mock` כללי מדמה את מבנה התשובה, אך אינו מבטיח שמות קורסים, שעות או תאריכים תקינים מבחינה עסקית; לבדיקות הייבוא יש להשתמש ב-`mock_response` מתאים ולבצע תיקוף בצד השרת.

### ד. גיבוי כשה-AI איטי או נופל (`AB#214`)
רכיב שיש לו תשובה מקומית קורא ל-AI דרך `ask_ai` ב־`backend/app/ai_fallback.py`, במקום ישירות. כשהיא מחזירה `None`, משתמשים בתשובה המקומית. הפירוט ב־`docs/assistant-api.md`, סעיף 2. אין להשתמש בזה כדי לאשר תוכן שלא נבדק או לשמור פענוח לא תקין.

## 4. בדיקות

### בדיקות אוטומטיות (ללא רשת וללא מפתח)
```powershell
docker compose run --rm --no-deps backend pytest -q tests/test_ai_client.py
```
או מקומית מתוך `backend/`:
```powershell
python -m unittest tests/test_ai_client.py -v
```

### בדיקת עשן חיה לטקסט ולתמונה
לאחר הגדרת `AI_PROVIDER=gemini` ו־`AI_API_KEY` ב־`.env` המקומי (או ב־`mock` ללא מפתח):
```powershell
python backend/scripts/verify_ai_live.py
```
