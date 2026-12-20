<script lang="ts">
  import MapPin from '@lucide/svelte/icons/map-pin'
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

  // „Oma Gerda“ → G, damit nicht alle Großeltern gleich aussehen
  function anfang(name: string) {
    return (name.trim().split(/\s+/).at(-1) ?? '').charAt(0).toUpperCase()
  }

  function zusatz(e: VerzeichnisZeile) {
    return [e.beziehung, e.lebensdaten, e.auch.length ? `auch: ${e.auch.join(', ')}` : ''].filter(Boolean).join(' · ')
  }
</script>

<h1>Menschen und Orte</h1>

<div class="reiter">
  <a href="#/personen" class:an={art === 'personen'}>Menschen</a>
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
    <a class="zeile" href={eintragLink(art, e.name)}>
      <span class="bild" aria-hidden="true">
        {#if art === 'personen'}{anfang(e.name)}{:else}<MapPin size={20} />{/if}
      </span>
      <span class="name">
        <span class="titel">{e.name}</span>
        {#if zusatz(e)}<span class="leise klein">{zusatz(e)}</span>{/if}
      </span>
      <span class="leise klein">{e.n === 1 ? '1 Geschichte' : `${e.n} Geschichten`}</span>
    </a>
  {/each}
  <p class="leise klein">
    Doppelt drin, etwa „Mama“ und „Mutter“? Auf der Seite des einen Namens „Zusammenführen“ wählen.
  </p>
{/if}

<style>
  .reiter {
    display: inline-flex;
    background: var(--karte-2);
    border-radius: 999px;
    padding: 4px;
    margin-bottom: 1rem;
  }
  .reiter a {
    padding: 0.4rem 1.3rem;
    border-radius: 999px;
    text-decoration: none;
    color: var(--text-2);
  }
  .reiter a.an {
    background: var(--karte);
    color: var(--text);
    font-weight: 600;
  }
  .suche {
    width: 100%;
    margin-bottom: 0.8rem;
  }
  .zeile {
    display: flex;
    align-items: center;
    gap: 0.9rem;
    padding: 0.8rem 0;
    border-bottom: 1px solid var(--linie);
    text-decoration: none;
    color: inherit;
  }
  .bild {
    flex: none;
    display: grid;
    place-items: center;
    width: 2.8rem;
    height: 2.8rem;
    border-radius: 50%;
    background: var(--karte-2);
    color: var(--akzent);
    font-family: var(--erzaehlschrift);
    font-size: 1.2rem;
  }
  .name {
    flex: 1;
    min-width: 0;
    display: flex;
    flex-direction: column;
  }
  .titel {
    font-weight: 600;
  }
</style>
