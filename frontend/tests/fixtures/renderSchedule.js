// Load renderer and components through the same Vite module graph so they share
// Svelte's render context (rather than mixing bundled and Node runtime copies).
export { render } from 'svelte/server';
export { default as Schedule } from '../../src/pages/Schedule.svelte';
export { default as Content } from '../../src/components/ScheduleLessonContent.svelte';
