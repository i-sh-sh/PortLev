<!-- אוראל + יהונתן: טוקן #65 #66 #76, קורסים #69, מטלות #71 #72 -->
<!-- TODO: token input, course selection, import. (Card styling only, עמית.) -->
<script>
  import Icon from '../components/Icon.svelte';
</script>

<section class="card box">
  <span class="ic"><Icon name="link" size={22} /></span>
  <h1>חיבור ל-Moodle</h1>
  <p>ייבוא הקורסים והמטלות מהמרכז האקדמי לב, בקריאה בלבד.</p>
  <p class="note"><Icon name="info" size={16} />בבנייה: אוראל + יהונתן (#65, #66, #69, #71, #72, #76)</p>
</section>

<style>
  .box { max-width: 560px; padding: 28px; display: grid; gap: 10px; justify-items: start; }
  .ic { display: grid; place-items: center; width: 46px; height: 46px; border-radius: 13px; background: var(--green-tint); color: var(--green); }
  h1 { font-size: 22px; font-weight: 800; color: var(--ink); }
  p { color: var(--muted); }
  .note { margin-top: 6px; }
</style>
