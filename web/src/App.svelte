<script lang="ts">
  import { onMount } from 'svelte'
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

  async function abmelden() {
    await api.abmelden()
    zustand.ich = null
  }
</script>

<main>
  {#if gastToken}
    <!-- Einladungslink: ohne Anmeldung, auch wenn jemand angemeldet ist -->
    {#key gastToken}<Gast token={gastToken} />{/key}
  {:else if !zustand.geprueft}
    <p class="leise mitte">…</p>
  {:else if !zustand.ich && zustand.einrichtung}
    <Einrichtung />
  {:else if !zustand.ich}
    <Anmelden />
  {:else}
    <nav>
      <a href="#/" class:aktiv={zustand.route === '#/'}>Heute</a>
      <a href="#/zeitleiste" class:aktiv={zustand.route.startsWith('#/zeitleiste')}>Zeitleiste</a>
      <a href="#/personen" class:aktiv={verzeichnis !== null}>Menschen & Orte</a>
      <span class="platz"></span>
      <a href="#/einstellungen" class:aktiv={einstellung !== null} aria-label="Einstellungen" title="Einstellungen">⚙</a>
    </nav>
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
    display: flex;
    gap: 1rem;
    align-items: center;
    padding: 0.5rem 0 1rem;
  }
  nav a {
    text-decoration: none;
    color: var(--text-2);
    font-weight: 600;
    padding-bottom: 2px;
  }
  nav a[aria-label='Einstellungen'] {
    font-size: 1.3rem;
    line-height: 1;
  }
  nav a.aktiv {
    color: var(--text);
    border-bottom: 2px solid var(--akzent);
  }
  .platz {
    flex: 1;
  }
</style>
