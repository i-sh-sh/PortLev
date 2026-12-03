<!-- Start screen + simple hash routing. Feature pages live in src/pages/. -->
<script>
  import { onMount } from 'svelte';
  import { apiGet } from './lib/api.js';
  import Register from './pages/Register.svelte';
  import Login from './pages/Login.svelte';
  import MoodleConnect from './pages/MoodleConnect.svelte';
  import Dashboard from './pages/Dashboard.svelte';

  const pages = {
    '#/register': Register,
    '#/login': Login,
    '#/moodle': MoodleConnect,
    '#/dashboard': Dashboard,
  };

  let hash = $state(window.location.hash);
  let backend = $state('בודק...');

  onMount(async () => {
    window.addEventListener('hashchange', () => (hash = window.location.hash));
    try {
      const res = await apiGet('/api/health');
      backend = res.status === 'ok' ? 'מחובר' : 'תקלה';
    } catch {
      backend = 'לא זמין';
    }
  });

  let Page = $derived(pages[hash]);
</script>

<main>
  <h1>PortLev</h1>
  <nav>
    <a href="#/">ראשי</a>
    <a href="#/register">הרשמה</a>
    <a href="#/login">כניסה</a>
    <a href="#/moodle">חיבור למודל</a>
    <a href="#/dashboard">לוח בקרה</a>
  </nav>

  {#if Page}
    <Page />
  {:else}
    <p>מצב השרת: <strong>{backend}</strong></p>
  {/if}
</main>
