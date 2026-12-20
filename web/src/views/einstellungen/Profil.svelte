<script lang="ts">
  import { onMount } from 'svelte'
  import { api, type Profil } from '../../lib/api'
  import { zustand } from '../../lib/zustand.svelte'

  let p = $state<Profil | null>(null)
  let anzeigename = $state('')
  let rolle = $state('')
  let publikum = $state('Kinder')
  let meldung = $state('')
  let fehler = $state('')

  let alt = $state('')
  let neu = $state('')
  let wiederholt = $state('')
  let pwMeldung = $state('')
  let pwFehler = $state('')

  function uebernehmen(x: Profil) {
    p = x
    anzeigename = x.anzeigename
    rolle = x.rolle
    publikum = x.publikum
  }

  onMount(async () => {
    try {
      uebernehmen(await api.profil())
    } catch (e) {
      fehler = (e as Error).message
    }
  })

  async function speichern(e: SubmitEvent) {
    e.preventDefault()
    meldung = fehler = ''
    try {
      uebernehmen(await api.profilSpeichern({ anzeigename: p?.aus_env ? undefined : anzeigename, rolle, publikum }))
      if (zustand.ich) zustand.ich.anzeigename = anzeigename
      meldung = 'Gespeichert.'
    } catch (err) {
      fehler = (err as Error).message
    }
  }

  async function passwortAendern(e: SubmitEvent) {
    e.preventDefault()
    pwMeldung = pwFehler = ''
    if (neu !== wiederholt) {
      pwFehler = 'Die beiden neuen Passwörter sind nicht gleich.'
      return
    }
    try {
      await api.passwortAendern(alt, neu)
      alt = neu = wiederholt = ''
      pwMeldung = 'Passwort geändert. Andere Geräte sind jetzt abgemeldet.'
    } catch (err) {
      pwFehler = (err as Error).message
    }
  }
</script>

{#if p}
  <form onsubmit={speichern}>
    <label>
      Dein Name
      <input bind:value={anzeigename} maxlength="60" required disabled={p.aus_env} />
      {#if p.aus_env}<span class="leise klein">Steht in der .env (SMB_ANZEIGENAME).</span>{/if}
    </label>
    <label>
      Du erzählst als
      <select bind:value={rolle}>
        {#each p.rollen as r (r)}<option value={r}>{r || 'keine Angabe'}</option>{/each}
      </select>
    </label>
    <label>
      Für deine
      <select bind:value={publikum}>
        {#each p.publikum_wahl as w (w)}<option value={w}>{w}</option>{/each}
      </select>
      <span class="leise klein">Damit die Nachfragen der KI zu dir passen.</span>
    </label>
    <button class="haupt">Speichern</button>
    {#if meldung}<p class="leise">{meldung}</p>{/if}
    {#if fehler}<p class="fehler">{fehler}</p>{/if}
  </form>

  <h2>Passwort</h2>
  {#if p.aus_env}
    <p class="leise">Das Passwort steht in der .env (SMB_PASSWORT_HASH) und lässt sich nur dort ändern.</p>
  {:else}
    <form onsubmit={passwortAendern}>
      <label>
        Bisheriges Passwort
        <input type="password" bind:value={alt} autocomplete="current-password" required />
      </label>
      <label>
        Neues Passwort (mindestens 8 Zeichen)
        <input type="password" bind:value={neu} autocomplete="new-password" minlength="8" required />
      </label>
      <label>
        Neues Passwort wiederholen
        <input type="password" bind:value={wiederholt} autocomplete="new-password" minlength="8" required />
      </label>
      <button>Passwort ändern</button>
      {#if pwMeldung}<p class="leise">{pwMeldung}</p>{/if}
      {#if pwFehler}<p class="fehler">{pwFehler}</p>{/if}
    </form>
  {/if}
{:else if fehler}
  <p class="fehler">{fehler}</p>
{/if}

<style>
  form {
    display: flex;
    flex-direction: column;
    gap: 0.4rem;
    margin-bottom: 2rem;
  }
  label {
    display: flex;
    flex-direction: column;
    gap: 0.3rem;
  }
  label .klein {
    font-weight: 400;
  }
  form > button {
    align-self: flex-start;
  }
</style>
