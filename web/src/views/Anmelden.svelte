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

<section class="karte anmelden">
  <h1>SaveMyBrain</h1>
  <p class="leise">Erinnerungen für später.</p>
  <form onsubmit={anmelden}>
    <label>
      Passwort
      <input type="password" bind:value={passwort} autocomplete="current-password" required />
    </label>
    <button class="haupt" disabled={laeuft}>Anmelden</button>
    {#if fehler}<p class="fehler">{fehler}</p>{/if}
  </form>
</section>

<style>
  .anmelden {
    margin-top: 15vh;
    text-align: center;
  }
  form {
    display: flex;
    flex-direction: column;
    gap: 1rem;
    text-align: left;
  }
</style>
