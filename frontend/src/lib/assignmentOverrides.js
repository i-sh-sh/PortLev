// Imported data remains untouched. Only explicitly edited fields override Moodle.
export function applyOverrides(snapshot, overrides) {
  if (!snapshot) return snapshot;
  return {
    ...snapshot,
    assignments: snapshot.assignments.map(assignment => {
      const edit = overrides[String(assignment.id)];
      if (!edit) return assignment;
      return {
        ...assignment,
        ...(Object.hasOwn(edit, 'name') ? { name: edit.name } : {}),
        ...(Object.hasOwn(edit, 'due') ? { due: edit.due } : {}),
      };
    }),
  };
}

export function localDateTime(seconds) {
  if (!seconds) return '';
  const date = new Date(seconds * 1000);
  const pad = value => String(value).padStart(2, '0');
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T${pad(date.getHours())}:${pad(date.getMinutes())}`;
}

export function changedFields(original, name, dateTime) {
  const fields = {};
  if (name !== original.name) fields.name = name;
  // Keep Moodle's exact seconds when the minute-level field was not changed.
  if (dateTime !== localDateTime(original.due)) {
    fields.due = dateTime ? new Date(dateTime).getTime() / 1000 : null;
  }
  return fields;
}
