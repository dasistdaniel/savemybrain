<script lang="ts">
  import { MONATE } from '../lib/api'

  type Props = { wert: string | null }
  let { wert = $bindable() }: Props = $props()

  let jahr = $state(wert?.slice(0, 4) ?? '')
  let monat = $state(wert && wert.length >= 7 ? wert.slice(5, 7) : '')
  let tag = $state(wert && wert.length >= 10 ? wert.slice(8, 10) : '')

  const jahrOk = $derived(/^\d{4}$/.test(String(jahr).trim()))
  const tage = $derived(jahrOk && monat ? new Date(Number(jahr), Number(monat), 0).getDate() : 31)

  $effect(() => {
    const j = String(jahr).trim()
    // Ein Tag gilt nur mit Monat und nur, wenn es ihn in diesem Monat gibt
    const t = monat && tag && Number(tag) <= tage ? `-${tag}` : ''
    wert = jahrOk ? (monat ? `${j}-${monat}${t}` : j) : null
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
  <select bind:value={monat} aria-label="Monat" disabled={!jahrOk}>
    <option value="">Monat</option>
    {#each MONATE as m, i}
      <option value={String(i + 1).padStart(2, '0')}>{m.length > 4 ? m.slice(0, m === 'September' ? 4 : 3) + '.' : m}</option>
    {/each}
  </select>
  <select class="tag" bind:value={tag} aria-label="Tag" disabled={!jahrOk || !monat}>
    <option value="">Tag</option>
    {#each Array.from({ length: tage }, (_, i) => String(i + 1).padStart(2, '0')) as t}
      <option value={t}>{Number(t)}.</option>
    {/each}
  </select>
</div>

<style>
  .wann {
    display: flex;
    gap: 0.5rem;
  }
  input {
    width: 4.75rem;
  }
  select {
    flex: 1;
    min-width: 0;
  }
  select.tag {
    flex: 0 0 5rem;
  }
</style>
