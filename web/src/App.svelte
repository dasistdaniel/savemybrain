<script lang="ts">
  import { onMount } from 'svelte'
  import CalendarDays from '@lucide/svelte/icons/calendar-days'
  import Mic from '@lucide/svelte/icons/mic'
  import Download from '@lucide/svelte/icons/download'
  import Settings from '@lucide/svelte/icons/settings'
  import Users from '@lucide/svelte/icons/users'
  import { api, tagText, wennAbgemeldet } from './lib/api'
  import { zustand } from './lib/zustand.svelte'
  import Anmelden from './views/Anmelden.svelte'
  import Einrichtung from './views/Einrichtung.svelte'
  import Geschichte from './views/Geschichte.svelte'
  import Heute from './views/Heute.svelte'
  import Einstellungen from './views/Einstellungen.svelte'
  import Zeitleiste from './views/Zeitleiste.svelte'
  import Verzeichnis from './views/Verzeichnis.svelte'
  import Eintrag from './views/Eintrag.svelte'
  import Familie from './views/Familie.svelte'
  import Gast from './views/Gast.svelte'
  import Nachlass from './views/Nachlass.svelte'
  import FamilieVerwalten from './views/einstellungen/Familie.svelte'
  import type { VerzeichnisArt } from './lib/api'

  wennAbgemeldet(() => (zustand.ich = null))

  onMount(async () => {
    try {
      zustand.ich = await api.ich()
    } catch {
      try {
        zustand.einrichtung = (await api.einrichtungNoetig()).noetig
      } catch {}
    }
    zustand.geprueft = true
  })

  const geschichteId = $derived(zustand.route.match(/^#\/geschichte\/([\w-]+)/)?.[1] ?? null)
  // null: nicht in den Einstellungen, '': Übersicht, sonst der Unterpunkt
  const einstellung = $derived(zustand.route.match(/^#\/einstellungen(?:\/([\w-]+))?\/?$/)?.[1] ?? (zustand.route.startsWith('#/einstellungen') ? '' : null))

  const gastToken = $derived(zustand.route.match(/^#\/e\/([\w-]+)/)?.[1] ?? null)

  // #/f/<token>, #/f/<token>/fragen, #/f/<token>/geschichte/<id>
  const familie = $derived(zustand.route.match(/^#\/f\/([\w-]+)(?:\/(.*))?$/))

  // #/nachlass und #/nachlass/<die 12 Wörter>, so steht es im QR-Code des Briefs
  const nachlass = $derived(zustand.route.match(/^#\/nachlass(?:\/(.*))?$/))
  const verwalter = $derived(zustand.ich?.verwalter ?? false)

  // #/personen, #/orte und #/personen/<name>
  const verzeichnis = $derived.by(() => {
    const m = zustand.route.match(/^#\/(personen|orte)(?:\/(.+))?$/)
    if (!m) return null
    let name: string | null = null
    try {
      name = m[2] ? decodeURIComponent(m[2]) : null
    } catch {}
    return { art: m[1] as VerzeichnisArt, name }
  })

  const ziele = $derived(verwalter ? [
    {
      ziel: '#/zeitleiste',
      name: 'Geschichten',
      symbol: CalendarDays,
      aktiv: einstellung === null && !nachlass
    },
    { ziel: '#/einstellungen/familie', name: 'Familie', symbol: Users, aktiv: einstellung !== null },
    { ziel: '#/nachlass', name: 'Sichern', symbol: Download, aktiv: nachlass !== null }
  ] : [
    { ziel: '#/', name: 'Heute', symbol: Mic, aktiv: zustand.route === '#/' },
    {
      ziel: '#/zeitleiste',
      name: 'Zeitleiste',
      symbol: CalendarDays,
      aktiv: zustand.route.startsWith('#/zeitleiste') || geschichteId !== null
    },
    { ziel: '#/personen', name: 'Menschen', symbol: Users, aktiv: verzeichnis !== null },
    { ziel: '#/einstellungen', name: 'Einstellungen', symbol: Settings, aktiv: einstellung !== null }
  ])

  let stoppFehler = $state('')

  async function stoppen() {
    stoppFehler = ''
    try {
      await api.nachlassStoppen()
      if (zustand.ich) zustand.ich.nachlass = null
    } catch (e) {
      stoppFehler = 'Das hat nicht geklappt: ' + (e as Error).message
    }
  }

  async function abmelden() {
    await api.abmelden()
    zustand.ich = null
  }
</script>

<main class:mit-nav={zustand.ich && !gastToken && !familie && (!nachlass || verwalter)}>
  {#if gastToken}
    <!-- Einladungslink: ohne Anmeldung, auch wenn jemand angemeldet ist -->
    {#key gastToken}<Gast token={gastToken} />{/key}
  {:else if familie}
    <!-- Lesezugang für die Familie: eigene Anmeldung mit PIN -->
    {#key familie[1]}<Familie token={familie[1]} unterseite={familie[2] ?? ''} />{/key}
  {:else if !zustand.geprueft}
    <p class="leise mitte">…</p>
  {:else if nachlass && !verwalter}
    <Nachlass woerter={nachlass[1] ?? ''} />
  {:else if !zustand.ich && zustand.einrichtung}
    <Einrichtung />
  {:else if !zustand.ich}
    <Anmelden />
  {:else}
    {#if !zustand.nimmtAuf}
      <nav aria-label="Hauptnavigation" style:--ziele={ziele.length}>
        <p class="marke">SaveMyBrain</p>
        {#each ziele as z (z.ziel)}
          <a href={z.ziel} class:aktiv={z.aktiv} aria-current={z.aktiv ? 'page' : undefined}>
            <z.symbol size={22} strokeWidth={z.aktiv ? 2.4 : 1.8} aria-hidden="true" />
            <span>{z.name}</span>
          </a>
        {/each}
      </nav>
      {#if zustand.ich.nachlass && !verwalter}
        <section class="karte alarm" role="alert">
          <h2>Jemand hat deinen Nachlass-Code eingegeben</h2>
          <p>
            {#if zustand.ich.nachlass.frei}
              Die Wartezeit ist um, dein Archiv ist geöffnet. Du kannst das immer noch stoppen.
            {:else}
              Am {tagText(zustand.ich.nachlass.frei_ab)} öffnet sich dein Archiv. Wenn das nicht gewollt ist, stopp es hier.
            {/if}
          </p>
          <button class="haupt" onclick={stoppen}>Stoppen</button>
          {#if stoppFehler}<p class="fehler">{stoppFehler}</p>{/if}
        </section>
      {/if}
    {/if}
    {#if geschichteId}
      {#key geschichteId}<Geschichte id={geschichteId} />{/key}
    {:else if verwalter}
      {#if nachlass}
        <Nachlass woerter="" />
        <p class="mitte"><button class="link" onclick={abmelden}>Abmelden</button></p>
      {:else if einstellung !== null}
        <h1>Familie</h1>
        <FamilieVerwalten />
      {:else}
        <Zeitleiste />
      {/if}
    {:else if verzeichnis?.name}
      <Eintrag art={verzeichnis.art} name={verzeichnis.name} />
    {:else if verzeichnis}
      <Verzeichnis art={verzeichnis.art} />
    {:else if zustand.route.startsWith('#/zeitleiste')}
      <Zeitleiste />
    {:else if einstellung !== null}
      <Einstellungen unterpunkt={einstellung || null} />
      {#if !einstellung}<p class="mitte"><button class="link" onclick={abmelden}>Abmelden</button></p>{/if}
    {:else}
      <Heute />
    {/if}
  {/if}
</main>

<style>
  .alarm {
    border: 3px solid var(--rot);
  }
  .alarm h2 {
    margin-top: 0;
  }
  nav {
    position: fixed;
    inset: auto 0 0;
    z-index: 20;
    display: grid;
    grid-template-columns: repeat(var(--ziele), 1fr);
    background: var(--karte);
    border-top: 1px solid var(--linie);
    padding-bottom: env(safe-area-inset-bottom);
  }
  nav a {
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;
    gap: 0.2rem;
    height: var(--navhoehe);
    font-size: 0.75rem;
    line-height: 1;
    text-decoration: none;
    color: var(--text-2);
  }
  nav a.aktiv {
    color: var(--akzent);
    font-weight: 700;
  }
  @media (max-width: 370px) {
    nav a {
      font-size: 0.66rem;
    }
  }
  @media (min-width: 720px) {
    nav {
      position: static;
      background: none;
      border: 0;
      margin-bottom: 1.25rem;
    }
    nav a {
      flex-direction: row;
      gap: 0.5rem;
      height: 2.75rem;
      font-size: 0.95rem;
      border-radius: 12px;
    }
    nav a.aktiv {
      background: var(--karte-2);
    }
  }
  .marke {
    display: none;
  }
  @media (min-width: 1000px) {
    nav {
      position: fixed;
      inset: 0 auto 0 0;
      width: var(--leiste);
      display: flex;
      flex-direction: column;
      gap: 0.3rem;
      margin: 0;
      padding: 2.4rem 0.9rem;
      background: var(--karte);
      border-right: 1px solid var(--linie);
    }
    .marke {
      display: block;
      padding: 0 0.9rem;
      margin: 0 0 1.4rem;
      font-family: var(--erzaehlschrift);
      font-size: 1.2rem;
      font-weight: 600;
    }
    nav a {
      justify-content: flex-start;
      gap: 0.8rem;
      padding: 0 0.9rem;
      font-size: 1rem;
    }
    nav a:hover {
      background: var(--hintergrund);
    }
    nav a.aktiv {
      background: var(--karte-2);
    }
  }
</style>
