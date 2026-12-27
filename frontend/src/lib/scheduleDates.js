const weekdays = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'];

// Return the weekday in Israel, with Sunday = 0 and Saturday = 6.
export function getCurrentWeekday(now = new Date()) {
  const weekday = new Intl.DateTimeFormat('en-US', {
    timeZone: 'Asia/Jerusalem',
    weekday: 'short',
  }).format(now);

  return weekdays.indexOf(weekday);
}
