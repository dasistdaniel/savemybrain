<script lang="ts">
  import { onMount } from 'svelte'
  import CalendarDays from '@lucide/svelte/icons/calendar-days'
  import Mic from '@lucide/svelte/icons/mic'
  import Settings from '@lucide/svelte/icons/settings'
  import Users from '@lucide/svelte/icons/users'
  import { api, wennAbgemeldet } from './lib/api'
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

  const ziele = $derived([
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

  async function abmelden() {
    await api.abmelden()
    zustand.ich = null
  }
</script>

<main class:mit-nav={zustand.ich && !gastToken && !familie}>
  {#if gastToken}
    <!-- Einladungslink: ohne Anmeldung, auch wenn jemand angemeldet ist -->
    {#key gastToken}<Gast token={gastToken} />{/key}
  {:else if familie}
    <!-- Lesezugang für die Familie: eigene Anmeldung mit PIN -->
    {#key familie[1]}<Familie token={familie[1]} unterseite={familie[2] ?? ''} />{/key}
  {:else if !zustand.geprueft}
    <p class="leise mitte">…</p>
  {:else if !zustand.ich && zustand.einrichtung}
    <Einrichtung />
  {:else if !zustand.ich}
    <Anmelden />
  {:else}
    {#if !zustand.nimmtAuf}
      <nav aria-label="Hauptnavigation">
        {#each ziele as z (z.ziel)}
          <a href={z.ziel} class:aktiv={z.aktiv} aria-current={z.aktiv ? 'page' : undefined}>
            <z.symbol size={22} strokeWidth={z.aktiv ? 2.4 : 1.8} aria-hidden="true" />
            <span>{z.name}</span>
          </a>
        {/each}
      </nav>
    {/if}
    {#if geschichteId}
      {#key geschichteId}<Geschichte id={geschichteId} />{/key}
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
  nav {
    position: fixed;
    inset: auto 0 0;
    z-index: 20;
    display: grid;
    grid-template-columns: repeat(4, 1fr);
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
</style>
