<script lang="ts">
  /** Lesezugang für die Familie: Link, auf Wunsch PIN, freigegebene Geschichten, Fragen stellen. */
  import ArrowLeft from '@lucide/svelte/icons/arrow-left'
  import { onMount } from 'svelte'
  import Fotos from '../components/Fotos.svelte'
  import Spieler from '../components/Spieler.svelte'
  import {
    api,
    ApiFehler,
    datumText,
    wannText,
    type EigeneFrage,
    type FamilieGeschichte,
    type FamilieListe,
    type FamilieZugang,
    type Treffer
  } from '../lib/api'

  type Props = { token: string; unterseite: string }
  let { token, unterseite }: Props = $props()

  const basis = $derived(`#/f/${token}`)
  const gid = $derived(unterseite.match(/^geschichte\/([\w-]+)/)?.[1] ?? null)
  const beiFragen = $derived(unterseite.startsWith('fragen'))

  let zugang = $state<FamilieZugang | null>(null)
  let pin = $state('')
  let fehler = $state('')
  let laeuft = $state(false)

  let liste = $state<FamilieListe[] | null>(null)
  let g = $state<FamilieGeschichte | null>(null)
  let fragen = $state<EigeneFrage[]>([])
  let neueFrage = $state('')
  let gestellt = $state(false)
  let suche = $state('')
  let treffer = $state<Record<string, Treffer> | null>(null)

  onMount(() => {
    // Auf dem Startbildschirm soll dieser Link landen, nicht die App des Erzählers
    document.querySelector('link[rel=manifest]')?.remove()
    oeffnen()
  })

  // Ohne PIN meldet sich die Seite selbst an. Nur einmal: nimmt der Browser keine Cookies an, hülfe Wiederholen nichts
  let selbstVersucht = false

  async function oeffnen() {
    try {
      const z = await api.familie.zugang(token)
      document.title = `Geschichten von ${z.von}`
      if (!z.angemeldet && !z.pin) {
        if (selbstVersucht) throw new Error('Die Anmeldung wird nicht gespeichert. Bitte Cookies für diese Seite erlauben.')
        selbstVersucht = true
        await api.familie.anmelden(token, '')
        z.angemeldet = true
      }
      zugang = z
    } catch (e) {
      zugang = null
      fehler = (e as Error).message
    }
  }

  function gescheitert(e: unknown) {
    // Abgemeldet, zum Beispiel nach einer neuen PIN: von vorn
    if (e instanceof ApiFehler && e.status === 401) oeffnen()
    else fehler = (e as Error).message
  }

  async function anmelden(e: SubmitEvent) {
    e.preventDefault()
    fehler = ''
    laeuft = true
    try {
      await api.familie.anmelden(token, pin)
      if (zugang) zugang.angemeldet = true
    } catch (x) {
      fehler = (x as Error).message
    } finally {
      pin = ''
      laeuft = false
    }
  }

  $effect(() => {
    if (!zugang?.angemeldet) return
    fehler = ''
    if (gid) {
      const id = gid
      g = null
      api.familie.geschichte(id).then((x) => id === gid && (g = x), gescheitert)
    } else if (beiFragen && zugang.fragen) {
      gestellt = false
      api.familie.fragen().then((x) => (fragen = x), gescheitert)
    } else {
      api.familie.geschichten().then((x) => (liste = x), gescheitert)
    }
  })

  $effect(() => {
    const text = suche.trim()
    if (text.length < 2) {
      treffer = null
      return
    }
    let veraltet = false
    const uhr = setTimeout(() => api.familie.suchen(text).then((t) => !veraltet && (treffer = t), gescheitert), 250)
    return () => {
      veraltet = true
      clearTimeout(uhr)
    }
  })

  const gezeigt = $derived((liste ?? []).filter((x) => !treffer || x.id in treffer))

  async function fragenStellen(e: SubmitEvent) {
    e.preventDefault()
    fehler = ''
    laeuft = true
    try {
      fragen = await api.familie.frageStellen(neueFrage)
      neueFrage = ''
      gestellt = true
    } catch (x) {
      gescheitert(x)
    } finally {
      laeuft = false
    }
  }

  function absaetze(text: string) {
    return text.split(/\n\s*\n/).map((t) => t.trim()).filter(Boolean)
  }
</script>

{#if !zugang}
  {#if fehler}
    <section class="karte mitte">
      <h1>Hm.</h1>
      <p>{fehler}</p>
      <p class="leise klein">Frag am besten bei der Person nach, die dir den Link geschickt hat.</p>
    </section>
  {:else}
    <p class="leise mitte">…</p>
  {/if}
{:else if !zugang.angemeldet}
  <section class="buehne">
    <p class="abschnitt">Hallo {zugang.name}</p>
    <h1>Geschichten von {zugang.von}</h1>
  </section>
  <form class="anmelden" onsubmit={anmelden}>
    <label>
      Deine PIN
      <input type="password" inputmode="numeric" autocomplete="current-password" maxlength="8" bind:value={pin} required />
    </label>
    <button class="haupt" disabled={laeuft || !pin}>Öffnen</button>
    {#if fehler}<p class="fehler" role="alert">{fehler}</p>{/if}
    <p class="leise klein">Die PIN hast du von {zugang.von} bekommen. Auf diesem Gerät bleibst du danach angemeldet.</p>
  </form>
{:else if gid}
  <a class="zurueck" href={basis}><ArrowLeft size={18} /> Alle Geschichten</a>
  {#if g}
    <h1>{g.titel}</h1>
    <p class="leise">{wannText(g.passiert)}</p>
    {#if g.gefragt_von}<p class="frage">{g.gefragt_von} fragte: „{g.frage}“</p>
    {:else if g.frage && g.frage !== g.titel}<p class="frage">„{g.frage}“</p>{/if}
    <Fotos {g} />
    {#each g.aufnahmen as a (a.datei)}
      <section class="karte">
        <p class="leise klein oben">{a.von} erzählt am {datumText(a.aufgenommen)}</p>
        {#if a.nachfrage}<p class="frage">Nachfrage: „{a.nachfrage}“</p>{/if}
        {#if a.typ === 'video'}
          <!-- svelte-ignore a11y_media_has_caption -->
          <video src={a.url} controls playsinline preload="metadata">
            {#if a.vtt}<track kind="captions" src={a.vtt} srclang="de" label="Deutsch" />{/if}
          </video>
        {:else}
          <Spieler src={a.url} />
        {/if}
        {#if a.text}
          <div class="text">{#each absaetze(a.text) as p}<p>{p}</p>{/each}</div>
        {:else}
          <p class="leise klein">Zum Lesen gibt es hier noch nichts, nur zum Anhören.</p>
        {/if}
      </section>
    {/each}
    <div class="chips">
      {#if g.kategorie}<span class="chip kategorie">{g.kategorie}</span>{/if}
      {#each [...new Set([...g.tags, ...g.personen, ...g.orte])] as t (t)}<span class="chip">{t}</span>{/each}
    </div>
    {#if zugang.fragen}<p class="mitte nachhaken"><a class="knopf" href="{basis}/fragen">{zugang.von} etwas fragen</a></p>{/if}
  {:else if fehler}
    <p class="fehler">{fehler}</p>
  {:else}
    <p class="leise">Lädt …</p>
  {/if}
{:else}
  <h1>Geschichten von {zugang.von}</h1>
  {#if zugang.fragen}<nav class="reiter" aria-label="Bereich">
    <a href={basis} class:an={!beiFragen} aria-current={!beiFragen ? 'page' : undefined}>Geschichten</a>
    <a href="{basis}/fragen" class:an={beiFragen} aria-current={beiFragen ? 'page' : undefined}>Etwas fragen</a>
  </nav>{/if}
  {#if beiFragen && zugang.fragen}
    <form class="karte" onsubmit={fragenStellen}>
      <label>
        Was möchtest du von {zugang.von} wissen?
        <textarea bind:value={neueFrage} rows="3" maxlength="300" placeholder="z. B. Wie war dein erster Schultag?"></textarea>
      </label>
      <button class="haupt" disabled={laeuft || neueFrage.trim().length < 3}>Frage schicken</button>
      {#if gestellt}<p role="status">Danke, {zugang.name}! Deine Frage ist angekommen.</p>{/if}
      {#if fehler}<p class="fehler" role="alert">{fehler}</p>{/if}
    </form>
    {#if fragen.length}
      <h2>Deine Fragen</h2>
      {#each fragen as f (f.id)}
        <div class="gefragt">
          <p>{f.text}</p>
          {#if f.geschichte_id}<a href="{basis}/geschichte/{f.geschichte_id}">Antwort ansehen</a>
          {:else}<span class="leise klein">Gestellt am {datumText(new Date(f.erstellt * 1000).toISOString().slice(0, 10))}</span>{/if}
        </div>
      {/each}
    {/if}
  {:else if liste === null}
    {#if fehler}<p class="fehler">{fehler}</p>{:else}<p class="leise">Lädt …</p>{/if}
  {:else if !liste.length}
    <section class="karte">
      <p>Hier ist noch nichts zu sehen. Sobald {zugang.von} eine Geschichte freigibt, steht sie hier.</p>
      {#if zugang.fragen}<p>Du kannst aber schon <a href="{basis}/fragen">etwas fragen</a>.</p>{/if}
    </section>
  {:else}
    {#if liste.length > 3}
      <input class="suche" type="search" bind:value={suche} placeholder="Suchen" aria-label="Geschichten durchsuchen" maxlength="200" />
    {/if}
    {#if fehler}<p class="fehler">{fehler}</p>{/if}
    {#if !gezeigt.length}<p class="leise">Nichts gefunden.</p>{/if}
    {#each gezeigt as x (x.id)}
      <a class="karte eintrag" href="{basis}/geschichte/{x.id}">
        <span>
          <span class="titel">{x.titel}</span>
          <span class="leise klein">{[wannText(x.passiert), x.kategorie].filter(Boolean).join(' · ')}</span>
          {#if treffer?.[x.id] && treffer[x.id].feld !== 'Titel'}
            {@const t = treffer[x.id]}
            <span class="fund">{t.feld ? `${t.feld}: ` : ''}{t.vor}<mark>{t.treffer}</mark>{t.nach}</span>
          {/if}
        </span>
        {#if x.titelbild}<img src={x.titelbild} alt="" loading="lazy" />{/if}
      </a>
    {/each}
  {/if}
{/if}

<style>
  .anmelden {
    padding: 0.8rem 0.4rem;
  }
  .anmelden input {
    font-size: 1.5rem;
    letter-spacing: 0.3em;
  }
  .frage {
    font-family: var(--erzaehlschrift);
    font-style: italic;
    color: var(--text-2);
  }
  .oben {
    margin-top: 0;
  }
  .text {
    margin-top: 1.2rem;
  }
  .text p {
    font-family: var(--erzaehlschrift);
    font-size: 1.12rem;
    line-height: 1.7;
    margin: 0 0 1rem;
  }
  .nachhaken {
    margin: 2rem 0;
  }
  .suche {
    width: 100%;
    margin-bottom: 0.8rem;
  }
  .gefragt {
    border-bottom: 1px solid var(--linie);
    padding: 0.7rem 0;
    overflow-wrap: anywhere;
  }
  .gefragt p {
    margin: 0 0 0.2rem;
  }
</style>
