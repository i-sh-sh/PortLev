<!-- Academic Assistant screen: recommendations, quick question, and new-chat reset (AB#177, AB#185, AB#186, AB#284, AB#285). -->
<script>
  import { onMount } from 'svelte';
  import Icon from '../components/Icon.svelte';
  import { apiGet } from '../lib/api.js';
  import { session } from '../lib/session.svelte.js';
  import { loadMoodle } from '../lib/moodleData.js';
  import { applyOverrides } from '../lib/assignmentOverrides.js';
  import { cacheHiddenIds, loadHiddenIds } from '../lib/moodleHidden.js';
  import { requestRecommendations } from '../lib/assistantApi.js';
  import {
    LESSON_TYPE_LABELS,
    QUICK_QUESTIONS,
    URGENCY_META,
    createAssistantController,
    isBackupAnswer,
  } from '../lib/assistantState.js';

  const uid = session.user.uid;
  let snapshot = $state(loadMoodle(uid));
  let overrides = $state({});
  let hiddenIds = $state(loadHiddenIds(uid));
  let effectiveSnapshot = $derived(applyOverrides(snapshot, overrides));
  let draft = $state('');
  let chat = $state({ sessionId: 1, messages: [], busy: false, error: '', lastQuestion: '' });
  let prefsReady = Promise.resolve();

  const controller = createAssistantController(requestRecommendations, next => {
    chat = next;
  });

  onMount(() => {
    let active = true;
    const syncPreferences = async () => {
      await Promise.all([
        apiGet('/api/moodle/preferences/overrides')
          .then(res => {
            if (active && session.user?.uid === uid && res?.overrides && typeof res.overrides === 'object') {
              overrides = res.overrides;
            }
          })
          .catch(() => {}),
        apiGet('/api/moodle/preferences/hidden')
          .then(res => {
            if (active && session.user?.uid === uid && Array.isArray(res?.hidden_ids)) {
              hiddenIds = res.hidden_ids;
              cacheHiddenIds(uid, res.hidden_ids);
            }
          })
          .catch(() => {}),
      ]);
    };
    prefsReady = syncPreferences();

    const syncMoodle = () => {
      snapshot = loadMoodle(uid);
      hiddenIds = loadHiddenIds(uid);
      prefsReady = syncPreferences();
      controller.cancelInFlight();
    };
    window.addEventListener('moodle-changed', syncMoodle);
    return () => {
      active = false;
      window.removeEventListener('moodle-changed', syncMoodle);
      controller.cancelInFlight();
    };
  });

  async function sendQuestion(text) {
    const question = text.trim();
    if (!question || chat.busy) return;
    draft = '';
    await prefsReady;
    await controller.ask(question, effectiveSnapshot, hiddenIds);
  }

  function handleSubmit(event) {
    event.preventDefault();
    void sendQuestion(draft);
  }

  function handleNewChat() {
    draft = '';
    controller.reset();
  }

  async function handleRetry() {
    if (!chat.lastQuestion || chat.busy) return;
    await prefsReady;
    await controller.ask(chat.lastQuestion, effectiveSnapshot, hiddenIds);
  }

  let canReset = $derived(chat.messages.length > 0 || Boolean(chat.error) || chat.busy);
</script>

<section class="assistant">
  <header class="card head">
    <div class="head-title">
      <span class="spark"><Icon name="sparkles" size={18} /></span>
      <div>
        <h1>העוזר האקדמי</h1>
        <p>תעדוף מטלות קרובות לפי דחיפות ומועד ההגשה שלך ב־Moodle.</p>
      </div>
    </div>
    <button
      type="button"
      class="new-chat"
      disabled={!canReset}
      onclick={handleNewChat}
    >
      <Icon name="refresh" size={15} />
      שיחה חדשה
    </button>
  </header>

  <section class="card thread" aria-live="polite">
    {#if !chat.messages.length && !chat.busy}
      <div class="welcome">
        <span class="welcome-ic"><Icon name="sparkles" size={24} /></span>
        <h2>במה אוכל לעזור עכשיו?</h2>
        {#if snapshot}
          <p>בחר שאלה מהירה או כתוב שאלה חופשית כדי לקבל סדר עדיפויות למטלות שלך.</p>
        {:else}
          <p>עדיין לא יובאו מטלות מ־Moodle. אפשר לשאול כבר עכשיו או לחבר קודם את המודל.</p>
          <a class="connect-link" href="#/moodle">
            <Icon name="link" size={15} />
            חיבור ל־Moodle
          </a>
        {/if}

        <div class="quick-list" role="group" aria-label="שאלות מהירות">
          {#each QUICK_QUESTIONS as q (q.id)}
            <button
              type="button"
              class="quick-btn"
              disabled={chat.busy}
              onclick={() => void sendQuestion(q.question)}
            >
              <Icon name="sparkles" size={14} />
              {q.label}
            </button>
          {/each}
        </div>
      </div>
    {:else}
      <div class="quick-bar" role="group" aria-label="שאלות מהירות">
        {#each QUICK_QUESTIONS as q (q.id)}
          <button
            type="button"
            class="quick-btn small"
            disabled={chat.busy}
            onclick={() => void sendQuestion(q.question)}
          >
            {q.label}
          </button>
        {/each}
      </div>

      <div class="messages">
        {#each chat.messages as msg (msg.id)}
          {#if msg.role === 'user'}
            <article class="bubble user">
              <p>{msg.text}</p>
            </article>
          {:else}
            <article class="bubble bot">
              <p class="summary" class:chat-reply={msg.intent === 'chat'}>{msg.summary}</p>
              {#if isBackupAnswer(msg)}
                <span class="ai-tag backup"><Icon name="alert" size={12} /> תשובת גיבוי, ללא AI</span>
              {/if}
              {#if msg.intent === 'chat'}
                {#if msg.source === 'ai'}
                  <span class="ai-tag"><Icon name="sparkles" size={12} /> Gemini AI</span>
                {/if}
              {:else}
                {#if msg.study}
                  <!-- AB#191: the recommended study time; the assignment card below comes from the list -->
                  <div class="study-card">
                    <div class="lesson-top">
                      <span class="lesson-time">
                        <Icon name="clock" size={14} />
                        <bdi dir="ltr">{msg.study.start_time}–{msg.study.end_time}</bdi>
                      </span>
                      <div class="lesson-title">
                        <strong>{msg.study.weekday_label}</strong>
                        <small><bdi dir="ltr">{msg.study.date_display}</bdi></small>
                      </div>
                      <span class="pill upcoming">{msg.study.duration_display}</span>
                    </div>
                    <p class="study-plan">
                      הצעה ללימוד:
                      {#each msg.study.sessions as session, index (session.start_time)}
                        {index ? ', הפסקה, ' : ''}<bdi dir="ltr">{session.start_time}–{session.end_time}</bdi>
                      {/each}
                    </p>
                  </div>
                {/if}
                {#if msg.scheduleIsEmpty}
                  <p class="study-plan">
                    לא מצאתי שיעורים במערכת שלך לימים האלה, לכן כל השעות נחשבו פנויות.
                    <a class="connect-link" href="#/schedule">הוספת שיעורים</a>
                  </p>
                {/if}
                {#if msg.intent === 'schedule'}
                {#if msg.lessons.length}
                  <ol class="lesson-list">
                    {#each msg.lessons as lesson (`${lesson.id}-${lesson.date}-${lesson.start_time}`)}
                      <li class="lesson-card">
                        <div class="lesson-top">
                          <span class="lesson-time">
                            <Icon name="clock" size={14} />
                            <bdi dir="ltr">{lesson.start_time}–{lesson.end_time}</bdi>
                          </span>
                          <div class="lesson-title">
                            <strong>{lesson.course_name}</strong>
                            <small>{lesson.weekday_label} · <bdi dir="ltr">{lesson.date_display}</bdi></small>
                          </div>
                          {#if lesson.lesson_type && LESSON_TYPE_LABELS[lesson.lesson_type]}
                            <span class="pill neutral">{LESSON_TYPE_LABELS[lesson.lesson_type]}</span>
                          {/if}
                        </div>
                        <div class="lesson-room" class:unknown={!lesson.room}>
                          <Icon name="school" size={14} />
                          <span>{lesson.room_display}</span>
                        </div>
                      </li>
                    {/each}
                  </ol>
                {:else}
                  <a class="connect-link inline" href="#/schedule">
                    <Icon name="calendar" size={14} />
                    מעבר למערכת השעות
                  </a>
                {/if}
              {:else if msg.recommendations.length}
                <ol class="rec-list">
                  {#each msg.recommendations as rec (rec.id)}
                    {@const badge = URGENCY_META[rec.urgency] ?? URGENCY_META.no_due}
                    <li class="rec-card">
                      <div class="rec-top">
                        <span class="rank">#{rec.rank}</span>
                        <div class="rec-title">
                          <strong>{rec.name}</strong>
                          <small>{rec.course}</small>
                        </div>
                        <span class="pill {badge.tone}">{badge.label}</span>
                      </div>
                      <div class="rec-meta">
                        <span class="due">
                          <Icon name="calendar" size={13} />
                          <bdi dir="ltr">{rec.due_display}</bdi>
                        </span>
                        {#if rec.avg_hours != null}
                          <span class="hours">
                            <Icon name="clock" size={13} />
                            כ־{rec.avg_hours} שעות בממוצע
                          </span>
                        {/if}
                      </div>
                      <p class="reason">{rec.reason}</p>
                    </li>
                  {/each}
                </ol>
              {:else if !snapshot}
                <a class="connect-link inline" href="#/moodle">
                  <Icon name="link" size={14} />
                  חיבור ל־Moodle לייבוא מטלות
                </a>
              {/if}
              {/if}
            </article>
          {/if}
        {/each}

        {#if chat.busy}
          <article class="bubble bot loading-bubble" role="status">
            <span class="dot"></span>
            <span>מנתח את המטלות ומכין המלצה...</span>
          </article>
        {/if}
      </div>
    {/if}

    {#if chat.error}
      <div class="error-box" role="alert">
        <span><Icon name="alert" size={16} /> {chat.error}</span>
        {#if chat.lastQuestion}
          <button type="button" class="retry-btn" disabled={chat.busy} onclick={handleRetry}>
            נסה שוב
          </button>
        {/if}
      </div>
    {/if}
  </section>

  <form class="card composer" onsubmit={handleSubmit}>
    <label class="sr-only" for="assistant-input">שאלה לעוזר האקדמי</label>
    <input
      id="assistant-input"
      type="text"
      bind:value={draft}
      maxlength="600"
      placeholder="למשל: במה כדאי להתמקד השבוע?"
      disabled={chat.busy}
    />
    <button type="submit" class="btn-primary send-btn" disabled={chat.busy || !draft.trim()}>
      {chat.busy ? 'שולח...' : 'שליחה'}
    </button>
  </form>
</section>

<style>
  .assistant { display: grid; gap: 16px; max-width: 920px; margin: 0 auto; }

  .head {
    padding: 18px 20px;
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 12px;
    flex-wrap: wrap;
  }
  .head-title { display: flex; align-items: center; gap: 12px; min-width: 0; }
  .head-title h1 { font-size: 20px; font-weight: 800; color: var(--ink); }
  .head-title p { font-size: 13px; color: var(--muted); margin-top: 2px; }
  .spark {
    display: grid;
    place-items: center;
    width: 38px;
    height: 38px;
    border-radius: 11px;
    background: var(--green-tint);
    color: var(--green);
    flex-shrink: 0;
  }

  .new-chat {
    display: inline-flex;
    align-items: center;
    gap: 6px;
    padding: 9px 14px;
    border-radius: 10px;
    border: 1px solid var(--border);
    background: #fff;
    color: var(--ink);
    font: inherit;
    font-size: 13.5px;
    font-weight: 600;
    cursor: pointer;
  }
  .new-chat:hover:not(:disabled) { background: var(--green-tint); border-color: var(--green); color: var(--green); }
  .new-chat:disabled { opacity: 0.45; cursor: not-allowed; }

  .thread { padding: 20px; min-height: 380px; display: flex; flex-direction: column; gap: 16px; }

  .welcome {
    margin: auto;
    max-width: 480px;
    text-align: center;
    display: grid;
    justify-items: center;
    gap: 10px;
    padding: 20px 8px;
  }
  .welcome-ic {
    display: grid;
    place-items: center;
    width: 52px;
    height: 52px;
    border-radius: 16px;
    background: var(--green-tint);
    color: var(--green);
  }
  .welcome h2 { font-size: 18px; font-weight: 700; color: var(--ink); }
  .welcome p { font-size: 14px; color: var(--muted); line-height: 1.5; }

  .quick-list, .quick-bar { display: flex; flex-wrap: wrap; gap: 8px; justify-content: center; }
  .quick-bar { justify-content: flex-start; padding-bottom: 8px; border-bottom: 1px solid var(--border); }
  .quick-btn {
    display: inline-flex;
    align-items: center;
    gap: 6px;
    padding: 10px 14px;
    border-radius: 999px;
    border: 1px solid var(--green);
    background: var(--green-tint);
    color: var(--green);
    font: inherit;
    font-size: 13.5px;
    font-weight: 600;
    cursor: pointer;
  }
  .quick-btn.small { padding: 6px 12px; font-size: 12.5px; }
  .quick-btn:hover:not(:disabled) { background: var(--green); color: #fff; }
  .quick-btn:disabled { opacity: 0.5; cursor: not-allowed; }

  .messages { display: grid; gap: 14px; }
  .bubble { padding: 14px 16px; border-radius: 14px; display: grid; gap: 12px; }
  .bubble.user {
    justify-self: start;
    background: var(--green);
    color: #fff;
    max-width: min(85%, 560px);
    font-weight: 500;
  }
  .bubble.bot {
    background: #f7f9f6;
    border: 1px solid var(--border);
    color: var(--ink);
  }
  .summary { font-weight: 600; line-height: 1.55; }
  .summary.chat-reply { font-weight: 400; white-space: pre-line; }
  .ai-tag {
    justify-self: start;
    display: inline-flex;
    align-items: center;
    gap: 4px;
    font-size: 11.5px;
    font-weight: 600;
    color: var(--green);
    background: var(--green-tint);
    padding: 2px 8px;
    border-radius: 999px;
  }
  .ai-tag.backup { background: #fdf0db; color: #9a5b13; }

  .rec-list { list-style: none; display: grid; gap: 10px; padding: 0; margin: 0; }
  .rec-card {
    background: #fff;
    border: 1px solid var(--border);
    border-radius: 12px;
    padding: 12px 14px;
    display: grid;
    gap: 8px;
  }
  .rec-top { display: flex; align-items: flex-start; gap: 10px; }
  .rank {
    display: inline-grid;
    place-items: center;
    min-width: 28px;
    height: 28px;
    border-radius: 8px;
    background: var(--green-tint);
    color: var(--green);
    font-weight: 800;
    font-size: 13px;
    flex-shrink: 0;
  }
  .rec-title { flex: 1; min-width: 0; display: grid; gap: 2px; }
  .rec-title strong { font-size: 15px; color: var(--ink); word-break: break-word; }
  .rec-title small { font-size: 12.5px; color: var(--muted); }

  .pill {
    font-size: 11.5px;
    font-weight: 700;
    padding: 3px 9px;
    border-radius: 999px;
    white-space: nowrap;
  }
  .pill.critical { background: #fdeaea; color: #a61e22; }
  .pill.urgent { background: #fdf0db; color: #9a5b13; }
  .pill.overdue { background: #f8e3e9; color: #8c2443; }
  .pill.upcoming { background: var(--green-soft); color: #245740; }
  .pill.neutral { background: #eef1ed; color: #5b665d; }

  .rec-meta { display: flex; flex-wrap: wrap; gap: 12px; font-size: 12.5px; color: var(--muted); }
  .due, .hours { display: inline-flex; align-items: center; gap: 5px; }
  .reason { font-size: 13.5px; color: var(--ink); line-height: 1.5; }

  .lesson-list { list-style: none; display: grid; gap: 10px; padding: 0; margin: 0; }
  .lesson-card {
    background: #fff;
    border: 1px solid var(--border);
    border-radius: 12px;
    padding: 12px 14px;
    display: grid;
    gap: 8px;
  }
  .lesson-top { display: flex; align-items: flex-start; gap: 10px; flex-wrap: wrap; }
  .lesson-time {
    display: inline-flex;
    align-items: center;
    gap: 5px;
    padding: 4px 10px;
    border-radius: 8px;
    background: var(--green-tint);
    color: var(--green);
    font-weight: 700;
    font-size: 13px;
    white-space: nowrap;
  }
  .lesson-title { flex: 1; min-width: 140px; display: grid; gap: 2px; }
  .lesson-title strong { font-size: 15px; color: var(--ink); }
  .lesson-title small { font-size: 12.5px; color: var(--muted); }
  .lesson-room { display: inline-flex; align-items: center; gap: 6px; font-size: 13px; color: var(--ink); font-weight: 500; }
  .lesson-room.unknown { color: var(--muted); font-style: italic; }

  .study-card {
    background: #fff;
    border: 1px solid var(--green);
    border-radius: 12px;
    padding: 12px 14px;
    display: grid;
    gap: 8px;
  }
  .study-plan { font-size: 13.5px; color: var(--ink); line-height: 1.5; }

  .loading-bubble {
    display: inline-flex;
    align-items: center;
    gap: 10px;
    color: var(--muted);
    font-size: 14px;
  }
  .dot {
    width: 10px;
    height: 10px;
    border-radius: 50%;
    background: var(--green);
    animation: pulse 1s infinite ease-in-out;
  }
  @keyframes pulse { 0%, 100% { opacity: 0.35; } 50% { opacity: 1; } }

  .error-box {
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 10px;
    flex-wrap: wrap;
    padding: 12px 14px;
    border-radius: 10px;
    background: #fdeaea;
    color: #8f1d21;
    font-size: 13.5px;
    font-weight: 500;
  }
  .error-box span { display: inline-flex; align-items: center; gap: 6px; }
  .retry-btn {
    padding: 6px 12px;
    border-radius: 8px;
    border: 1px solid #8f1d21;
    background: #fff;
    color: #8f1d21;
    font: inherit;
    font-size: 13px;
    font-weight: 600;
    cursor: pointer;
  }

  .connect-link {
    display: inline-flex;
    align-items: center;
    gap: 6px;
    color: var(--green);
    font-weight: 600;
    font-size: 13.5px;
    text-decoration: none;
  }
  .connect-link:hover { text-decoration: underline; }
  .connect-link.inline { justify-self: start; }

  .composer {
    padding: 12px;
    display: flex;
    gap: 10px;
    align-items: center;
  }
  .composer input {
    flex: 1;
    min-width: 0;
    min-height: 44px;
    padding: 0 14px;
    border-radius: 10px;
    border: 1px solid var(--border);
    font: inherit;
    font-size: 14.5px;
    color: var(--ink);
    background: #fff;
  }
  .composer input:focus { outline: 2px solid var(--green); border-color: var(--green); }
  .send-btn { min-height: 44px; padding: 0 18px; white-space: nowrap; }

  .sr-only {
    position: absolute;
    width: 1px;
    height: 1px;
    overflow: hidden;
    clip: rect(0, 0, 0, 0);
    white-space: nowrap;
  }

  @media (max-width: 600px) {
    .head { padding: 14px; }
    .thread { padding: 14px; min-height: 300px; }
    .composer { flex-direction: column; align-items: stretch; }
    .send-btn { width: 100%; }
  }
</style>
