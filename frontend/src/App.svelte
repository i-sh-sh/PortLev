<!-- Simple hash routing. Feature pages live in src/pages/, frames in src/components/. -->
<script>
  import { onMount, untrack } from 'svelte';
  import { portalData, initializePortalData } from './lib/portalData.svelte.js';
  import { apiGet } from './lib/api.js';
  import { session } from './lib/session.svelte.js';
  import { hasMoodleHandoff } from './lib/moodleHandoff.js';
  import Shell from './components/Shell.svelte';
  import Register from './pages/Register.svelte';
  import Login from './pages/Login.svelte';
  import MoodleConnect from './pages/MoodleConnect.svelte';
  import MoodleWelcome from './pages/MoodleWelcome.svelte';
  import Dashboard from './pages/Dashboard.svelte';
  import Schedule from './pages/Schedule.svelte';
  import Assistant from './pages/Assistant.svelte';
  import MoodleAssignments from './components/MoodleAssignments.svelte';

  // Public screens: full-page, no sidebar.
  const publicPages = {
    '#/login': Login,
    '#/register': Register,
  };
  // Full-page steps for a logged-in user, without the sidebar: the Moodle step after register.
  const stepPages = {
    '#/welcome': MoodleWelcome,
  };
  // Internal pages: inside the sidebar frame, and only for a logged-in user (#93).
  const internalPages = {
    '#/dashboard': { page: Dashboard, title: 'לוח הבקרה' },
    '#/schedule': { page: Schedule, title: 'המערכת שלי' },
    '#/assignments': { page: MoodleAssignments, title: 'מטלות והגשות', props: { filterable: true } },
    '#/assistant': { page: Assistant, title: 'העוזר האקדמי' },
    '#/moodle': { page: MoodleConnect, title: 'חיבור ל-Moodle' },
  };

  let hash = $state(window.location.hash || '#/');
  let backend = $state('בודק...');

  $effect(() => {
    const uid = session.user?.uid;
    if (uid) untrack(() => { void initializePortalData(uid); });
  });

  onMount(async () => {
    window.addEventListener('hashchange', () => (hash = window.location.hash || '#/'));
    try {
      const res = await apiGet('/api/health');
      backend = res.status === 'ok' ? 'מחובר' : 'תקלה';
    } catch {
      backend = 'לא זמין';
    }
  });

  // Where each address should really go, once we know if someone is logged in.
  // Logged-out visitors, including after logout and the Back button (#95), go to login;
  // logged-in users skip the login screen.
  let target = $derived.by(() => {
    if (!session.ready) return null;
    if (publicPages[hash]) {
      if (!session.user || hash !== '#/login') return hash;
      // A login with the optional Moodle field goes straight to the Moodle page.
      return hasMoodleHandoff() ? '#/moodle' : '#/dashboard';
    }
    if (internalPages[hash] || stepPages[hash]) return session.user ? hash : '#/login';
    return session.user ? '#/dashboard' : '#/login';
  });

  $effect(() => {
    if (target && target !== hash) window.location.replace(target);
  });

  let internal = $derived(target === hash ? internalPages[hash] : null);
  let PublicPage = $derived(target === hash ? publicPages[hash] ?? stepPages[hash] : null);
</script>

{#if internal}
  <Shell {hash} {backend} title={internal.title}>
    {#if portalData.uid === session.user?.uid && portalData.initialized}
    {#key session.user.uid}
    <internal.page {...internal.props} />
    {/key}
    {:else}<div class="initial-loading" role="status">מכין את הנתונים שלך…</div>{/if}
  </Shell>
{:else if PublicPage}
  <PublicPage />
{:else}
  <div class="loading" aria-live="polite">טוען...</div>
{/if}

<style>
  .loading { min-height: 100vh; display: grid; place-items: center; color: var(--muted); }
  .initial-loading { padding: 48px 16px; text-align: center; color: var(--muted); }
</style>
