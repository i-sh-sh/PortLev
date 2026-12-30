import assert from 'node:assert/strict';
import { after, before, test } from 'node:test';
import { fileURLToPath } from 'node:url';
import { createServer } from 'vite';
import { lessons, weekStart } from './fixtures/scheduleDisplay.js';
import { courseTitle } from '../src/lib/moodleSemester.js';

let server;
let Schedule;
let Content;
let render;
before(async () => {
  server = await createServer({
    root: fileURLToPath(new URL('../', import.meta.url)),
    configFile: fileURLToPath(new URL('../vite.schedule-tests.config.js', import.meta.url)),
    server: { middlewareMode: true, watch: null },
  });
  ({ Schedule, Content, render } = await server.ssrLoadModule('/tests/fixtures/renderSchedule.js'));
});
after(async () => { await server?.close(); });

const renderWeek = data => render(Schedule, { props: { lessons: data, weekStart } }).body;

test('the actual calendar renders every lesson in its weekday and starting hour, including a year boundary', () => {
  const html = renderWeek(lessons);
  const rows = new Map([...html.matchAll(/<tr data-hour="(\d+)"[^>]*>([\s\S]*?)<\/tr>/g)].map(([, hour, cells]) =>
    [Number(hour), [...cells.matchAll(/<td\b[^>]*>([\s\S]*?)<\/td>/g)].map(match => match[1])]));
  assert.equal((html.match(/class="lesson-block /g) ?? []).length, lessons.length);
  for (const item of lessons) {
    const day = new Date(`${item.date}T12:00:00Z`).getUTCDay();
    const cells = rows.get(Number(item.start_time.slice(0, 2)));
    assert.equal(cells?.length, 7);
    const label = `aria-label="עריכת ${courseTitle({ fullname: item.course_name })}, ${item.start_time}–${item.end_time}"`;
    assert.ok(cells[day].includes(label), `${item.id} appears in the correct cell`);
    assert.equal(cells.filter(cell => cell.includes(label)).length, 1);
  }
  assert.ok(rows.has(5), 'early lesson is included');
  assert.ok(rows.has(23), 'late lesson is included');
  assert.match(html, /24:00|00:00/);
});

test('the actual card contains the complete title, both times and location with LTR time direction', () => {
  const html = render(Content, { props: {
    name: 'מבני נתונים ואלגוריתמים מתקדמים', room: 'בניין מדעים וטכנולוגיה, חדר 204',
    startTime: '09:30', endTime: '11:15', kind: 'lecture',
  } }).body;
  assert.match(html, /מבני נתונים ואלגוריתמים מתקדמים/);
  assert.match(html, /בניין מדעים וטכנולוגיה, חדר 204/);
  assert.match(html, /<bdi[^>]*dir="ltr"[^>]*>[\s\S]*09:30–[\s\S]*11:15[\s\S]*<\/bdi>/);
  assert.match(html, /הרצאה/);
});

test('a missing location has an explicit fallback and a practice lesson has the correct label', () => {
  const html = render(Content, { props: { name: 'אלגברה לינארית', room: null, kind: 'practice', startTime: '12:00', endTime: '13:00' } }).body;
  assert.match(html, /בניין לא צוין/);
  assert.match(html, /תרגול/);
  assert.doesNotMatch(html, /null|undefined/);
});

test('course names and locations are rendered as text, including HTML-like input', () => {
  const html = render(Content, { props: { name: '<img src=x onerror=alert(1)>', room: '<script>example</script>', startTime: '09:00', endTime: '10:00' } }).body;
  assert.doesNotMatch(html, /<img|<script/);
  assert.match(html, /&lt;img/);
  assert.match(html, /&lt;script/);
});

test('the same series on different dates renders as separate occurrences', () => {
  const first = { ...lessons[0], id: 'series' };
  const html = renderWeek([first, { ...first, date: '2026-12-28' }]);
  assert.equal((html.match(/class="lesson-block /g) ?? []).length, 2);
});
