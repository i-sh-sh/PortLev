// jct course codes have the format course.semester.hebrewYear (1: elul, 2: a, 3: b).
function semesterRank(course) {
  for (const name of [course.fullname, course.shortname]) {
    const match = /^\s*(\d{6})\.([123])\.(\d{4})(?=\s|$|[-–—])/.exec(name ?? '');
    if (match) {
      // religious studies does not use moodle for assignments.
      if (match[1] === '110102') return null;
      return Number(match[3]) * 10 + Number(match[2]);
    }
  }
  return null;
}

// suggest all courses from the latest semester found in the list.
// religious studies and unrecognized courses remain available for manual selection.
export function latestSemesterCourseIds(courses) {
  let latest = null;
  let selected = [];
  for (const course of courses) {
    const rank = semesterRank(course);
    if (rank === null) continue;
    if (latest === null || rank > latest) {
      latest = rank;
      selected = [course.id];
    } else if (rank === latest) {
      selected.push(course.id);
    }
  }
  return selected;
}
