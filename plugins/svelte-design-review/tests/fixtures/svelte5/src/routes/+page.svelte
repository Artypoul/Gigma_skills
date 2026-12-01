<script lang="ts">
  import { onMount, tick } from 'svelte';
  let ready = $state(false);
  let open = $state(false);
  let closeButton = $state<HTMLButtonElement>();
  let openButton = $state<HTMLButtonElement>();
  onMount(() => {
    const timer = setTimeout(() => { ready = true; }, 350);
    return () => clearTimeout(timer);
  });
  async function show() { open = true; await tick(); closeButton?.focus(); }
  async function hide() { open = false; await tick(); openButton?.focus(); }
</script>

<svelte:head><title>Svelte 5 design review fixture</title></svelte:head>
<main data-review-ready={ready ? 'yes' : undefined}>
  <h1>Responsive review fixture</h1>
  <section class="grid" aria-label="Review states">
    <article><h2>Long content</h2><p>Long_label_without_spaces_that_must_wrap_instead_of_overflowing_the_shared_layout</p></article>
    <article><h2>Empty state</h2><p>No items yet.</p></article>
    <article><h2>Error state</h2><p role="status">Example recoverable error.</p></article>
  </section>
  <button bind:this={openButton} onclick={show}>Open details</button>
  {#if open}
    <dialog open aria-label="Fixture details"><p>Disposable fixture modal content.</p>
      <button bind:this={closeButton} onclick={hide}>Close details</button>
    </dialog>
  {/if}
</main>
<style>
  :global(body) { margin: 0; font-family: system-ui, sans-serif; }
  main { max-width: 64rem; margin-inline: auto; padding: 16px; }
  .grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 14rem), 1fr)); gap: 12px; }
  article { min-width: 0; border: 1px solid #bbb; padding: 12px; overflow-wrap: anywhere; }
  button { margin-block: 16px; min-height: 44px; }
  button:focus-visible { outline: 3px solid #174b9b; }
  dialog { max-width: calc(100% - 48px); }
</style>
