<script lang="ts">
  /** Namen als Chips eingeben, mit Vorschlägen aus schon bekannten Namen. */
  import Plus from '@lucide/svelte/icons/plus'
  import X from '@lucide/svelte/icons/x'
  type Props = { titel: string; werte: string[]; bekannt: string[]; platzhalter?: string }
  let { titel, werte = $bindable(), bekannt, platzhalter = '' }: Props = $props()

  let eingabe = $state('')

  const vorschlaege = $derived(
    eingabe.trim()
      ? bekannt
          .filter((t) => !werte.some((x) => x.toLowerCase() === t.toLowerCase()))
          .filter((t) => t.toLowerCase().includes(eingabe.trim().toLowerCase()))
          .slice(0, 8)
      : []
  )

  function dazu(t: string) {
    const neu = t.replace(/\s+/g, ' ').trim().slice(0, 60)
    if (neu && !werte.some((x) => x.toLowerCase() === neu.toLowerCase())) werte = [...werte, neu]
    eingabe = ''
  }

  function taste(e: KeyboardEvent) {
    if (e.key === 'Enter' || e.key === ',') {
      e.preventDefault()
      eingabe.split(',').forEach(dazu)
    } else if (e.key === 'Backspace' && !eingabe && werte.length) {
      werte = werte.slice(0, -1)
    }
  }
</script>

<div class="feld">
  <span class="name">{titel}</span>
  {#if werte.length}
    <div class="chips">
      {#each werte as t (t)}
        <button type="button" class="chip an" onclick={() => (werte = werte.filter((x) => x !== t))} aria-label="{t} entfernen">
          {t} <X size={15} />
        </button>
      {/each}
    </div>
  {/if}
  <input
    bind:value={eingabe}
    onkeydown={taste}
    onblur={() => eingabe.split(',').forEach(dazu)}
    placeholder={platzhalter}
    maxlength="200"
    enterkeyhint="done"
  />
  {#if vorschlaege.length}
    <div class="chips">
      {#each vorschlaege as t (t)}
        <button type="button" class="chip" onmousedown={(e) => e.preventDefault()} onclick={() => dazu(t)}><Plus size={15} /> {t}</button>
      {/each}
    </div>
  {/if}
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
</style>
