<script lang="ts">
  /** Wer darf das sehen: niemand, alle oder einzelne aus der Familie. */
  import type { Zugang } from '../lib/api'

  type Props = { zugaenge: Zugang[]; freigabe: string; fuer: number[] }
  let { zugaenge, freigabe = $bindable(), fuer = $bindable() }: Props = $props()
  const gruppe = $props.id()
</script>

<fieldset>
  <legend>Wer darf das sehen?</legend>
  <label class="haken"><input type="radio" name={gruppe} value="privat" bind:group={freigabe} /> <span>Nur ich</span></label>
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
  .personen {
    margin-left: 2rem;
  }
</style>
