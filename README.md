# PortLev – פורטל אקדמי חכם לסטודנטים

**PortLev** מרכז במקום אחד עבור סטודנטים במרכז האקדמי לב את הקורסים והמטלות מ־Moodle (קריאה בלבד), מערכת שעות שבועית אינטראקטיבית עם בדיקת חפיפות, ועוזר אקדמי חכם מבוסס AI לתעדוף מטלות ומענה על סדר היום.  
פרויקט גמר בקורס הנדסת תוכנה, תשפ"ז (בהנחיית דן סיזל).

| קישור | מה יש שם |
| --- | --- |
| [Azure Boards](https://dev.azure.com/ishteinb/PortLev/_boards) | Epics, Features, User Stories, Tasks (ספרינטים 1–3) |
| [Wiki](https://dev.azure.com/ishteinb/PortLev/_wiki/wikis/PortLev.wiki) | דף הבית, ייזום, אפיון ותרחישים, DoD, תפקידים, Planning, UML, Daily, Review ומסקנות |
| [Dashboards](https://dev.azure.com/ishteinb/PortLev/_dashboards) | Overview ו־Sprints (כולל Burndown וגרפים לפי ספרינט) |
| [חוזי מערכת (`docs/`)](docs/) | [firestore-schema.md](docs/firestore-schema.md) · [schedule-api.md](docs/schedule-api.md) · [ai-infrastructure.md](docs/ai-infrastructure.md) · [ai-runbook.md](docs/ai-runbook.md) · [assistant-api.md](docs/assistant-api.md) · [study-windows.md](docs/study-windows.md) · [personal-schedule.md](docs/personal-schedule.md) |

---

## יכולות מרכזיות במערכת

1. **הזדהות וניהול משתמשים (`#92–#95`):** הרשמה עם אימות שדות ומניעת כפילויות, כניסה עם Firebase Auth, חסימת דפים פנימיים בשרת ובלקוח, והתנתקות מאובטחת המבטלת את כלל הטוקנים בשרת (מותאם למחשבי קמפוס משותפים).
2. **סנכרון Moodle מאובטח (`#65`, `#66`, `#69`, `#71`, `#72`, `#74`, `#75`, `#144`, `#230`):** אימות טוקן בצד השרת בלבד, זיהוי אוטומטי של קורסי הסמסטר הפעיל, ייבוא מטלות וסטטוס הגשה, רענון ידני ואוטומטי, הסתרת מטלות אישית וניתוק חשבון.
3. **לוח בקרה ומטלות (`#30–#32`, `#34–#36`, `#40`):** מוני מטלות בזמן אמת (פתוחות, דחופות, הוגשו), הדגשת דחיפות, חיפוש, סינון ומיון מתקדמים, ועריכה אישית של פרטי מטלה עם איפוס למודל.
4. **מערכת שעות שבועית אינטראקטיבית (`#79`, `#80`, `#82–#89`):** לוח שבועי בשעון ישראל (`Asia/Jerusalem`), ציר שעות דינמי, הוספה/עריכה/מחיקה של שיעורים, חריגים למופעים ובדיקת חפיפות אטומית ב־Firestore (`409 Conflict`).
5. **העוזר האקדמי החכם (`#273`, `#5`, `#7`, `#8`, `#9`, `#10`):** תשתית AI משותפת בשרת (`Google Gemini 3.5 Flash Lite` + מצב `mock`), תעדוף מטלות דטרמיניסטי ללא הזיות (השרת הוא מקור האמת לעובדות ולתאריכים), מענה ממוקד לשאלות שיעורים וסדר יום לפי המערכת האישית העדכנית, המלצה מתי ללמוד לפי הזמן הפנוי הארוך והמטלה הדחופה (08:00–22:30, שישי עד 13:00, 15 דקות התארגנות אחרי שיעור), שאלות מהירות, ואיפוס שיחה עם `AbortController`.

---

## סטאק טכנולוגי

| שכבה | טכנולוגיה |
| --- | --- |
| Frontend | Svelte 5 + Vite, בעברית מלאה (RTL) ורספונסיבי למובייל |
| Backend | Python 3.12 + FastAPI (`uvicorn`) |
| מסד נתונים והזדהות | Firebase: Cloud Firestore + Firebase Authentication (Admin SDK בשרת בלבד) |
| AI | Google Gemini REST API (`gemini-3.5-flash-lite`) + מצב `mock` לפיתוח ובדיקות |
| אינטגרציה חיצונית | Moodle Web Services API (`moodle.jct.ac.il`, קריאה בלבד) |
| הרצה | Docker Compose: מיכל `frontend` ומיכל `backend` |

---

## הוראות הרצה (Docker Compose)

**דרישות מקדימות:** Docker Desktop, Git.

```bash
git clone https://github.com/i-sh-sh/PortLev.git
cd PortLev
cp .env.example .env
mkdir secrets
```

1. **מילוי `.env` (לעולם לא נכנס ל־Git):**
   - מלאו את ערכי Firebase (`FIREBASE_PROJECT_ID`, `VITE_FIREBASE_*`).
   - הגדירו את שירות ה־AI:
     - לעבודה מיידית ללא מפתח: השאירו `AI_PROVIDER=mock`.
     - לעבודה מול Gemini חי: הגדירו `AI_PROVIDER=gemini` ו־`AI_API_KEY=<מפתח מ-Google AI Studio>`.
2. **קובץ מפתח שרת Firebase:** הניחו את `firebase-service-account.json` תחת `secrets/firebase-service-account.json`.
3. **הפעלת המערכת:**

```bash
docker compose up -d --build
```

- **האפליקציה (Frontend):** http://localhost:5173 (התחברות או הרשמה לחשבון חדש דרך `#/register`).
- **תיעוד API אינטראקטיבי (Swagger):** http://localhost:8000/docs
- **בדיקת תקינות שרת:** http://localhost:8000/api/health
- **עצירה:** `docker compose down`

### אבטחת מסד הנתונים (`firestore.rules`)
כל הגישה ל־Cloud Firestore ב־PortLev מתבצעת אך ורק מהשרת (`backend`) באמצעות Firebase Admin SDK לאחר אימות `Firebase ID Token`. הקובץ [firestore.rules](firestore.rules) חוסם כל קריאה וכתיבה ישירה מהדפדפן — יש לפרוס אותו ב־Firebase Console תחת **Firestore Database → Rules**.

---

## הרצת בדיקות אוטומטיות

מתוך שורש הפרויקט (כאשר `docker compose up -d` רץ):

```bash
# בדיקות יחידה ואינטגרציה ב-Backend (pytest)
docker compose exec -T backend pytest -q

# מדידת חישוב חלונות הלימוד (יעד: פחות מ-200ms)
docker compose exec -T backend pytest -s -k dense tests/test_study_windows.py tests/test_assistant_study.py

# בדיקות יחידה ב-Frontend (Node test runner)
docker compose exec -T frontend sh -c "node --test tests/*.test.js"

# בדיקת בניית Production ל-Frontend (Vite)
docker compose exec -T frontend npm run build

# בדיקות מערכת ואינטגרציה מקצה לקצה — 10 קבצי Playwright (שלב ה', TC01–TC10)
docker compose --profile e2e run --rm --build e2e

# הרצת בדיקת E2E בודדת (לדוגמה TC06)
docker compose --profile e2e run --rm e2e node run_all_tests.mjs tests/tc06_schedule_crud.spec.js

# בדיקת עומס של 1,000 משתמשים מקבילים לעוזר האקדמי (במצב mock, יעד p95 <= 1.5s)
docker compose exec -T backend python scripts/load_test_assistant.py

# בדיקת עשן ל-AI (טקסט + תמונה, ב-mock או מול Gemini לפי .env)
docker compose exec -T backend python scripts/verify_ai_live.py

# האם 500 שאלות בדקה לעוזר מאטות את שאר המסכים (AI מדומה, כדקה)
docker compose exec -T backend python scripts/load_test_server.py

# בדיקת זמינות של העוזר והמספרים שלו (פנייה אמיתית אחת ל-AI)
docker compose exec -T backend python scripts/check_assistant.py
```

> **הערה על בדיקות E2E (`e2e/`):** שירות ה־`e2e` ב־`docker-compose.yml` מבוסס על `mcr.microsoft.com/playwright`, מתחבר למערכת החיה (`frontend` + `backend` + Firebase), מריץ את כל 10 קבצי הבדיקה דרך תכנית ההרצה `e2e/run_all_tests.mjs`, ומנקה אוטומטית את כל חשבונות הבדיקה החד-פעמיים מ־Firebase Auth ומ־Firestore בסיום הריצה. דוחות ההרצה נשמרים תחת `e2e/test-results/` ו־`e2e/playwright-report/`.

---

## מבנה הפרויקט

```text
PortLev/
├── backend/
│   ├── app/
│   │   ├── main.py                  # נקודת כניסה וחיבור routers מוגני התחברות
│   │   ├── config.py                # קריאת משתני סביבה (.env)
│   │   ├── firebase.py              # אימות Firebase ID Token וחיבור Firestore
│   │   ├── moodle_client.py         # לקוח Moodle API (ללא חשיפת טוקן)
│   │   ├── moodle_import.py         # ייבוא קורסים, מטלות וסטטוס הגשה
│   │   ├── moodle_token_store.py    # שמירה/מחיקה של חיבור Moodle למשתמש
│   │   ├── schedule_models.py       # מודלים ואימותים למערכת השעות
│   │   ├── schedule_store.py        # אחסון סדרות וחריגים ב-Firestore
│   │   ├── schedule_service.py      # שליפה משותפת למערכת השבועית ולעוזר (AB#151)
│   │   ├── schedule_conflicts.py    # מנוע זיהוי חפיפות שיעורים
│   │   ├── schedule_cleanup.py      # ניקוי שיעורים שנמחקו
│   │   ├── study_windows.py         # חישוב חלונות לימוד פנויים בין שיעורים
│   │   ├── assistant_study.py       # המלצת זמן לימוד למטלה הדחופה (AB#191)
│   │   ├── ai_client.py             # לקוח AI משותף (Gemini 3.5 Flash Lite + mock)
│   │   ├── ai_fallback.py           # תשובת גיבוי כשה-AI איטי או נופל
│   │   ├── ai_monitoring.py         # ספירת תשובות העוזר והתראה מתחת ל-99.9%
│   │   ├── assistant_context.py     # חוזה DTO ובניית הקשר מבודד ללא סודות
│   │   ├── assistant_ranking.py     # דירוג דטרמיניסטי, חסימת הזיות ו-cache
│   │   ├── assistant_schedule.py    # ניתוב שאלות שיעורים וסדר יום בשעון ישראל
│   │   └── routers/                 # auth, moodle, moodle_preferences, moodle_overrides, schedule, assistant, dashboard, monitoring
│   ├── scripts/                     # verify_ai_live.py, check_assistant.py, load_test_assistant.py, load_test_server.py
│   └── tests/                       # חבילת בדיקות pytest
├── frontend/
│   ├── src/
│   │   ├── App.svelte               # ניתוב hash וחסימת דפים פנימיים
│   │   ├── components/              # Shell, MoodleAssignments, AssignmentEditor, LessonEditor, Icon
│   │   ├── lib/                     # api, firebase, session, moodle*, assignment*, schedule*, assistant*
│   │   └── pages/                   # Login, Register, MoodleWelcome, MoodleConnect, Dashboard, Schedule, Assistant
│   └── tests/                       # בדיקות יחידה ב-node --test
├── e2e/
│   ├── Dockerfile                   # סביבת הרצת Playwright ב-Docker Compose (profile: e2e)
│   ├── run_all_tests.mjs            # תכנית הרצה ראשית המריצה את כל 10 הבדיקות ומפיקה דוח
│   ├── helpers/                     # firebaseAdmin.js (זריעה וניקוי), testData.js
│   └── tests/                       # 10 קבצי בדיקות מערכת ואינטגרציה (tc01..tc10, AB#274–AB#283)
├── docs/                            # חוזי API, סכמת Firestore ותיעוד תשתיות
├── firestore.rules                  # חסימת גישת לקוח ישירה ל-Firestore
├── CHANGELOG.md                     # יומן גרסאות לפי Semantic Versioning
├── CONTRIBUTING.md                  # כללי עבודה: ענפים, AB#, PR
└── docker-compose.yml
```

---

## צוות ורוטציית תפקידים

| חבר צוות | תפקידים בספרינטים | תחומים עיקריים |
| --- | --- | --- |
| **ישראל שטיינברג** | ראש צוות · SM (S1, S2) · PO (S3) | תשתית, הרשמה (`#92`, `#94`), מוני לוח הבקרה (`#30`), תשתית AI (`#273`) והעוזר האקדמי (`#5`, `#7`, `#10`) |
| **אוראל שמואלי** | PO (S1) · SM (S3) | חיבור Moodle, העדפות הסתרה (`#65`, `#66`, `#144`, `#230`), ארכיטקטורת ואחסון מערכת השעות (`#149`, `#150`, `#103`) |
| **עמית סיסאי** | PO (S2) | Firebase, כניסה והתנתקות (`#93`, `#95`), רענון ודחיפות מטלות (`#31`, `#32`, `#74`, `#75`), חלונות למידה (`#190`) |
| **יהונתן סעדון** | מפתח | ייבוא וסינון מטלות (`#34–#36`, `#69`, `#71`, `#72`), עריכת מטלות (`#40`), הוספה/עריכה/מחיקה וחפיפות במערכת (`#82–#89`) |

## כללי עבודה

אין עבודה בלי משימה ב־Azure Boards, ענף `feature/<id>-...` מ־`main`, קישור `AB#<id>` בכל commit ו־`Fixes AB#<id>` בכל PR, ומיזוג לאחר Code Review ובדיקות ירוקות. הפירוט המלא נמצא ב־[CONTRIBUTING.md](CONTRIBUTING.md).
