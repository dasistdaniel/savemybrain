<script lang="ts">
  import { onMount } from 'svelte'
  import { api, MONATE, type GeschichteKurz } from '../lib/api'
  import { zustand } from '../lib/zustand.svelte'

  let geschichten = $state<GeschichteKurz[] | null>(null)

  onMount(async () => {
    geschichten = await api.geschichten()
  })

  // Filter steht in der Adresse, z. B. #/zeitleiste?tag=Opa, damit Links aus Geschichten funktionieren
  const filter = $derived.by(() => {
    const q = new URLSearchParams(zustand.route.split('?')[1] ?? '')
    return { kategorie: q.get('kategorie'), tag: q.get('tag') }
  })

  function link(art: 'kategorie' | 'tag', wert: string) {
    return filter[art] === wert ? '#/zeitleiste' : `#/zeitleiste?${art}=${encodeURIComponent(wert)}`
  }

  const kategorien = $derived([...new Set((geschichten ?? []).map((g) => g.kategorie).filter((k): k is string => !!k))])

  const haeufigeTags = $derived.by(() => {
    const z = new Map<string, number>()
    for (const g of geschichten ?? []) for (const t of g.tags) z.set(t, (z.get(t) ?? 0) + 1)
    return [...z.entries()].sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0])).slice(0, 15).map(([t]) => t)
  })

  const gefiltert = $derived(
    (geschichten ?? []).filter(
      (g) => (!filter.kategorie || g.kategorie === filter.kategorie) && (!filter.tag || g.tags.includes(filter.tag))
    )
  )

  const gruppen = $derived.by(() => {
    const g = new Map<string, GeschichteKurz[]>()
    for (const x of gefiltert) {
      const k = x.passiert ? x.passiert.slice(0, 4) : 'ohne Datum'
      if (!g.has(k)) g.set(k, [])
      g.get(k)!.push(x)
    }
    return [...g.entries()]
  })

  function monat(p: string | null) {
    return p && p.length >= 7 ? MONATE[Number(p.slice(5, 7)) - 1] : ''
  }
</script>

<h1>Zeitleiste</h1>

{#if geschichten === null}
  <p class="leise">Lädt …</p>
{:else if geschichten.length === 0}
  <section class="karte">
    <p>Noch keine Geschichten. Fang mit der <a href="#/">Frage des Tages</a> an.</p>
  </section>
{:else}
  {#if kategorien.length || haeufigeTags.length}
    <div class="chips filter">
      {#each kategorien as k (k)}
        <a class="chip kategorie" class:an={filter.kategorie === k} href={link('kategorie', k)}>{k}</a>
      {/each}
      {#each haeufigeTags as t (t)}
        <a class="chip" class:an={filter.tag === t} href={link('tag', t)}>{t}</a>
      {/each}
      {#if filter.tag && !haeufigeTags.includes(filter.tag)}
        <a class="chip an" href="#/zeitleiste">{filter.tag}</a>
      {/if}
    </div>
  {/if}
  <p class="leise">
    {gefiltert.length} {gefiltert.length === 1 ? 'Geschichte' : 'Geschichten'}
    {#if filter.kategorie || filter.tag}
      · <a href="#/zeitleiste">alle zeigen</a>
    {/if}
  </p>
  {#each gruppen as [jahr, liste] (jahr)}
    <section class="jahr">
      <h2>{jahr}</h2>
      {#each liste as g (g.id)}
        <a class="karte eintrag" class:mitbild={g.titelbild} href="#/geschichte/{g.id}">
          {#if g.titelbild}<img class="titelbild" src={g.titelbild} alt="" loading="lazy" />{/if}
          <span class="titel">{g.titel}</span>
          <span class="leise klein">
            {monat(g.passiert)}{monat(g.passiert) ? ' · ' : ''}{g.n_aufnahmen}
            {g.n_aufnahmen === 1 ? 'Aufnahme' : 'Aufnahmen'}
            {#if g.kategorie}· {g.kategorie}{/if}
          </span>
          {#if g.tags.length}
            <span class="leise klein">{g.tags.map((t) => '#' + t).join('  ')}</span>
          {/if}
        </a>
      {/each}
    </section>
  {/each}
{/if}

<style>
  .eintrag.mitbild {
    position: relative;
    padding-left: 5.6rem;
    min-height: 4.4rem;
    justify-content: center;
  }
  .titelbild {
    position: absolute;
    left: 0.6rem;
    top: 50%;
    transform: translateY(-50%);
    width: 4.2rem;
    height: 4.2rem;
    object-fit: cover;
    border-radius: 8px;
  }
  .filter {
    margin-bottom: 0.5rem;
  }
  .jahr h2 {
    font-size: 1.1rem;
    color: var(--akzent);
    margin: 1.5rem 0 0.5rem;
    border-bottom: 1px solid var(--linie);
    padding-bottom: 0.25rem;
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
