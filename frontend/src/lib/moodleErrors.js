// Choose trusted messages instead of displaying raw browser or exception text.
export function moodleErrorMessage(error) {
  if (typeof error?.code === 'string' && error.code.startsWith('auth/')) {
    return 'לא ניתן לאמת את ההתחברות ל־PortLev. היכנס מחדש ונסה שוב.';
  }
  if (error?.code === 'network') {
    return 'לא ניתן להתחבר לשרת PortLev. בדוק את החיבור ונסה שוב.';
  }
  if (error?.code === 'invalid_response') {
    return 'השרת החזיר תשובה לא תקינה. נסה שוב בעוד רגע.';
  }
  switch (error?.status) {
    case 400:
      return 'הגישה למודל נדחתה. הפק קישור חיבור חדש ונסה שוב.';
    case 401:
      return 'ההתחברות ל־PortLev אינה תקפה. היכנס מחדש ונסה שוב.';
    case 403:
      return 'אין לך הרשאה לבצע את הפעולה הזו.';
    case 409:
      return 'חיבור Moodle חסר. הפק קישור חיבור חדש ונסה שוב.';
    case 422:
      return 'הקישור או הטוקן אינם תקינים. הדבק מחדש את הקישור המלא שקיבלת ממודל.';
    case 429:
      return 'נשלחו יותר מדי בקשות. המתן מעט ונסה שוב.';
    case 502:
      return 'לא ניתן לקבל תשובה תקינה ממודל. נסה שוב בעוד רגע.';
    case 503:
      return 'לא ניתן לשמור את החיבור למודל כרגע. נסה שוב בעוד רגע.';
    case 504:
      return 'תם זמן ההמתנה למודל. נסה שוב בעוד רגע.';
    default:
      return 'אירעה תקלה לא צפויה בחיבור למודל. נסה שוב.';
  }
}
