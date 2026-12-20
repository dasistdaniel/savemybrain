<script lang="ts">
  import Plus from '@lucide/svelte/icons/plus'
  import X from '@lucide/svelte/icons/x'
  import { onMount } from 'svelte'
  import { api } from '../lib/api'

  type Props = { kategorie: string | null; tags: string[] }
  let { kategorie = $bindable(), tags = $bindable() }: Props = $props()

  let kategorien = $state<string[]>([])
  let bekannt = $state<string[]>([])
  let eingabe = $state('')

  onMount(async () => {
    try {
      const r = await api.kategorien()
      kategorien = r.kategorien
      bekannt = r.tags
    } catch {}
  })

  const vorschlaege = $derived(
    bekannt
      .filter((t) => !tags.some((x) => x.toLowerCase() === t.toLowerCase()))
      .filter((t) => !eingabe.trim() || t.toLowerCase().includes(eingabe.trim().toLowerCase()))
      .slice(0, 12)
  )

  function dazu(t: string) {
    const neu = t.replace(/#/g, ' ').replace(/\s+/g, ' ').trim()
    if (neu && !tags.some((x) => x.toLowerCase() === neu.toLowerCase())) tags = [...tags, neu]
  }

  function eingabeUebernehmen() {
    eingabe.split(',').forEach(dazu)
    eingabe = ''
  }

  function taste(e: KeyboardEvent) {
    if (e.key === 'Enter' || e.key === ',') {
      e.preventDefault()
      eingabeUebernehmen()
    } else if (e.key === 'Backspace' && !eingabe && tags.length) {
      tags = tags.slice(0, -1)
    }
  }
</script>

<div class="feld">
  <span class="name">Kategorie</span>
  <div class="chips">
    {#each kategorien as k}
      <button type="button" class="chip" class:an={kategorie === k} onclick={() => (kategorie = kategorie === k ? null : k)}>
        {k}
      </button>
    {/each}
  </div>
</div>

<div class="feld">
  <span class="name">Tags</span>
  {#if tags.length}
    <div class="chips">
      {#each tags as t (t)}
        <button type="button" class="chip an" onclick={() => (tags = tags.filter((x) => x !== t))} aria-label="{t} entfernen">
          {t} <X size={15} />
        </button>
      {/each}
    </div>
  {/if}
  <input
    bind:value={eingabe}
    onkeydown={taste}
    onblur={eingabeUebernehmen}
    placeholder="z. B. Opa, Urlaub, Hamburg"
    maxlength="200"
    enterkeyhint="done"
  />
  {#if vorschlaege.length}
    <div class="chips">
      {#each vorschlaege as t (t)}
        <button type="button" class="chip" onclick={() => dazu(t)}><Plus size={15} /> {t}</button>
      {/each}
    </div>
  {/if}
  <p class="leise klein">Leer lassen geht auch: Nach dem Abschreiben ordnet der PC die Geschichte selbst ein.</p>
</div>

<style>
  .feld {
    display: flex;
    flex-direction: column;
    gap: 0.45rem;
    margin: 0.9rem 0;
  }
  .name {
    font-weight: 600;
  }
  .feld p {
    margin: 0;
  }
</style>
