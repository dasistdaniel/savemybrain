<script lang="ts">
  import { onMount } from 'svelte'
  import { api, type Anbieter, type KiStatus } from '../../lib/api'

  let stand = $state<KiStatus | null>(null)
  let fehler = $state('')

  onMount(async () => {
    try {
      stand = await api.kiStatus()
    } catch (e) {
      fehler = (e as Error).message
    }
  })

  function wo(a: Anbieter): string {
    if (a.art === 'lokal') return `auf dem Rechner des Abschreib-Dienstes (${a.geraet === 'cuda' ? 'Grafikkarte' : 'Prozessor'})`
    return a.host ?? '?'
  }

  const extern = $derived(!!(stand?.abschrift?.extern || stand?.ki?.extern))
  const zuletzt = $derived(stand?.zeit ? new Date(stand.zeit * 1000).toLocaleString('de-DE') : null)
</script>

<p class="leise">
  Welche Dienste deine Aufnahmen abschreiben und Nachfragen stellen. Einstellen lässt sich das in der .env des
  Abschreib-Dienstes.
</p>

{#if fehler}
  <p class="fehler">{fehler}</p>
{:else if stand && !stand.zeit}
  <p>Der Abschreib-Dienst hat sich seit dem letzten Neustart der App noch nicht gemeldet.</p>
{:else if stand}
  {#if extern}
    <p class="karte warnung">
      <strong>Deine Geschichten verlassen das Haus.</strong> Mindestens ein Dienst läuft bei einem fremden Anbieter.
      Geschichten, bei denen „KI-Nachfragen: nie“ eingestellt ist, schickt der Abschreib-Dienst nicht an ein fremdes
      Sprachmodell. Die Abschrift selbst geht bei einem fremden Anbieter aber für alle Aufnahmen hinaus.
    </p>
  {:else}
    <p class="karte">Alles bleibt bei dir: Abschrift und Sprachmodell laufen im eigenen Netz.</p>
  {/if}
  <dl>
    <dt>Abschrift</dt>
    <dd>
      {#if stand.abschrift}
        {stand.abschrift.modell} {wo(stand.abschrift)}
        {#if stand.abschrift.extern}<span class="marke">außer Haus</span>{/if}
      {:else}–{/if}
    </dd>
    <dt>Sprachmodell</dt>
    <dd>
      {#if stand.ki}
        {stand.ki.modell} auf {wo(stand.ki)}
        {#if stand.ki.extern}<span class="marke">außer Haus</span>{/if}
      {:else}aus (keine Kategorien, Personen/Orte und Nachfragen){/if}
    </dd>
  </dl>
  <p class="leise klein">Zuletzt gemeldet: {zuletzt}</p>
{/if}

<style>
  dl {
    display: grid;
    grid-template-columns: max-content 1fr;
    gap: 0.4rem 1rem;
  }
  dt {
    font-weight: 600;
  }
  dd {
    margin: 0;
  }
  .warnung {
    border-left: 4px solid var(--akzent);
  }
  .marke {
    margin-left: 0.4rem;
    padding: 0 0.4rem;
    border-radius: 0.3rem;
    background: var(--akzent);
    color: var(--hintergrund, #000);
    font-size: 0.8rem;
  }
</style>
