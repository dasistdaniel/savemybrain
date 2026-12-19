<script lang="ts">
  import { MONATE } from '../lib/api'

  type Props = { wert: string | null }
  let { wert = $bindable() }: Props = $props()

  let jahr = $state(wert?.slice(0, 4) ?? '')
  let monat = $state(wert && wert.length >= 7 ? wert.slice(5, 7) : '')

  $effect(() => {
    const j = String(jahr).trim()
    wert = /^\d{4}$/.test(j) ? (monat ? `${j}-${monat}` : j) : null
  })
</script>

<div class="wann">
  <input
    type="number"
    inputmode="numeric"
    min="1900"
    max="2100"
    placeholder="Jahr"
    bind:value={jahr}
    aria-label="Jahr"
  />
  <select bind:value={monat} aria-label="Monat" disabled={!/^\d{4}$/.test(String(jahr))}>
    <option value="">Monat (optional)</option>
    {#each MONATE as m, i}
      <option value={String(i + 1).padStart(2, '0')}>{m}</option>
    {/each}
  </select>
</div>

<style>
  .wann {
    display: flex;
    gap: 0.5rem;
  }
  input {
    width: 7rem;
  }
  select {
    flex: 1;
  }
</style>
