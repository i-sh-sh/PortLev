# מדריך תקלות ועמידות של שירותי ה-AI (סיפור `#13`, `AB#216`)

המסמך מסביר מה עושים כשהעוזר לא עונה, מה ממשיך לעבוד בזמן תקלה, ואיך נבדקו הבידוד והגיבוי. המימוש מתואר ב-[assistant-api.md](assistant-api.md) (בידוד וגיבוי) וב-[ai-infrastructure.md](ai-infrastructure.md), סעיף 5 (ניטור, עומס ויעד זמינות).

## 1. מה עובד גם כשה-AI לא זמין

| שאלה לעוזר | בזמן תקלה |
| --- | --- |
| "מה דחוף?" | דירוג מלא של המטלות, עם התווית "תשובת גיבוי, ללא AI" |
| שיעורים וזמן לימוד | כרגיל. התשובות האלה לא משתמשות ב-AI |
| שאלה חופשית | הודעה קבועה עם שאלות שאפשר לשאול, והתווית "תשובת גיבוי, ללא AI" |

שאר המסכים לא תלויים ב-AI.

## 2. בדיקה ראשונה

```bash
# לוח המדדים, ובדיקה אם ה-AI עונה עכשיו
docker compose exec -T backend python scripts/check_assistant.py

# הודעות התקלה האחרונות. הלוג לא כולל שאלות, שמות או מפתחות
docker compose logs --since 30m backend | grep -E "AI call|ALERT"
```

ב-PowerShell מחליפים את `grep -E` ב-`Select-String`.

- **המספרים בלוח מצטברים** מאז שהשרת עלה. מריצים את הבדיקה פעמיים ורואים איזה מספר עלה.
- **אם `paused` עלה**, השרת לא פנה ל-AI בכלל. מחכים 30 שניות ומריצים שוב.

## 3. זיהוי ותיקון

משווים את השורה `AI calls` בלוח להודעה בלוג. `paused` מופיע רק בתקלה זמנית, אחרי 3 כשלים ברצף. אם אין סטודנטים ששואלים, מריצים את הבדיקה 4 פעמים לפני שקובעים שהוא לא מופיע.

| בלוח | בלוג | הסיבה | מה עושים |
| --- | --- | --- | --- |
| `timeout`, `paused` | `TimeoutError` או `504` | ה-AI איטי מ-3 שניות | לחכות. אם זה חוזר, למדוד את הזמן ולשקול `ASSISTANT_LLM_TIMEOUT_SECONDS` |
| `error`, `paused` | `429` | נגמרה המכסה או שיש יותר מדי פניות | לבדוק את המכסה ב-Google AI Studio |
| `error`, `paused` | `502` | הספק נפל, אין רשת, או שם שרת שגוי ב-`AI_BASE_URL` | לבדוק את הרשת, את `AI_BASE_URL` ואת מצב השירות של Google, ולחכות |
| `error`, בלי `paused` | `503` | המפתח חסר או חסום | לתקן את `AI_API_KEY` |
| `error`, בלי `paused` | `400` | הספק דחה את הבקשה, לרוב בגלל מפתח שגוי | לבדוק קודם את `AI_API_KEY`, ואז את שאר ההגדרות |
| `error`, בלי `paused` | `UnicodeEncodeError` או `ValueError` | תו נסתר במפתח, למשל מהעתקה מטקסט בעברית | להעתיק את המפתח מחדש |
| `error`, בלי `paused` | `502` | שם מודל או נתיב שגוי, תעודת אבטחה לא מוכרת (סינון רשת), או תשובה ריקה | לבדוק את `AI_MODEL` ואת `AI_BASE_URL`, ולהריץ את הבדיקה הישירה שמתחת לטבלה |
| `error` | `AI call was not sent` | ערך לא תקין ב-`.env` | לתקן את ההגדרה לפי [ai-infrastructure.md](ai-infrastructure.md) |
| `busy` | אין | כל 16 המקומות תפוסים | עומס רגעי. אם זה נמשך, לבדוק אם ה-AI איטי |
| `answered`, אבל יש תשובות גיבוי | אין | `AI_PROVIDER=mock`, או תשובה שאי אפשר להשתמש בה | להגדיר `AI_PROVIDER=gemini` ומפתח |
| אין לוח: `the server did not answer` | שגיאת Python | המיכל רץ, אבל השרת שבתוכו קרס או עדיין עולה | `docker compose logs --tail 50 backend`, לתקן את השגיאה, ואז `docker compose restart backend` |
| אין לוח: `service "backend" is not running` | אין | המיכל כבוי | `docker compose up -d` |

בדיקה ישירה של הספק, בלי העוזר:

```bash
docker compose exec -T backend python scripts/verify_ai_live.py
```

**אחרי שינוי ב-`.env`** מריצים `docker compose up -d`. הפקודה `docker compose restart` לא קוראת את הקובץ מחדש.

המפתח נשמר רק ב-`.env`. אין להדביק אותו בלוג, בצ'אט או ב-PR.

## 4. התאוששות

| מצב | מה קורה |
| --- | --- |
| תקלה זמנית נגמרה | אחרי 30 שניות בקשה אחת בודקת את ה-AI. אם הוא ענה, כולם חוזרים אליו. אין צורך להפעיל מחדש |
| הבדיקה נכשלה | עוד 30 שניות של תשובות גיבוי, ואז בדיקה נוספת |
| תשובה שהגיעה אחרי 3 שניות | נזרקת, ולא מוצגת לאף סטודנט |
| תשובות גיבוי מזמן התקלה | לא נשמרות ב-cache, ולכן לא מופיעות אחרי שה-AI חזר |
| השרת הופעל מחדש | ההפסקה והמדדים מתאפסים |

אחרי התיקון מחכים 30 שניות ומריצים שוב את `check_assistant.py`. השורה `OK: the assistant answers` מאשרת שה-AI עונה.

## 5. יעד זמינות

היעד הוא 99.9% תשובות זמינות בחודש. הגדרת החישוב, ההתראה והמגבלות נמצאות ב-[ai-infrastructure.md](ai-infrastructure.md), סעיף 5. המדדים נשמרים בזיכרון ומתאפסים בהפעלה מחדש, ולכן הם אינם הוכחה לעמידה ביעד בחודש שלם.

## 6. דוח עומס

נמדד ב-30.12.2026 ב-Docker, במחשב עם Intel i7-13650HX ו-32GB זיכרון. ה-AI, ההתחברות ומסד הנתונים מדומים.

| בדיקה | תוצאה | יעד |
| --- | --- | --- |
| 500 שאלות בדקה, AI של 2.5 שניות: התשובה האיטית ביותר של העוזר | 2.57 שניות | 3.5 שניות |
| אותה בדיקה: התשובה האיטית ביותר של שאר המסכים | 0.07 שניות | שנייה אחת |
| 1,000 משתמשים, 64 במקביל, במצב `mock`: זמן p95 | עד 13ms | 1.5 שניות |

- ב-500 שאלות בדקה 160 שאלות נענו בידי ה-AI, ו-340 קיבלו מיד הודעת גיבוי. אלה שאלות חופשיות, ולכן ה-340 נספרות כלא זמינות. **בעומס כזה, עם AI איטי, העוזר לא עומד ביעד של 99.9%.**
- "שאר המסכים" הם מערכת השעות ו-`/api/health`.
- בבדיקה של 1,000 משתמשים כמעט כל הבקשות קיבלו מיד תשובת גיבוי, ולכן זה אינו זמן התגובה של ה-AI.

```bash
docker compose exec -T backend python scripts/load_test_server.py
docker compose exec -T backend python scripts/load_test_assistant.py
```

## 7. תרחישי QA

| תרחיש | תוצאה צפויה | בדיקה |
| --- | --- | --- |
| שני סטודנטים לאורך תקלה והתאוששות | כל אחד מקבל רק את הנתונים שלו, והמדדים נכונים | `test_two_students_through_an_outage_and_the_recovery` |
| AI תקוע אצל סטודנט אחד | גיבוי אחרי 3 שניות, סטודנט אחר לא מחכה, והתשובה המאוחרת לא מגיעה לאיש | `test_after_three_seconds_the_answer_is_local_and_a_late_reply_reaches_nobody` |
| מזהה של סטודנט אחר בגוף, בכתובת או בכותרת | אין השפעה | `test_each_prompt_and_answer_hold_only_the_callers_data`, `test_the_schedule_is_read_for_the_logged_in_user` |
| בקשות זהות של שני סטודנטים | cache נפרד | `test_identical_requests_of_two_users_do_not_share_the_cache` |
| ניתוק, `429`, `5xx` והשהיה | תשובה מקומית | `test_provider_problems_give_the_local_answer` |
| מפתח, טוקן או שאלה בלוג | לא מופיעים | `test_provider_errors_leak_nothing_to_the_answer_or_the_log`, `test_tokens_are_removed_before_the_prompt`, `test_a_refused_login_token_is_not_logged` |
| 60 שאלות כשה-AI תקוע | `/api/health` עונה מיד | `test_other_screens_answer_while_the_ai_is_stuck` |

הבדיקות נמצאות ב-`backend/tests`: `test_ai_isolation.py`, `test_ai_fallback.py` ו-`test_ai_monitoring.py`.

כיסוי שורות והסתעפויות (30.12.2026): `ai_fallback.py`, `ai_monitoring.py`, `routers/assistant.py` ו-`routers/monitoring.py` ‏100%, `assistant_context.py` ‏96%, `ai_client.py` ‏92%, `assistant_ranking.py` ‏91%. היעד הוא 80%. בדיקות האתר (92) ובניית האתר עברו.

**לא נבדק:** Gemini ו-Firebase האמיתיים תחת עומס, זמן התגובה הרגיל של Gemini ביחס למגבלת 3 השניות, וקוד השגיאה שהוא מחזיר על מפתח שגוי (`400` לפי דיווחים של מפתחים).

## 8. סקירת קוד

| PR | משימה | אישור |
| --- | --- | --- |
| [#44](https://github.com/i-sh-sh/PortLev/pull/44) | `AB#214` | ישראל שטיינברג |
| [#45](https://github.com/i-sh-sh/PortLev/pull/45) | `AB#213` | ישראל שטיינברג |
| [#48](https://github.com/i-sh-sh/PortLev/pull/48) | `AB#215` | ממתין לאישור (30.12.2026) |
