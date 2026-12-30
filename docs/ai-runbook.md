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

## 3. זיהוי ותיקון

משווים את השורה `AI calls` בלוח להודעה בלוג. `paused` מופיע רק בתקלה זמנית, אחרי 3 כשלים ברצף.

| בלוח | בלוג | הסיבה | מה עושים |
| --- | --- | --- | --- |
| `timeout`, `paused` | `504` | ה-AI איטי מ-3 שניות | לחכות. אם זה חוזר, למדוד את הזמן ולשקול `ASSISTANT_LLM_TIMEOUT_SECONDS` |
| `error`, `paused` | `429` | נגמרה המכסה או שיש יותר מדי פניות | לבדוק את המכסה ב-Google AI Studio |
| `error`, `paused` | `502` | הספק נפל או שאין רשת | לבדוק את הרשת ואת מצב השירות של Google, ולחכות |
| `error`, בלי `paused` | `503` | המפתח חסר או נדחה | לתקן את `AI_API_KEY` |
| `error`, בלי `paused` | `502` | שם מודל שלא קיים | לתקן את `AI_MODEL` |
| `error`, בלי `paused` | `400` | הספק דחה את הבקשה | להריץ `scripts/verify_ai_live.py` ולבדוק את ההגדרות |
| `error` | `AI call was not sent` | ערך לא תקין ב-`.env` | לתקן את ההגדרה לפי [ai-infrastructure.md](ai-infrastructure.md) |
| `busy` | אין | כל 16 המקומות תפוסים | עומס רגעי. אם זה נמשך, לבדוק אם ה-AI איטי |
| `answered`, אבל יש תשובות גיבוי | אין | `AI_PROVIDER=mock`, או תשובה שאי אפשר להשתמש בה | להגדיר `AI_PROVIDER=gemini` ומפתח |
| אין לוח: `the server did not answer` | | השרת לא רץ | `docker compose ps`, ואז `docker compose up -d` |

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

אחרי התיקון מריצים שוב את `check_assistant.py`. השורה `OK: the assistant answers` מאשרת שה-AI עונה.

## 5. יעד זמינות

היעד הוא 99.9% תשובות זמינות בחודש. הגדרת החישוב, ההתראה והמגבלות נמצאות ב-[ai-infrastructure.md](ai-infrastructure.md), סעיף 5. המדדים נשמרים בזיכרון ומתאפסים בהפעלה מחדש, ולכן הם אינם הוכחה לעמידה ביעד בחודש שלם.

## 6. דוח עומס

נמדד ב-30.12.2026 ב-Docker, במחשב עם Intel i7-13650HX ו-32GB זיכרון. ה-AI, ההתחברות ומסד הנתונים מדומים.

| בדיקה | תוצאה | יעד |
| --- | --- | --- |
| 500 שאלות בדקה, AI של 2.5 שניות: התשובה האיטית ביותר של העוזר | 2.57 שניות | 3.5 שניות |
| אותה בדיקה: התשובה האיטית ביותר של שאר המסכים | 0.07 שניות | שנייה אחת |
| 1,000 משתמשים, 64 במקביל, במצב `mock`: זמן p95 | פחות מ-1ms | 1.5 שניות |
| אותה בדיקה: דליפות cache בין משתמשים | 0 | 0 |

ב-500 שאלות בדקה 160 שאלות נענו בידי ה-AI, והשאר קיבלו תשובת גיבוי מיידית. "שאר המסכים" הם מערכת השעות ו-`/api/health`.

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
| מפתח, טוקן או שאלה בלוג | לא מופיעים | `test_provider_errors_leak_nothing_to_the_answer_or_the_log`, `test_nothing_personal_in_the_numbers_or_the_log` |
| 60 שאלות כשה-AI תקוע | שאר המסכים עונים | `test_other_screens_answer_while_the_ai_is_stuck` |

הבדיקות נמצאות ב-`backend/tests`: `test_ai_isolation.py`, `test_ai_fallback.py` ו-`test_ai_monitoring.py`.

כיסוי שורות והסתעפויות (30.12.2026): `ai_fallback.py`, `ai_monitoring.py`, `routers/assistant.py` ו-`routers/monitoring.py` ‏100%, `assistant_context.py` ‏96%, `ai_client.py` ‏92%, `assistant_ranking.py` ‏91%. היעד הוא 80%.

**לא נבדק:** Gemini ו-Firebase האמיתיים תחת עומס, וזמן התגובה הרגיל של Gemini ביחס למגבלת 3 השניות.

## 8. סקירת קוד

| PR | משימה | אישור |
| --- | --- | --- |
| [#44](https://github.com/i-sh-sh/PortLev/pull/44) | `AB#214` | ישראל שטיינברג |
| [#45](https://github.com/i-sh-sh/PortLev/pull/45) | `AB#213` | ישראל שטיינברג |
| [#48](https://github.com/i-sh-sh/PortLev/pull/48) | `AB#215` | ממתין לאישור (30.12.2026) |
