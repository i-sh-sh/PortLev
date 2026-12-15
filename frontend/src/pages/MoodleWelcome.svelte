<!-- עמית: שלב "חבר את Moodle" אחרי ההרשמה. אופציונלי: אפשר לדלג ולחבר אחר כך מהסרגל.
     ההרשמה (ישראל, #92) מעבירה לכאן (#/welcome) במקום ישר ללוח הבקרה.
     החיבור עצמו נמצא בדף #/moodle (אוראל, #65, #224). -->
<script>
  import AuthLayout from '../components/AuthLayout.svelte';
  import Icon from '../components/Icon.svelte';

  const gains = [
    { icon: 'school', text: 'הקורסים של הסמסטר נכנסים לבד' },
    { icon: 'tasks', text: 'מטלות ומועדי הגשה, בלי להקליד ידנית' },
    { icon: 'lock', text: 'קריאה בלבד: PortLev לא משנה כלום במודל' },
  ];
</script>

<AuthLayout mode="welcome" title="עוד צעד אחד: חיבור ל-Moodle" subtitle="החשבון נוצר. נחבר את המודל כדי שהקורסים והמטלות שלך יופיעו כאן.">
  <ul class="gains">
    {#each gains as g}
      <li><span class="ic"><Icon name={g.icon} size={16} /></span>{g.text}</li>
    {/each}
  </ul>

  <div class="actions">
    <a href="#/moodle" class="btn-primary">
      <Icon name="link" />חיבור עכשיו
    </a>
    <a href="#/dashboard" class="skip">דלג בינתיים</a>
  </div>

  <p class="note"><Icon name="info" size={16} />אפשר לחבר את המודל בכל רגע מהכפתור "חיבור ל-Moodle" בסרגל הצד.</p>
</AuthLayout>

<style>
  .gains { list-style: none; margin: 0; padding: 0; display: grid; gap: 8px; }
  .gains li { display: flex; align-items: center; gap: 10px; padding: 10px 12px; border-radius: 10px; background: #f7faf5; border: 1px solid #e6ece3; color: var(--ink); font-size: 14px; font-weight: 500; }
  .ic { display: grid; place-items: center; width: 30px; height: 30px; border-radius: 8px; background: var(--green-soft); color: #2e624c; flex: none; }
  .actions { display: grid; gap: 8px; }
  .skip { display: grid; place-items: center; min-height: 44px; border-radius: 12px; color: #4c6053; font-size: 14px; font-weight: 600; }
  .skip:hover { background: #f0f4ed; color: var(--ink); }
</style>
