// Tests for Academic Assistant UI state, quick question and new-chat cancellation (AB#177, AB#185, AB#186).
import assert from 'node:assert/strict';
import test from 'node:test';
import {
  QUICK_QUESTIONS,
  assistantErrorMessage,
  buildRecommendPayload,
  createAssistantController,
  isBackupAnswer,
} from '../src/lib/assistantState.js';

const SNAPSHOT = {
  courses: [{ id: 10, fullname: '150101.2.5787 - אוטומטים', shortname: 'אוטומטים' }],
  assignments: [
    { id: 1, name: 'תרגיל 8', courseId: 10, due: 1798664400, status: 'new', secretToken: 'must-not-send' },
  ],
};

test('quick questions expose assignment focus, today schedule and study time actions', () => {
  assert.equal(QUICK_QUESTIONS.length, 3);
  assert.deepEqual(QUICK_QUESTIONS.map(q => q.id), ['focus-week', 'today-schedule', 'study-time']);
  assert.ok(QUICK_QUESTIONS.every(q => q.question.length > 0));
});

test('buildRecommendPayload strips extra fields and handles missing snapshot', () => {
  const payload = buildRecommendPayload('  מה דחוף?  ', SNAPSHOT, [99], 5);
  assert.equal(payload.question, 'מה דחוף?');
  assert.deepEqual(payload.hiddenIds, [99]);
  assert.equal(payload.assignments.length, 1);
  assert.equal('secretToken' in payload.assignments[0], false);

  const empty = buildRecommendPayload('מה דחוף?', null);
  assert.deepEqual(empty.assignments, []);
  assert.deepEqual(empty.courses, []);
});

test('single-click ask appends user and assistant messages and prevents double submit', async () => {
  let calls = 0;
  let release;
  const pending = new Promise(resolve => { release = resolve; });

  const ctrl = createAssistantController(async () => {
    calls += 1;
    await pending;
    return {
      summary: 'התחל מתרגיל 8.',
      recommendations: [{ id: 1, rank: 1, name: 'תרגיל 8', course: 'אוטומטים', due_display: '30.12.2026, 23:00', urgency: 'urgent', reason: 'קרוב' }],
      source: 'ai',
      total_open: 1,
    };
  });

  const first = ctrl.ask(QUICK_QUESTIONS[0].question, SNAPSHOT);
  // Second click while busy must be ignored.
  const second = await ctrl.ask('שאלה כפולה', SNAPSHOT);
  assert.equal(second, false);
  assert.equal(calls, 1);
  assert.equal(ctrl.getState().busy, true);

  release();
  assert.equal(await first, true);
  const state = ctrl.getState();
  assert.equal(state.busy, false);
  assert.equal(state.messages.length, 2);
  assert.equal(state.messages[0].role, 'user');
  assert.equal(state.messages[1].role, 'assistant');
  assert.equal(state.messages[1].recommendations[0].name, 'תרגיל 8');
});

test('new chat reset aborts in-flight request and ignores late response', async () => {
  let aborted = false;
  let resolveLate;
  const latePromise = new Promise(resolve => { resolveLate = resolve; });

  const ctrl = createAssistantController(async (_payload, signal) => {
    signal.addEventListener('abort', () => { aborted = true; });
    return latePromise;
  });

  const inFlight = ctrl.ask('מה דחוף?', SNAPSHOT);
  assert.equal(ctrl.getState().busy, true);
  const initialSession = ctrl.getState().sessionId;

  ctrl.reset();
  assert.equal(aborted, true);
  assert.equal(ctrl.getState().sessionId, initialSession + 1);
  assert.deepEqual(ctrl.getState().messages, []);
  assert.equal(ctrl.getState().busy, false);

  // Even if the cancelled transport still resolves late, the clean chat must remain empty.
  resolveLate({ summary: 'תשובה ישנה', recommendations: [], source: 'fallback', total_open: 0 });
  assert.equal(await inFlight, false);
  assert.deepEqual(ctrl.getState().messages, []);
});

test('error exposes safe Hebrew message and allows retry', async () => {
  let attempt = 0;
  const ctrl = createAssistantController(async () => {
    attempt += 1;
    if (attempt === 1) throw { status: 503 };
    return { summary: 'עבד בניסיון השני', recommendations: [], source: 'empty', total_open: 0 };
  });

  assert.equal(await ctrl.ask('מה דחוף?', SNAPSHOT), false);
  assert.equal(ctrl.getState().error, assistantErrorMessage({ status: 503 }));
  assert.equal(ctrl.getState().lastQuestion, 'מה דחוף?');

  assert.equal(await ctrl.ask(ctrl.getState().lastQuestion, SNAPSHOT), true);
  assert.equal(ctrl.getState().error, '');
  assert.equal(ctrl.getState().messages.at(-1).summary, 'עבד בניסיון השני');
});

test('cancelInFlight stops stale pre-sync request without showing an error', async () => {
  let aborted = false;
  const ctrl = createAssistantController(async (_payload, signal) => {
    return new Promise((_resolve, reject) => {
      signal.addEventListener('abort', () => {
        aborted = true;
        const err = new Error('aborted');
        err.name = 'AbortError';
        reject(err);
      });
    });
  });

  const req = ctrl.ask('מה דחוף?', SNAPSHOT);
  ctrl.cancelInFlight();
  assert.equal(aborted, true);
  assert.equal(await req, false);
  assert.equal(ctrl.getState().busy, false);
  assert.equal(ctrl.getState().error, '');
});

test('a late reply from before a lesson edit is ignored and the next answer is shown (AB#195)', async () => {
  const replies = [];
  const ctrl = createAssistantController(() => new Promise(resolve => replies.push(resolve)));
  const answer = room => ({ intent: 'schedule', lessons: [{ id: 'l1', room }] });

  const beforeEdit = ctrl.ask('אילו שיעורים יש לי היום?', null);
  ctrl.cancelInFlight(); // Assistant.svelte calls this when the student leaves to edit a lesson.
  const afterEdit = ctrl.ask('אילו שיעורים יש לי היום?', null);
  replies[1](answer('new room'));
  assert.equal(await afterEdit, true);
  replies[0](answer('old room'));
  assert.equal(await beforeEdit, false);

  const rooms = ctrl.getState().messages.filter(m => m.role === 'assistant').map(m => m.lessons[0].room);
  assert.deepEqual(rooms, ['new room']);
});

test('schedule intent response stores lessons even without Moodle snapshot', async () => {
  const ctrl = createAssistantController(async payload => {
    assert.equal(payload.question, 'אילו שיעורים יש לי היום?');
    assert.deepEqual(payload.assignments, []);
    return {
      intent: 'schedule',
      summary: 'להיום יש לך שיעור אחד:',
      recommendations: [],
      lessons: [
        {
          id: 'l1',
          course_name: 'מערכות הפעלה',
          date: '2026-12-29',
          date_display: '29.12.2026',
          weekday_label: 'יום שלישי',
          start_time: '10:00',
          end_time: '12:00',
          room: null,
          room_display: 'מיקום לא ידוע',
          lesson_type: 'lecture',
        },
      ],
      source: 'fallback',
      total_open: 0,
    };
  });

  assert.equal(await ctrl.ask('אילו שיעורים יש לי היום?', null), true);
  const botMsg = ctrl.getState().messages.at(-1);
  assert.equal(botMsg.intent, 'schedule');
  assert.equal(botMsg.recommendations.length, 0);
  assert.equal(botMsg.lessons.length, 1);
  assert.equal(botMsg.lessons[0].room_display, 'מיקום לא ידוע');
});

test('follow-up questions include prior conversation history and reset clears it', async () => {
  const seenHistories = [];
  const ctrl = createAssistantController(async payload => {
    seenHistories.push(payload.history ?? []);
    return {
      intent: 'chat',
      summary: `תשובה ל-${payload.question}`,
      recommendations: [],
      lessons: [],
      source: 'ai',
      total_open: 0,
    };
  });

  await ctrl.ask('שלום', SNAPSHOT);
  await ctrl.ask('תן טיפ ללמידה', SNAPSHOT);
  assert.equal(seenHistories[0].length, 0);
  assert.equal(seenHistories[1].length, 2);
  assert.equal(seenHistories[1][0].text, 'שלום');

  ctrl.reset();
  await ctrl.ask('שאלה חדשה', SNAPSHOT);
  assert.equal(seenHistories[2].length, 0);
});

test('a study time answer keeps the free window and the assignment (AB#191)', async () => {
  const study = { weekday_label: 'יום שלישי', start_time: '16:15', end_time: '19:15', sessions: [] };
  const ctrl = createAssistantController(async () => ({
    intent: 'study', summary: 'כדאי ללמוד ביום שלישי.', study, recommendations: [{ id: 1 }], schedule_is_empty: true,
  }));
  await ctrl.ask('מתי כדאי לי ללמוד השבוע?', SNAPSHOT);
  const answer = ctrl.getState().messages.at(-1);
  assert.deepEqual(answer.study, study);
  assert.equal(answer.recommendations.length, 1);
  assert.equal(answer.scheduleIsEmpty, true);
});

test('only answers that should have used the AI are marked as backup (AB#214)', () => {
  assert.equal(isBackupAnswer({ source: 'fallback', intent: 'assignments' }), true);
  assert.equal(isBackupAnswer({ source: 'fallback', intent: 'chat' }), true);
  assert.equal(isBackupAnswer({ source: 'ai', intent: 'chat' }), false);
  assert.equal(isBackupAnswer({ source: 'empty', intent: 'assignments' }), false);
  assert.equal(isBackupAnswer({ source: 'fallback', intent: 'schedule' }), false);
  assert.equal(isBackupAnswer({ source: 'fallback', intent: 'study' }), false);
});
