<script lang="ts">
  import { api } from '../lib/api'
  import { zustand } from '../lib/zustand.svelte'

  let passwort = $state('')
  let fehler = $state('')
  let laeuft = $state(false)

  async function anmelden(e: SubmitEvent) {
    e.preventDefault()
    laeuft = true
    fehler = ''
    try {
      await api.anmelden(passwort)
      zustand.ich = await api.ich()
    } catch (err) {
      fehler = (err as Error).message
    } finally {
      laeuft = false
    }
  }
</script>

<section class="buehne">
  <h1>SaveMyBrain</h1>
  <p>Erinnerungen für später.</p>
</section>
<section class="anmelden">
  <form onsubmit={anmelden}>
    <label>
      Passwort
      <input type="password" bind:value={passwort} autocomplete="current-password" required />
    </label>
    <button class="haupt" disabled={laeuft}>Anmelden</button>
    {#if fehler}<p class="fehler">{fehler}</p>{/if}
  </form>
  <p class="leise klein nachlass"><a href="#/nachlass">Ich habe einen Nachlassbrief mit 12 Wörtern</a></p>
</section>

<style>
  .buehne {
    padding-top: 18vh;
  }
  .buehne h1 {
    font-size: 2.4rem;
    margin-bottom: 0.3rem;
  }
  .buehne p {
    margin: 0;
    color: var(--auf-flaeche-2);
  }
  .anmelden {
    padding: 1.2rem 0.4rem;
  }
  .nachlass {
    margin-top: 2.5rem;
  }
  form {
    display: flex;
    flex-direction: column;
    gap: 0.6rem;
  }
</style>
