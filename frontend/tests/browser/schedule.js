import { mount, tick } from 'svelte';
import Fixture from './ScheduleFixture.svelte';
import { lessons } from '../fixtures/scheduleDisplay.js';
import { courseTitle } from '../../src/lib/moodleSemester.js';
import '../../src/app.css';

mount(Fixture, { target: document.getElementById('app') });
await tick();
await document.fonts.ready;
await new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)));

const results = [];
function check(name, passed) {
  results.push({ name, passed });
  const item = document.createElement('li');
  item.textContent = `${passed ? 'PASS' : 'FAIL'} — ${name}`;
  document.getElementById('checks').append(item);
}
const page = document.querySelector('.schedule-page');
const calendar = page.querySelector('.calendar-scroll');
const cards = [...page.querySelectorAll('.lesson-block')];
const scenario = new URLSearchParams(location.search).get('scenario');
check('אין גלילה אופקית של הדף כולו', document.documentElement.scrollWidth <= innerWidth + 1);
check('הלוח נשאר בתוך רוחב המסך', calendar.getBoundingClientRect().width <= innerWidth);
check('אפשר למקד את אזור הגלילה במקלדת', calendar.tabIndex === 0);

if (scenario === 'empty') {
  check('שבוע ריק מציג הודעה מפורשת וללא כרטיסים', cards.length === 0 && page.textContent.includes('אין שיעורים במערכת לשבוע זה.'));
} else if (scenario === 'error') {
  check('כשל טעינה מציג הודעה ואפשרות לנסות שוב', cards.length === 0 && page.querySelector('[role="alert"]')?.textContent.includes('נסה שוב'));
  const help = document.getElementById('retry-help');
  help.hidden = false;
  help.textContent = 'לבדיקת התאוששות: לחצו על ״נסה שוב״ מעל הלוח. השגיאה אמורה להיעלם והשיעורים ייטענו. רענון הדף מתחיל שוב בכשל המדומה.';
  const retryObserver = new MutationObserver(() => {
    if (page.querySelectorAll('.lesson-block').length !== lessons.length || page.querySelector('[role="alert"]')) return;
    retryObserver.disconnect();
    check('לחיצה על נסה שוב מסירה את השגיאה וטוענת את כל השיעורים', true);
    help.textContent = 'ההתאוששות הצליחה: השגיאה נעלמה וכל השיעורים נטענו באמצעות ״נסה שוב״.';
    renderResult();
  });
  retryObserver.observe(page, { childList: true, subtree: true });
} else {
  check('כל השיעורים מוצגים פעם אחת', cards.length === lessons.length);
  for (const item of lessons) {
    const name = courseTitle({ fullname: item.course_name });
    const card = cards.find(card => card.getAttribute('aria-label') === `עריכת ${name}, ${item.start_time}–${item.end_time}`);
    const cell = card?.closest('td');
    const row = cell?.closest('tr');
    const day = new Date(`${item.date}T12:00:00Z`).getUTCDay();
    check(`${name}: יום ושעת התחלה`, !!card && cell.cellIndex === day + 1 && Number(row.dataset.hour) === Number(item.start_time.slice(0, 2)));
    check(`${name}: שם, שעות ומיקום`, !!card && card.textContent.includes(name)
      && card.textContent.includes(`${item.start_time}–${item.end_time}`)
      && card.textContent.includes(item.room || 'בניין לא צוין'));
    const box = card?.querySelector('.fit-box');
    const content = card?.querySelector('.lesson-content');
    check(`${name}: הטקסט מתאים לכרטיס`, !!content && parseFloat(getComputedStyle(content).fontSize) > 0
      && content.scrollWidth <= box.clientWidth + 1 && content.scrollHeight <= box.clientHeight + 1
      && [...content.querySelectorAll('*')].every(part => part.scrollWidth <= part.clientWidth + 1));
    if (card) {
      const [hour, minute] = item.start_time.split(':').map(Number);
      const [endHour, endMinute] = item.end_time.split(':').map(Number);
      const rowHeight = parseFloat(getComputedStyle(page.querySelector('table')).getPropertyValue('--hour-height'));
      check(`${name}: מיקום וגובה לפי דקות`, Math.abs(parseFloat(card.style.top) - (minute / 60 * rowHeight + 2)) < 1
        && Math.abs(card.getBoundingClientRect().height - ((endHour * 60 + endMinute - hour * 60 - minute) / 60 * rowHeight - 4)) < 1);
    }
  }
  const overlaps = cards.filter(card => card.closest('td').cellIndex === 1);
  check('כרטיסים חופפים אינם מסתירים זה את זה', overlaps.every((card, index) => overlaps.slice(index + 1).every(other => {
    const a = card.getBoundingClientRect(), b = other.getBoundingClientRect();
    return a.right <= b.left || b.right <= a.left;
  })));
  if (innerWidth === 390) check('במובייל הלוח ניתן לגלילה אופקית פנימית', calendar.scrollWidth > calendar.clientWidth && getComputedStyle(calendar).overflowX === 'auto');
}

function renderResult() {
  const failed = results.filter(result => !result.passed);
  document.getElementById('result').textContent = `${failed.length ? 'FAIL' : 'PASS'}: ${results.length - failed.length}/${results.length} · viewport ${innerWidth}px · ${scenario || 'lessons'}`;
}
renderResult();
