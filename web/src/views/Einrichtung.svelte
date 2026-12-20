<script lang="ts">
  import { api } from '../lib/api'
  import { zustand } from '../lib/zustand.svelte'

  // Gleiche Auswahl wie auf dem Server (konto.py)
  const ROLLEN = [
    ['', 'keine Angabe'],
    ['Vater', 'Vater'],
    ['Mutter', 'Mutter'],
    ['Opa', 'Opa'],
    ['Oma', 'Oma']
  ]
  const PUBLIKUM = ['Kinder', 'Enkel', 'Familie']

  let code = $state('')
  let name = $state('')
  let passwort = $state('')
  let wiederholt = $state('')
  let rolle = $state('')
  let publikum = $state('Kinder')
  let fehler = $state('')
  let laeuft = $state(false)

  async function einrichten(e: SubmitEvent) {
    e.preventDefault()
    fehler = ''
    if (passwort !== wiederholt) {
      fehler = 'Die beiden Passwörter sind nicht gleich.'
      return
    }
    laeuft = true
    try {
      await api.einrichten({ code, name, passwort, rolle, publikum })
      zustand.ich = await api.ich()
      zustand.einrichtung = false
    } catch (err) {
      fehler = (err as Error).message
    } finally {
      laeuft = false
    }
  }
</script>

<section class="buehne">
  <h1>Willkommen bei SaveMyBrain</h1>
  <p>Zuerst ein paar Angaben. Alles lässt sich später in den Einstellungen ändern.</p>
</section>
<section class="einrichtung">
  <form onsubmit={einrichten}>
    <label>
      Einrichtungscode
      <input bind:value={code} autocomplete="off" autocapitalize="characters" required />
      <span class="leise klein">Steht im Log der App, z. B. mit <code>docker compose logs app</code>.</span>
    </label>
    <label>
      Dein Name
      <input bind:value={name} autocomplete="given-name" maxlength="60" required />
      <span class="leise klein">So erscheint er bei deinen Aufnahmen: „Anna erzählt am …“</span>
    </label>
    <label>
      Du erzählst als
      <select bind:value={rolle}>
        {#each ROLLEN as [wert, text] (wert)}<option value={wert}>{text}</option>{/each}
      </select>
    </label>
    <label>
      Für deine
      <select bind:value={publikum}>
        {#each PUBLIKUM as p (p)}<option value={p}>{p}</option>{/each}
      </select>
      <span class="leise klein">Damit die Nachfragen der KI zu dir passen.</span>
    </label>
    <label>
      Passwort (mindestens 8 Zeichen)
      <input type="password" bind:value={passwort} autocomplete="new-password" minlength="8" required />
    </label>
    <label>
      Passwort wiederholen
      <input type="password" bind:value={wiederholt} autocomplete="new-password" minlength="8" required />
    </label>
    <button class="haupt" disabled={laeuft}>Einrichten</button>
    {#if fehler}<p class="fehler">{fehler}</p>{/if}
  </form>
</section>

<style>
  .buehne p {
    margin: 0;
    color: var(--auf-flaeche-2);
  }
  .einrichtung {
    padding: 0.8rem 0.4rem;
  }
  form {
    display: flex;
    flex-direction: column;
    gap: 0.4rem;
  }
  label .klein {
    font-weight: 400;
  }
</style>
