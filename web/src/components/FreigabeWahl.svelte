<script lang="ts">
  /** Wer darf das sehen: niemand, alle oder einzelne aus der Familie. */
  import { onMount } from 'svelte'
  import { api, type Zugang } from '../lib/api'
  import { zustand } from '../lib/zustand.svelte'

  type Props = { zugaenge: Zugang[]; freigabe: string; fuer: number[]; spaeter: boolean }
  let { zugaenge, freigabe = $bindable(), fuer = $bindable(), spaeter = $bindable() }: Props = $props()
  const gruppe = $props.id()
  const verwalter = $derived(zustand.ich?.verwalter ?? false)

  let brief = $state(true)
  onMount(() => {
    if (!verwalter) api.nachlass().then((n) => (brief = n.brief !== null), () => {})
  })
</script>

<fieldset>
  <legend>Wer darf das sehen?</legend>
  <label class="haken"><input type="radio" name={gruppe} value="privat" bind:group={freigabe} /> <span>{verwalter ? 'Niemand aus der Familie' : 'Nur ich'}</span></label>
  <label class="haken"><input type="radio" name={gruppe} value="familie" bind:group={freigabe} /> <span>Alle aus der Familie</span></label>
  {#if zugaenge.length}
    <label class="haken"><input type="radio" name={gruppe} value="personen" bind:group={freigabe} /> <span>Nur bestimmte Personen</span></label>
    {#if freigabe === 'personen'}
      <div class="personen">
        {#each zugaenge as z (z.id)}
          <label class="haken"><input type="checkbox" value={z.id} bind:group={fuer} /> <span>{z.name}</span></label>
        {/each}
        {#if !fuer.length}<p class="leise klein">Noch niemand ausgewählt.</p>{/if}
      </div>
    {/if}
  {/if}
  {#if !verwalter && freigabe !== 'privat'}
    <label class="haken spaeter"><input type="checkbox" bind:checked={spaeter} /> <span>Erst nach meinem Tod</span></label>
    {#if spaeter && !brief}
      <p class="leise klein">Dafür braucht es noch einen Nachlassbrief, siehe <a href="#/einstellungen/nachlass">Einstellungen → Nachlass</a>.</p>
    {/if}
  {/if}
</fieldset>

<style>
  fieldset {
    border: 0;
    padding: 0;
    margin: 1rem 0;
    min-width: 0;
  }
  legend {
    font-weight: 600;
    padding: 0;
  }
  label.haken {
    margin: 0.7rem 0;
    overflow-wrap: anywhere;
  }
  label.spaeter {
    margin-top: 1.2rem;
  }
  .personen {
    margin-left: 2rem;
  }
</style>
