<script lang="ts">
  /** Ziele für Push-Nachrichten: ntfy mit eigenem Formular, alles andere als Apprise-Adresse. */
  import Bell from '@lucide/svelte/icons/bell'
  import { onMount } from 'svelte'
  import { api, type PushZiel } from '../../lib/api'

  let ziele = $state<PushZiel[] | null>(null)
  let fehler = $state('')
  let laeuft = $state(false)
  let neu = $state(false)
  let getestet = $state<number | null>(null)

  let art = $state<'ntfy' | 'andere'>('ntfy')
  let server = $state('https://ntfy.sh')
  let thema = $state('')
  let token = $state('')
  let adresse = $state('')
  let alles = $state(true)

  onMount(async () => {
    try {
      ziele = await api.push()
    } catch (e) {
      fehler = (e as Error).message
    }
  })

  function starten() {
    // Auf ntfy.sh kann jeder mitlesen, der das Thema kennt: also eines, das niemand errät
    const zeichen = 'abcdefghjkmnpqrstuvwxyz23456789'
    thema = 'savemybrain-' + [...crypto.getRandomValues(new Uint8Array(12))].map((b) => zeichen[b % zeichen.length]).join('')
    token = adresse = ''
    neu = true
    getestet = null
  }

  async function tun(f: () => Promise<void>) {
    fehler = ''
    laeuft = true
    try {
      await f()
    } catch (e) {
      fehler = (e as Error).message
    } finally {
      laeuft = false
    }
  }

  function anlegen(e: SubmitEvent) {
    e.preventDefault()
    tun(async () => {
      const z = await api.pushAnlegen(art === 'ntfy' ? { server, thema, token, alles } : { adresse, alles })
      ziele = [...(ziele ?? []), z]
      neu = false
    })
  }

  function testen(z: PushZiel) {
    tun(async () => {
      getestet = null
      const t = await api.pushTesten(z.id)
      ziele = (ziele ?? []).map((x) => (x.id === z.id ? t : x))
      getestet = z.id
    })
  }

  function entfernen(z: PushZiel) {
    if (!confirm('Dorthin keine Nachrichten mehr schicken?')) return
    tun(async () => {
      await api.pushEntfernen(z.id)
      ziele = (ziele ?? []).filter((x) => x.id !== z.id)
    })
  }
</script>

<p class="leise">
  Die App meldet sich auf deinem Handy, wenn jemand deinen Nachlass-Code eingibt, dir eine Frage stellt oder auf eine
  Einladung antwortet. Was genau gefragt oder erzählt wurde, steht nie in der Nachricht.
</p>

{#if fehler}<p class="fehler" role="alert">{fehler}</p>{/if}

{#if ziele}
  <section class="karte">
    <h2>Wohin?</h2>
    {#each ziele as z (z.id)}
      <div class="ziel">
        <p><strong>{z.dienst}</strong> <span class="leise klein">· {z.alles ? 'alles' : 'nur beim Nachlass-Code'}</span></p>
        <p class="klein">{z.adresse}</p>
        {#if z.fehler}<p class="fehler klein">Die letzte Nachricht kam nicht an. Stimmen die Angaben?</p>
        {:else if getestet === z.id}<p class="klein" role="status">Testnachricht verschickt. Ist sie auf dem Handy angekommen?</p>{/if}
        <p class="klein">
          <button class="link" onclick={() => testen(z)} disabled={laeuft}>Test schicken</button>
          · <button class="link" onclick={() => entfernen(z)} disabled={laeuft}>Entfernen</button>
        </p>
      </div>
    {:else}
      {#if !neu}<p>Noch nirgendwohin.</p>{/if}
    {/each}

    {#if neu}
      <form onsubmit={anlegen}>
        <div class="chips" role="group" aria-label="Dienst">
          <button type="button" class="chip" class:an={art === 'ntfy'} aria-pressed={art === 'ntfy'} onclick={() => (art = 'ntfy')}>ntfy</button>
          <button type="button" class="chip" class:an={art === 'andere'} aria-pressed={art === 'andere'} onclick={() => (art = 'andere')}>Anderer Dienst</button>
        </div>
        {#if art === 'ntfy'}
          <p class="leise klein">
            Installiere die kostenlose App <a href="https://ntfy.sh" target="_blank" rel="noreferrer">ntfy</a> und abonniere
            dort genau dieses Thema. Wer das Thema kennt, kann mitlesen, behalte es also für dich.
          </p>
          <label>Thema <input bind:value={thema} maxlength="64" pattern="[A-Za-z0-9_\-]+" autocomplete="off" autocapitalize="off" spellcheck="false" required /></label>
          <label>Server <input bind:value={server} type="url" maxlength="200" required /></label>
          <label>Zugangstoken (nur bei geschützten Themen) <input bind:value={token} type="password" maxlength="200" autocomplete="off" /></label>
        {:else}
          <p class="leise klein">
            Gotify, Pushover, Telegram, Signal, E-Mail und viele mehr, als
            <a href="https://github.com/caronc/apprise/wiki" target="_blank" rel="noreferrer">Apprise-Adresse</a>.
          </p>
          <label>Adresse <input bind:value={adresse} maxlength="1000" placeholder="gotify://server/token" autocomplete="off" autocapitalize="off" spellcheck="false" required /></label>
        {/if}
        <label class="haken">
          <input type="checkbox" bind:checked={alles} />
          <span>Auch bei Fragen und Antworten, nicht nur beim Nachlass-Code</span>
        </label>
        <div class="knoepfe">
          <button class="haupt" disabled={laeuft}>Speichern</button>
          <button type="button" class="leise" onclick={() => (neu = false)}>Abbrechen</button>
        </div>
      </form>
    {:else}
      <button onclick={starten}><Bell size={18} /> {ziele.length ? 'Noch ein Ziel' : 'Einrichten'}</button>
    {/if}
  </section>
{:else if !fehler}
  <p class="leise">Lädt …</p>
{/if}

<style>
  h2 {
    margin: 0 0 0.6rem;
  }
  .ziel {
    border-bottom: 1px solid var(--linie);
    padding-bottom: 0.6rem;
    margin-bottom: 1rem;
    overflow-wrap: anywhere;
  }
  .ziel p {
    margin: 0.2rem 0;
  }
</style>
