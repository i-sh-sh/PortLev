// PATCH only changed fields, so unrelated series fields and occurrence overrides survive.
export function editableValues(lesson) {
  const source = lesson.series_values ?? lesson;
  return { course_name: source.course_name, start_time: source.start_time,
    end_time: source.end_time, room: source.room ?? '' };
}

export function lessonChanges(original, edited) {
  const changes = {};
  for (const key of ['course_name', 'start_time', 'end_time', 'room']) {
    const value = edited[key].trim();
    if (value !== (original[key] ?? '')) changes[key] = key === 'room' ? value || null : value;
  }
  return changes;
}
