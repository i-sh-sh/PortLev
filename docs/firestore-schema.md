# מבנה הנתונים ב-Firestore

מסמך זה הוא החוזה בין הצוותים. משנים אותו רק דרך PR, ומעדכנים את כולם בקבוצה.

## users (אחראי: ישראל, #92)

| שדה | סוג | הערות |
| --- | --- | --- |
| uid | string | מזהה המשתמש מ-Firebase Auth, וגם מזהה המסמך |
| name | string | |
| email | string | אימייל אקדמי, ייחודי (#94) |
| createdAt | timestamp | |
| moodleToken | string | טוקן ה-API האישי למודל (#65, #76). **נשמר רק בצד השרת**, ראו הכללים למטה. ריק עד חיבור למודל |
| moodleConnectedAt | timestamp | מתי נשמר הטוקן |
| moodleTokenExpiredAt | timestamp \| null | מתי המודל דחה את הטוקן השמור (#66). הסנכרון של אוראל ממלא אותו כשהמודל מחזיר שהטוקן לא תקין, וחיבור מחדש מאפס אותו ל-null. כשהוא מלא, מוצג למשתמש באנר "החיבור למודל פג" |
| moodleSelectedCourses | array of maps `{ id, fullname }` | בחירת הקורסים מהייבוא האחרון. `id` הוא מזהה הקורס במודל, ו־`fullname` הוא שמו המלא כפי שהתקבל ממודל. השדה נוצר בייבוא מוצלח ונמחק בניתוק Moodle. |
| moodleHiddenAssignmentIds | array of integers | מזהי מטלות Moodle שהמשתמש הסתיר. נשמרים בנפרד מהייבוא ונשארים לאחר רענון או ניתוק Moodle. |
| lastSyncAt | timestamp | הסנכרון האחרון מהמודל |

### כללים לטוקן של המודל

- נכתב ונקרא רק בשרת (FastAPI עם firebase-admin). הדפדפן לא ניגש ל-Firestore ישירות.
- אף בקשה לא מחזירה אותו לדפדפן, גם לא `/api/auth/me`. מחזירים לכל היותר את מצב החיבור: `/api/auth/me` מחזיר `moodle` עם אחד הערכים `none` (אין טוקן), `connected` (יש טוקן) או `expired` (יש טוקן ו-`moodleTokenExpiredAt` מלא).
- לא נכתב ללוגים ולא להודעות שגיאה.
- מומלץ לשמור אותו מוצפן. מפתח ההצפנה יישמר ב-`.env`, לא בגיט. ההחלטה של אוראל ויהונתן (#76).

## moodleConnections (אחראים: אוראל + יהונתן, #76)

Moodle credentials remain under `users/{uid}` in `moodleToken`. The shared Moodle endpoint is configured in `backend/app/moodle_client.py`; no URL is stored per user. Legacy `moodleUrl` fields are removed on reconnect or disconnect.

## courses (אחראים: אוראל + יהונתן, #69)

TODO עד שישי.

## assignments (אחראים: אוראל + יהונתן, #71, #72)

TODO עד שישי בצהריים. לוח הבקרה (ישראל + עמית) מחכה למבנה הזה.

| שדה | סוג | הערות |
| --- | --- | --- |
| | | |


## Personal assignment edits (AB#243, AB#244)

`users/{uid}/moodleAssignmentOverrides/{assignmentId}` holds only personally edited
fields: `name` (string) and/or `due` (Unix seconds, or null for no due date).
The server selects `uid` from the verified Firebase identity. Imported Moodle data
stays separate. Omitted fields continue to follow Moodle on each refresh.

The authenticated API at `/api/moodle/preferences/overrides` lists the current
user's edits. `POST /{assignmentId}` replaces that assignment's edit with the
supplied fields. An empty object removes the edit. `POST /{assignmentId}/reset`
accepts `course_id`, fetches the assignment again from Moodle using the saved token,
and deletes the edit only after obtaining the source assignment successfully.
If Moodle is unavailable or the assignment is missing, the saved edit remains.
The reset response contains the fresh source assignment for the browser snapshot.
