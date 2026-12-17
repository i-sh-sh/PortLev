// Count calendar days in the browser's time zone, including today.
export function assignmentsInRange(assignments, days, now = new Date()) {
  const start = new Date(now.getFullYear(), now.getMonth(), now.getDate());
  const end = new Date(now.getFullYear(), now.getMonth(), now.getDate() + days);
  return assignments.filter(({ due }) => {
    const timestamp = due * 1000;
    return due > 0 && timestamp >= start.getTime() && timestamp < end.getTime();
  });
}
