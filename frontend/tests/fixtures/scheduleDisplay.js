// Synthetic data only: no Firebase user, network calls or database writes.
export const session = { user: { uid: 'schedule-display-test', name: 'בדיקת תצוגה', email: 'test@example.invalid' }, moodle: 'none', ready: true };
export function logout() { throw new Error('Sign-out is outside this display fixture'); }
export const weekStart = '2026-12-27';

const lesson = (id, date, start_time, end_time, course_name, room = '305') =>
  ({ id, date, start_time, end_time, course_name, room, color: '#E4EDF9', lesson_type: 'lecture' });

export const lessons = [
  lesson('sunday', '2026-12-27', '09:30', '11:15', '151111.2.5787 - מערכות הפעלה'),
  lesson('overlap', '2026-12-27', '10:00', '12:00', 'מבני נתונים ואלגוריתמים מתקדמים', 'בניין מדעים וטכנולוגיה, חדר 204'),
  lesson('nested', '2026-12-27', '10:15', '10:45', 'תרגול נוסף'),
  { ...lesson('monday', '2026-12-28', '12:00', '13:00', 'אלגברה לינארית', null), lesson_type: 'practice' },
  lesson('tuesday', '2026-12-29', '08:15', '09:45', 'רשתות מחשבים'),
  lesson('wednesday', '2026-12-30', '23:15', '23:59', 'שיעור ערב'),
  lesson('thursday', '2026-12-31', '05:30', '06:15', 'שיעור בוקר'),
  lesson('friday', '2027-01-01', '12:00', '13:00', 'הסתברות'),
  lesson('saturday', '2027-01-02', '14:00', '16:00', 'חזרה עצמית'),
];
