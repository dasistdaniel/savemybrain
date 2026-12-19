<script lang="ts">
  import { api, eintragLink, type VerzeichnisArt, type VerzeichnisZeile } from '../lib/api'

  type Props = { art: VerzeichnisArt }
  let { art }: Props = $props()

  let liste = $state<VerzeichnisZeile[] | null>(null)
  let fehler = $state('')
  let suche = $state('')

  $effect(() => {
    const a = art
    liste = null
    api.verzeichnis(a).then(
      (l) => (liste = l),
      (e) => (fehler = (e as Error).message)
    )
  })

  const gefiltert = $derived(
    (liste ?? []).filter((e) => {
      const s = suche.trim().toLowerCase()
      return !s || [e.name, ...e.auch, e.beziehung ?? ''].some((x) => x.toLowerCase().includes(s))
    })
  )

  function zusatz(e: VerzeichnisZeile) {
    return [e.beziehung, e.lebensdaten, e.auch.length ? `auch: ${e.auch.join(', ')}` : ''].filter(Boolean).join(' · ')
  }
</script>

<div class="reiter">
  <a href="#/personen" class:an={art === 'personen'}>Personen</a>
  <a href="#/orte" class:an={art === 'orte'}>Orte</a>
</div>

{#if fehler}
  <p class="fehler">{fehler}</p>
{:else if !liste}
  <p class="leise">…</p>
{:else if !liste.length}
  <p class="leise">
    {art === 'personen' ? 'Noch keine Personen.' : 'Noch keine Orte.'} Nach dem Abschreiben erkennt der PC, wer und welche Orte in
    deinen Geschichten vorkommen. Du kannst sie auch selbst in einer Geschichte unter „bearbeiten“ eintragen.
  </p>
{:else}
  {#if liste.length > 8}
    <input class="suche" bind:value={suche} placeholder="Suchen …" type="search" />
  {/if}
  {#each gefiltert as e (e.name)}
    <a class="karte eintrag" href={eintragLink(art, e.name)}>
      <span class="titel">{art === 'personen' ? '👤' : '📍'} {e.name}</span>
      {#if zusatz(e)}<span class="leise klein">{zusatz(e)}</span>{/if}
      <span class="leise klein">{e.n === 1 ? '1 Geschichte' : `${e.n} Geschichten`}</span>
    </a>
  {/each}
  <p class="leise klein">
    Doppelt drin, etwa „Mama“ und „Mutter“? Auf der Seite des einen Namens „Zusammenführen“ wählen.
  </p>
{/if}

<style>
  .reiter {
    display: flex;
    gap: 0.5rem;
    margin-bottom: 1rem;
  }
  .reiter a {
    padding: 0.35rem 1rem;
    border-radius: 999px;
    border: 1px solid var(--linie);
    text-decoration: none;
    color: var(--text-2);
    font-weight: 600;
  }
  .reiter a.an {
    background: var(--akzent);
    border-color: var(--akzent);
    color: #fff;
  }
  .suche {
    width: 100%;
    box-sizing: border-box;
    margin-bottom: 0.8rem;
  }
  .eintrag {
    display: flex;
    flex-direction: column;
    gap: 0.2rem;
    text-decoration: none;
    color: inherit;
    margin-bottom: 0.5rem;
    padding: 0.8rem 1rem;
  }
  .titel {
    font-weight: 600;
  }
</style>
