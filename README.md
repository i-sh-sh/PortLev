# PortLev – פורטל אקדמי חכם לסטודנטים

PortLev מאחד במקום אחד את הקורסים והמטלות מ-Moodle, את מערכת השעות, שיתוף מטלות קהילתי ועוזר אקדמי מבוסס AI.
פרויקט גמר בקורס הנדסת תוכנה, תשפ"ז.

| קישור | מה יש שם |
| --- | --- |
| [Azure Boards](https://dev.azure.com/ishteinb/PortLev/_boards) | Epics, Features, User Stories, Tasks |
| [Wiki](https://dev.azure.com/ishteinb/PortLev/_wiki/wikis/PortLev.wiki) | ייזום, DoD, תפקידים, תוכנית ספרינט, UML, דיילי ומסקנות |
| [Dashboards](https://dev.azure.com/ishteinb/PortLev/_dashboards) | Overview ו-Sprints |
| [חוזה API — מערכת השעות](docs/schedule-api.md) | ספרינט 3, AB#149: ממשקי מערכת השעות וצורת השליפה לעוזר האקדמי |

## סטאק

| שכבה | טכנולוגיה |
| --- | --- |
| Frontend | Svelte 5 + Vite, בעברית ו-RTL |
| Backend | Python 3.12 + FastAPI |
| מסד נתונים והזדהות | Firebase: Firestore + Firebase Auth |
| הרצה | Docker Compose: מיכל `frontend` ומיכל `backend` |
| מערכות חיצוניות | Moodle API (קריאה בלבד), LLM (ספרינט 3) |

## הרצה

דרישות: Docker Desktop, Git, ועורך כמו VS Code.

```bash
git clone https://github.com/i-sh-sh/PortLev.git
cd PortLev
cp .env.example .env             # ממלאים את הערכים שעמית שולח בפרטי
mkdir secrets                    # שמים כאן את firebase-service-account.json
docker compose up --build
```

- Frontend: http://localhost:5173. נפתח מסך הכניסה. אחרי התחברות, בתחתית סרגל הצד מופיע "שרת: מחובר" כשהכל עובד.
- Backend: http://localhost:8000/api/health, ותיעוד ה-API ב-http://localhost:8000/docs
- בדיקות backend: `docker compose exec backend pytest`

### משתמש בדיקה

עד שההרשמה (#92) מוכנה, אפשר להתחבר עם משתמש הבדיקה שקיים ב-Firebase Auth:

| שדה | ערך |
| --- | --- |
| דוא"ל | `test-login@portlev.test` |
| סיסמה | `onqMhks6Co0jTDho` |
| uid | `byfyRHrU0oWZu9IMADHWD8Ck8Xl2` |
| שם תצוגה | משתמש בדיקה |

- המשתמש מיועד לבדיקות בלבד. אין לו פרופיל ב-Firestore (`hasProfile: false`) ואין לו נתונים אישיים.
- **הריפו ציבורי**, ולכן כל מי שרואה את הקובץ הזה יכול להתחבר עם המשתמש הזה. לא שומרים תחתיו מידע אמיתי, ומוחקים אותו לפני שהמערכת עולה לאוויר.

## מבנה הפרויקט ובעלות

כל אחד כותב בקבצים של התחום שלו. הקבצים המשותפים (`main.py`, `App.svelte`, `api.js`) משתנים רק בתיאום.

```text
PortLev/
├── backend/
│   ├── app/
│   │   ├── main.py            # משותף: יצירת האפליקציה וחיבור ה-routers
│   │   ├── config.py          # משותף: משתני סביבה
│   │   ├── firebase.py        # עמית
│   │   └── routers/
│   │       ├── auth.py        # ישראל (הרשמה) + עמית (כניסה/התנתקות)
│   │       ├── moodle.py      # אוראל + יהונתן
│   │       └── dashboard.py   # ישראל + עמית
│   └── tests/                 # בדיקות pytest, כל אחד לתחום שלו
├── frontend/
│   └── src/
│       ├── App.svelte         # משותף: ניתוב והפניה למסך הכניסה
│       ├── components/        # משותף: מסגרת הכניסה/הרשמה, סרגל הצד, אייקונים
│       ├── lib/api.js         # משותף: קריאות ל-backend (עם טוקן ההתחברות)
│       ├── lib/firebase.js    # עמית
│       ├── lib/session.svelte.js  # עמית: מי מחובר, כניסה והתנתקות
│       └── pages/
│           ├── Register.svelte       # ישראל
│           ├── Login.svelte          # עמית
│           ├── MoodleConnect.svelte  # אוראל + יהונתן
│           └── Dashboard.svelte      # ישראל + עמית
├── docs/firestore-schema.md   # החוזה של מבנה הנתונים
├── CONTRIBUTING.md            # כללי עבודה: ענפים, AB#, PR
└── docker-compose.yml
```

## צוות ותפקידים (Sprint 1)

| חבר צוות | תפקיד בתהליך | תחום בקוד |
| --- | --- | --- |
| ישראל שטיינברג | ראש צוות, Scrum Master | הרשמה (#92, #94), מונים בלוח הבקרה (#30), שלד התשתית |
| עמית סיסאי | | הקמת Firebase, כניסה והתנתקות (#93, #95), דחיפות ופרטי מטלה (#31, #32) |
| אוראל שמואלי | Product Owner | סנכרון Moodle (#65, #66, #69, #71, #72, #76) |
| יהונתן סעדון | | סנכרון Moodle, יחד עם אוראל |

## Sprint 1: 29.11.2026 עד 06.12.2026

**מטרה:** זרימה אחת שעובדת מקצה לקצה: הרשמה ← כניסה ← חיבור טוקן Moodle ← ייבוא מטלות ← הצגה בלוח הבקרה.

| מתי | מה | מי |
| --- | --- | --- |
| חמישי 3.12 | הקמת Firebase (Auth + Firestore), שליחת המפתחות לכולם | עמית |
| חמישי 3.12 | שלד שרץ ב-docker compose, הגנה על main | ישראל |
| שישי 4.12, עד 12:00 | מבנה `assignments` ב-`docs/firestore-schema.md` | אוראל + יהונתן |
| שישי 4.12, עד 14:00 | ניהול משתמשים | ישראל, עמית |
| שישי 4.12, עד 14:00 | סנכרון Moodle | אוראל + יהונתן |
| שבת 5.12 | **לא עובדים** | |
| ראשון 6.12 | המשך פיתוח, ולוח בקרה אחרי שהמבנה מוכן | כולם |
| ראשון 6.12, ערב | Review, Retro, "מסקנות הספרינט" ו-Release `v0.1` | כולם |

לא עובדים בשבת, וביום שישי מסיימים עד 14:00. Daily Scrum מתקיים בימים חמישי, שישי וראשון.

**הועבר ל-Sprint 2 (7.12 עד 13.12):** רענון ידני #74, סנכרון תקופתי #75, ניתוק חשבון #144, הסתרת מטלות #230.
**Sprint 2 (תכנון):** סינון וחיפוש, דיווח שעות, מערכת שעות, שיתוף מטלות קהילתי.
**Sprint 3 (תכנון):** העוזר האקדמי מבוסס AI.

## תיעוד שוטף בוויקי

| דף | מי מתעד | מתי |
| --- | --- | --- |
| Daily Scrum | Scrum Master | כל יום |
| Sprint Planning (מטרה ו-Backlog) | Product Owner | תחילת ספרינט |
| UML sprint planning (Use Case + Activity) | כל אחד לסיפורים שלו | תחילת ספרינט |
| Sprint Review | Product Owner | סוף ספרינט |
| מסקנות הספרינט (Retrospective) | Scrum Master | סוף ספרינט |

## כללי עבודה

בקצרה: אין עבודה בלי משימה, ענף `feature/<id>-...` לכל משימה, `AB#<id>` בכל commit ו-`Fixes AB#<id>` בכל PR.
הפירוט המלא נמצא ב-[CONTRIBUTING.md](CONTRIBUTING.md).
