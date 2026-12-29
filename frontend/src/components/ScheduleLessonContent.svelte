<script>
  import { onMount } from 'svelte';

  let { name, room, kind } = $props();
  let box;
  let content;

  function fitText() {
    if (!box?.isConnected || !content || !box.clientWidth || !box.clientHeight) return;
    // Measure the complete text, including wrapped course and building names.
    // Keep the largest font that fits the actual card in both dimensions.
    let smallest = 0.5;
    let largest = 28;
    for (let step = 0; step < 9; step++) {
      const size = (smallest + largest) / 2;
      content.style.fontSize = `${size}px`;
      const fits = content.scrollHeight <= box.clientHeight && content.scrollWidth <= box.clientWidth;
      if (fits) smallest = size;
      else largest = size;
    }
    content.style.fontSize = `${smallest}px`;
  }

  $effect(() => {
    void name;
    void room;
    void kind;
    fitText();
  });

  onMount(() => {
    const observer = new ResizeObserver(fitText);
    observer.observe(box);
    void document.fonts.ready.then(fitText);
    return () => observer.disconnect();
  });
</script>

<div class="fit-box" bind:this={box}>
  <div class="lesson-content" bind:this={content}>
    <strong>{name}</strong>
    <span class="room">{room ? `בניין: ${room}` : 'בניין לא צוין'}</span>
    {#if kind}<span class="kind">{kind === 'practice' ? 'תרגול' : 'הרצאה'}</span>{/if}
  </div>
</div>

<style>
  .fit-box { position: absolute; top: 5%; bottom: 5%; inset-inline: 6px; display: flex; align-items: center; min-width: 0; }
  .lesson-content { width: 100%; display: flex; flex-direction: column; gap: .18em; font-size: 13px; line-height: 1.18; overflow-wrap: anywhere; text-align: center; }
  strong { font-weight: 750; }
  .room { font-size: .85em; }
  .kind { font-size: .8em; align-self: center; border-radius: .3em; padding: .06em .45em; background: #ffffff88; font-weight: 600; }
</style>
