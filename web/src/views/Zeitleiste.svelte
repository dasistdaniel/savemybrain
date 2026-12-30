<script lang="ts">
  import SlidersHorizontal from '@lucide/svelte/icons/sliders-horizontal'
  import X from '@lucide/svelte/icons/x'
  import { onMount } from 'svelte'
  import { api, istTagebuch, MONATE, namenText, type GeschichteKurz, type Treffer } from '../lib/api'
  import { zustand } from '../lib/zustand.svelte'

  let filterOffen = $state(false)
  let geschichten = $state<GeschichteKurz[] | null>(null)

  onMount(async () => {
    geschichten = await api.geschichten()
  })

  // Zwei Zeitstrahlen: das Leben nach Jahren und das Tagebuch nach Monaten, Neues zuerst
  const tagebuch = $derived(zustand.route.startsWith('#/zeitleiste/tagebuch'))
  const basis = $derived(tagebuch ? '#/zeitleiste/tagebuch' : '#/zeitleiste')
  const alle = $derived((geschichten ?? []).filter((g) => istTagebuch(g.tags) === tagebuch))

  // Filter steht in der Adresse, z. B. #/zeitleiste?tag=Opa, damit Links aus Geschichten funktionieren
  const filter = $derived.by(() => {
    const q = new URLSearchParams(zustand.route.split('?')[1] ?? '')
    return { kategorie: q.get('kategorie'), tag: q.get('tag') }
  })

  // null: es wird nicht gesucht
  let treffer = $state<Record<string, Treffer> | null>(null)
  let suchfehler = $state('')

  $effect(() => {
    const text = zustand.suche.trim()
    suchfehler = ''
    if (text.length < 2) {
      treffer = null
      return
    }
    let veraltet = false
    const uhr = setTimeout(async () => {
      try {
        const t = await api.suchen(text)
        if (!veraltet) treffer = t
      } catch (e) {
        if (!veraltet) suchfehler = 'Suchen hat nicht geklappt: ' + (e as Error).message
      }
    }, 250)
    return () => {
      veraltet = true
      clearTimeout(uhr)
    }
  })

  function link(art: 'kategorie' | 'tag', wert: string) {
    return filter[art] === wert ? basis : `${basis}?${art}=${encodeURIComponent(wert)}`
  }

  const kategorien = $derived([...new Set(alle.map((g) => g.kategorie).filter((k): k is string => !!k))])

  const haeufigeTags = $derived.by(() => {
    const z = new Map<string, number>()
    for (const g of alle) for (const t of g.tags) if (!istTagebuch([t])) z.set(t, (z.get(t) ?? 0) + 1)
    return [...z.entries()].sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0])).slice(0, 15).map(([t]) => t)
  })

  const gefiltert = $derived(
    alle.filter(
      (g) =>
        (!filter.kategorie || g.kategorie === filter.kategorie) &&
        (!filter.tag || g.tags.includes(filter.tag)) &&
        (!treffer || g.id in treffer)
    )
  )

  // Beim Suchen soll nichts verschwinden, nur weil es auf dem anderen Zeitstrahl steht
  const drueben = $derived(
    treffer ? (geschichten ?? []).filter((g) => istTagebuch(g.tags) !== tagebuch && g.id in treffer!).length : 0
  )

  const gruppen = $derived.by(() => {
    const g = new Map<string, GeschichteKurz[]>()
    const liste = tagebuch
      ? [...gefiltert].sort((a, b) => (b.passiert ?? '').localeCompare(a.passiert ?? '') || b.erstellt.localeCompare(a.erstellt))
      : gefiltert
    for (const x of liste) {
      const jahr = x.passiert?.slice(0, 4)
      const k = !jahr ? 'ohne Datum' : tagebuch && monat(x.passiert) ? `${monat(x.passiert)} ${jahr}` : jahr
      if (!g.has(k)) g.set(k, [])
      g.get(k)!.push(x)
    }
    return [...g.entries()]
  })

  function fuerWen(g: GeschichteKurz) {
    if (g.freigabe === 'privat') return ''
    const wer = g.freigabe === 'familie' ? 'die Familie' : namenText(g.fuer.map((z) => z.name))
    return g.spaeter ? `nach meinem Tod für ${wer}` : `für ${wer}`
  }

  function wann(p: string | null) {
    if (!tagebuch) return monat(p)
    return p && p.length >= 10 ? `${Number(p.slice(8, 10))}. ${monat(p)}` : ''
  }

  function monat(p: string | null) {
    return p && p.length >= 7 ? MONATE[Number(p.slice(5, 7)) - 1] : ''
  }
</script>

<h1>Zeitleiste</h1>

<nav class="reiter" aria-label="Zeitstrahl">
  <a href="#/zeitleiste" class:an={!tagebuch} aria-current={!tagebuch ? 'page' : undefined}>Leben</a>
  <a href="#/zeitleiste/tagebuch" class:an={tagebuch} aria-current={tagebuch ? 'page' : undefined}>Tagebuch</a>
</nav>

{#if geschichten === null}
  <p class="leise">Lädt …</p>
{:else if geschichten.length === 0}
  <section class="karte">
    {#if zustand.ich?.verwalter}<p>Hier gibt es keine Geschichten.</p>
    {:else}<p>Noch keine Geschichten. Fang mit der <a href="#/">Frage des Tages</a> an.</p>{/if}
  </section>
{:else if tagebuch && alle.length === 0 && !treffer}
  <section class="karte">
    <p>Noch nichts im Tagebuch.{#if !zustand.ich?.verwalter} Tippe auf der <a href="#/">Startseite</a> auf „Ohne Frage erzählen“, dann landet die Aufnahme hier.{/if}</p>
  </section>
{:else}
  {@const mitFilter = kategorien.length > 0 || haeufigeTags.length > 0}
  <div class="zeit" class:mit-filter={mitFilter}>
  <div class="oben">
  <input class="suche" type="search" bind:value={zustand.suche} placeholder="In allen Geschichten suchen" aria-label="In allen Geschichten suchen" maxlength="200" />
  {#if suchfehler}<p class="fehler">{suchfehler}</p>{/if}
  <div class="leiste">
    <p class="leise" aria-live="polite">
      {gefiltert.length} {tagebuch ? (gefiltert.length === 1 ? 'Eintrag' : 'Einträge') : gefiltert.length === 1 ? 'Geschichte' : 'Geschichten'}{#if drueben}, <a href={tagebuch ? '#/zeitleiste' : '#/zeitleiste/tagebuch'}>{drueben} {tagebuch ? 'in der Zeitleiste' : 'im Tagebuch'}</a>{/if}
    </p>
    {#if mitFilter}
      <button class="umschalten" onclick={() => (filterOffen = !filterOffen)} aria-expanded={filterOffen}>
        <SlidersHorizontal size={18} /> Filtern
      </button>
    {/if}
  </div>
  </div>
  {#if mitFilter}
    <!-- Auf dem Handy hinter „Filtern“, auf großen Bildschirmen immer daneben -->
    <section class="karte filter" class:offen={filterOffen}>
      {#if kategorien.length}
        <h2>Lebensabschnitt</h2>
        <div class="chips">
          {#each kategorien as k (k)}
            <a class="chip kategorie" class:an={filter.kategorie === k} href={link('kategorie', k)}>{k}</a>
          {/each}
        </div>
      {/if}
      {#if haeufigeTags.length}
        <h2>Schlagworte</h2>
        <div class="chips">
          {#each haeufigeTags as t (t)}
            <a class="chip" class:an={filter.tag === t} href={link('tag', t)}>{t}</a>
          {/each}
        </div>
      {/if}
    </section>
  {/if}
  <div class="unten">
  {#if filter.kategorie || filter.tag}
    <p class="aktiv">
      <a class="chip an" href={basis} aria-label="Filter {filter.kategorie ?? filter.tag} entfernen">
        {filter.kategorie ?? filter.tag} <X size={16} />
      </a>
    </p>
  {/if}
  {#if treffer && !gefiltert.length && !drueben}
    <p class="leise nichts">
      Nichts gefunden{filter.kategorie || filter.tag ? ' mit diesem Filter' : ''}. Manchmal schreibt der PC einen Namen anders, als du ihn kennst.
    </p>
  {/if}
  {#each gruppen as [jahr, liste] (jahr)}
    <section class="jahr" class:monate={tagebuch}>
      <h2>{jahr}</h2>
      <div>
      {#each liste as g (g.id)}
        <a class="karte eintrag" href="#/geschichte/{g.id}">
          <span>
            <span class="titel">{g.titel}</span>
            <span class="leise klein">
              {[wann(g.passiert), g.kategorie, g.n_aufnahmen > 1 ? `${g.n_aufnahmen} Aufnahmen` : '', fuerWen(g)].filter(Boolean).join(' · ')}
            </span>
            {#if treffer?.[g.id] && treffer[g.id].feld !== 'Titel'}
              {@const t = treffer[g.id]}
              <span class="fund">{t.feld ? `${t.feld}: ` : ''}{t.vor}<mark>{t.treffer}</mark>{t.nach}</span>
            {/if}
          </span>
          {#if g.titelbild}<img src={g.titelbild} alt="" loading="lazy" />{/if}
        </a>
      {/each}
      </div>
    </section>
  {/each}
  </div>
  </div>
{/if}

<style>
  .leiste {
    display: flex;
    justify-content: space-between;
    align-items: center;
  }
  .suche {
    width: 100%;
    margin-bottom: 0.8rem;
  }
  .nichts {
    margin: 1.5rem 0;
  }
  .leiste p {
    margin: 0;
  }
  .filter {
    margin-top: 0.8rem;
  }
  .filter h2 {
    font-size: 1rem;
    margin: 0 0 0.6rem;
  }
  .filter .chips + h2 {
    margin-top: 1.2rem;
  }
  .aktiv {
    margin: 0.8rem 0 0;
  }
  .jahr h2 {
    font-size: 1.5rem;
    margin: 1.8rem 0 0.6rem;
  }
  .eintrag img {
    width: 5.5rem;
    height: 5.5rem;
    margin: -0.2rem -0.4rem -0.2rem 0;
  }
  .filter:not(.offen) {
    display: none;
  }
  @media (min-width: 1200px) {
    .zeit.mit-filter {
      display: grid;
      grid-template: 'oben filter' auto 'unten filter' 1fr / minmax(0, 1fr) 19rem;
      gap: 0 3rem;
    }
    .oben {
      grid-area: oben;
    }
    .unten {
      grid-area: unten;
    }
    .filter,
    .filter:not(.offen) {
      display: block;
      grid-area: filter;
      align-self: start;
      position: sticky;
      top: 2rem;
      margin: 0;
    }
    .umschalten {
      display: none;
    }
    /* Das Jahr steht links neben seinen Geschichten */
    .jahr {
      display: grid;
      grid-template-columns: 5.5rem minmax(0, 1fr);
      gap: 0 1rem;
      margin-top: 1.4rem;
    }
    /* „September“ braucht mehr Platz als eine Jahreszahl */
    .jahr.monate {
      grid-template-columns: 8.5rem minmax(0, 1fr);
    }
    .jahr h2 {
      margin: 0.7rem 0 0;
      line-height: 1.2;
    }
  }
</style>
