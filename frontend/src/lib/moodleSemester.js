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

// ---- term and title for the assignment filters (עמית, #235) ----
const COURSE_CODE = /^\s*\d{6}\.([123])\.(\d{4})(?=\s|$|[-–—])\s*[-–—]?\s*/;
const SEMESTERS = { 1: 'סמסטר אלול', 2: "סמסטר א'", 3: "סמסטר ב'" };

// 5787 -> תשפ"ז
export function hebrewYear(year) {
  let rest = year % 1000;
  let letters = '';
  for (const [value, letter] of [[400, 'ת'], [300, 'ש'], [200, 'ר'], [100, 'ק'], [90, 'צ'], [80, 'פ'],
    [70, 'ע'], [60, 'ס'], [50, 'נ'], [40, 'מ'], [30, 'ל'], [20, 'כ'], [16, 'טז'], [15, 'טו'], [10, 'י'],
    [9, 'ט'], [8, 'ח'], [7, 'ז'], [6, 'ו'], [5, 'ה'], [4, 'ד'], [3, 'ג'], [2, 'ב'], [1, 'א']]) {
    while (rest >= value) { letters += letter; rest -= value; }
  }
  return letters.length > 1 ? `${letters.slice(0, -1)}"${letters.at(-1)}` : letters;
}

// The year and semester of a course, or null when its name has no code.
export function courseTerm(course) {
  for (const name of [course.fullname, course.shortname]) {
    const match = COURSE_CODE.exec(name ?? '');
    if (match) {
      const yearLabel = hebrewYear(Number(match[2]));
      return {
        key: `${match[2]}.${match[1]}`,
        year: Number(match[2]),
        yearLabel,
        label: `${SEMESTERS[match[1]]} ${yearLabel}`,
      };
    }
  }
  return null;
}

// The course name without the code in front of it.
export function courseTitle(course) {
  const name = course.fullname || course.shortname || '';
  return name.replace(COURSE_CODE, '').trim() || name.trim() || 'קורס Moodle';
}
