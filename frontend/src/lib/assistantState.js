// Pure state and payload helpers for the Academic Assistant screen (AB#177, AB#185, AB#186).
// Kept browser-free so Node's built-in test runner can verify every edge case directly.

export const QUICK_QUESTIONS = [
  {
    id: 'focus-week',
    label: 'במה כדאי להתמקד השבוע?',
    question: 'במה כדאי להתמקד השבוע?',
  },
  {
    id: 'today-schedule',
    label: 'אילו שיעורים יש לי היום?',
    question: 'אילו שיעורים יש לי היום?',
  },
  {
    id: 'study-time',
    label: 'מתי כדאי לי ללמוד השבוע?',
    question: 'מתי כדאי לי ללמוד השבוע?',
  },
];

export const LESSON_TYPE_LABELS = {
  lecture: 'הרצאה',
  practice: 'תרגול',
};

export const URGENCY_META = {
  critical: { label: 'דחוף מאוד', tone: 'critical' },
  urgent: { label: 'השבוע', tone: 'urgent' },
  overdue: { label: 'עבר המועד', tone: 'overdue' },
  upcoming: { label: 'בהמשך', tone: 'upcoming' },
  no_due: { label: 'ללא מועד', tone: 'neutral' },
};

// True when the AI did not answer and the server used its own rules (AB#214).
// Schedule and study answers never use the AI, so they are not marked.
export function isBackupAnswer(message) {
  return message.source === 'fallback' && ['assignments', 'chat'].includes(message.intent);
}

export function buildRecommendPayload(question, snapshot, hiddenIds = [], maxItems = 5, history = []) {
  const cleaned = typeof question === 'string' ? question.trim() : '';
  const assignments = Array.isArray(snapshot?.assignments)
    ? snapshot.assignments.map(a => ({
        id: a.id,
        name: a.name,
        courseId: a.courseId ?? a.course_id ?? null,
        due: a.due ?? null,
        status: a.status ?? 'unknown',
        ...(a.avgHours != null ? { avgHours: a.avgHours } : {}),
        ...(a.reportsCount != null ? { reportsCount: a.reportsCount } : {}),
      }))
    : [];

  const courses = Array.isArray(snapshot?.courses)
    ? snapshot.courses.map(c => ({
        id: c.id,
        fullname: c.fullname ?? '',
        shortname: c.shortname ?? '',
      }))
    : [];

  const safeHistory = Array.isArray(history)
    ? history
        .slice(-8)
        .map(msg => ({
          role: msg.role === 'user' ? 'user' : 'assistant',
          text: String(msg.role === 'user' ? msg.text ?? '' : msg.summary ?? '').trim().slice(0, 1000),
        }))
        .filter(turn => turn.text.length > 0)
    : [];

  return {
    question: cleaned,
    assignments,
    courses,
    hiddenIds: Array.isArray(hiddenIds) ? hiddenIds : [],
    maxItems,
    ...(safeHistory.length ? { history: safeHistory } : {}),
  };
}

export function assistantErrorMessage(error) {
  if (error?.status === 401) return 'יש להתחבר מחדש כדי להשתמש בעוזר האקדמי.';
  if (error?.status === 422) return 'יש להזין שאלה תקינה כדי לקבל המלצה.';
  if (error?.status === 429) return 'העוזר עמוס כרגע. נסו שוב בעוד רגע.';
  if (error?.status === 503 || error?.status === 504) return 'שירות העוזר אינו זמין כרגע. נסו שוב.';
  if (error?.code === 'network') return 'לא ניתן להתחבר לשרת. בדקו את החיבור ונסו שוב.';
  return 'לא ניתן לקבל המלצה כרגע. נסו שוב.';
}

export function createAssistantController(sendRecommend, onChange = () => {}) {
  let state = {
    sessionId: 1,
    messages: [],
    busy: false,
    error: '',
    lastQuestion: '',
  };
  let activeController = null;
  let activeRequestSeq = 0;

  function emit() {
    onChange(getState());
  }

  function getState() {
    return {
      ...state,
      messages: [...state.messages],
    };
  }

  function abortActive() {
    if (activeController) {
      activeController.abort();
      activeController = null;
    }
    activeRequestSeq += 1;
  }

  async function ask(question, snapshot, hiddenIds = [], maxItems = 5) {
    const cleaned = typeof question === 'string' ? question.trim() : '';
    if (!cleaned || state.busy) return false;

    const currentSession = state.sessionId;
    const reqSeq = ++activeRequestSeq;
    const priorMessages = state.messages;
    const controller = new AbortController();
    activeController = controller;

    state = {
      ...state,
      busy: true,
      error: '',
      lastQuestion: cleaned,
      messages: [
        ...state.messages,
        { id: `u-${currentSession}-${reqSeq}`, role: 'user', text: cleaned },
      ],
    };
    emit();

    const payload = buildRecommendPayload(cleaned, snapshot, hiddenIds, maxItems, priorMessages);
    try {
      const response = await sendRecommend(payload, controller.signal);
      if (state.sessionId !== currentSession || activeRequestSeq !== reqSeq) {
        return false;
      }
      activeController = null;
      state = {
        ...state,
        busy: false,
        error: '',
        messages: [
          ...state.messages,
          {
            id: `a-${currentSession}-${reqSeq}`,
            role: 'assistant',
            intent: response?.intent ?? 'assignments',
            summary: response?.summary ?? '',
            recommendations: Array.isArray(response?.recommendations) ? response.recommendations : [],
            lessons: Array.isArray(response?.lessons) ? response.lessons : [],
            study: response?.study ?? null,
            scheduleIsEmpty: response?.schedule_is_empty ?? false,
            source: response?.source ?? 'fallback',
            totalOpen: response?.total_open ?? 0,
          },
        ],
      };
      emit();
      return true;
    } catch (error) {
      if (error?.name === 'AbortError' || state.sessionId !== currentSession || activeRequestSeq !== reqSeq) {
        return false;
      }
      activeController = null;
      state = {
        ...state,
        busy: false,
        error: assistantErrorMessage(error),
      };
      emit();
      return false;
    }
  }

  function reset() {
    abortActive();
    state = {
      sessionId: state.sessionId + 1,
      messages: [],
      busy: false,
      error: '',
      lastQuestion: '',
    };
    emit();
  }

  // Cancel any in-flight request when Moodle data syncs so pre-sync replies cannot overwrite fresh state.
  function cancelInFlight() {
    if (!state.busy) return;
    abortActive();
    state = {
      ...state,
      busy: false,
    };
    emit();
  }

  return { getState, ask, reset, cancelInFlight };
}
