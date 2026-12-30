<script>
  import Shell from '../../src/components/Shell.svelte';
  import Schedule from '../../src/pages/Schedule.svelte';
  import { weekStart } from '../fixtures/scheduleDisplay.js';
</script>

<Shell hash="#/schedule" title="המערכת שלי" backend="נתוני בדיקה">
  <Schedule {weekStart} />
</Shell>
