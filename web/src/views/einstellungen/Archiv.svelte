<script lang="ts">
  import { onMount } from 'svelte'
  import { api, datumText, wannText, type Archivierte } from '../../lib/api'

  let liste = $state<Archivierte[] | null>(null)
  let frist = $state(0)
  let fehler = $state('')
  let meldung = $state('')
  let laeuft = $state(false)

  // Welche Geschichte gerade gelöscht werden soll. Vor Ablauf der Frist in zwei Schritten
  let offen = $state<string | null>(null)
  let schritt = $state(1)
  let wort = $state('')
  let passwort = $state('')

  async function laden() {
    const r = await api.archivierte()
    liste = r.geschichten
    frist = r.frist_tage
  }

  onMount(() => {
    laden().catch((e) => (fehler = (e as Error).message))
  })

  function oeffnen(id: string | null) {
    offen = id
    schritt = 1
    wort = passwort = fehler = meldung = ''
  }

  async function zurueckholen(g: Archivierte) {
    oeffnen(null)
    laeuft = true
    try {
      await api.wiederherstellen(g.id)
      await laden()
      meldung = `„${g.titel}“ steht wieder in der Zeitleiste.`
    } catch (e) {
      fehler = (e as Error).message
    } finally {
      laeuft = false
    }
  }

  async function endgueltig(g: Archivierte, e?: SubmitEvent) {
    e?.preventDefault()
    fehler = ''
    laeuft = true
    try {
      await api.endgueltigLoeschen(g.id, wort, passwort)
      oeffnen(null)
      await laden()
      meldung = `„${g.titel}“ ist endgültig gelöscht.`
    } catch (x) {
      fehler = (x as Error).message
      passwort = ''
    } finally {
      laeuft = false
    }
  }

  function inhalt(g: Archivierte) {
    const teile = [g.n_aufnahmen === 1 ? '1 Aufnahme' : `${g.n_aufnahmen} Aufnahmen`]
    if (g.n_fotos) teile.push(g.n_fotos === 1 ? '1 Foto' : `${g.n_fotos} Fotos`)
    return teile.join(' und ')
  }
</script>

<p class="leise">
  Gelöschte Geschichten bleiben hier, bis du sie endgültig löschst. Von selbst verschwindet nichts.
  {#if frist}In den ersten {frist} Tagen geht das endgültige Löschen nur mit deinem Passwort.{/if}
</p>

{#if meldung}<p class="karte" role="status">{meldung}</p>{/if}

{#if liste === null}
  {#if !fehler}<p class="leise">Lädt …</p>{/if}
{:else if !liste.length}
  <p>Das Archiv ist leer.</p>
{:else}
  {#each liste as g (g.id)}
    <section class="karte">
      <h2>{g.titel}</h2>
      <p class="leise klein">
        {wannText(g.passiert)} · {inhalt(g)}<br />
        {#if g.archiviert}Im Archiv seit {datumText(g.archiviert)}.{/if}
        {#if !g.frei && g.frei_ab}Geschützt bis {datumText(g.frei_ab)}.{/if}
      </p>
      {#if offen !== g.id}
        <div class="knoepfe">
          <button onclick={() => zurueckholen(g)} disabled={laeuft}>Zurückholen</button>
          <button class="leise" onclick={() => oeffnen(g.id)} disabled={laeuft}>Endgültig löschen</button>
        </div>
      {:else if schritt === 1}
        <p>
          <strong>Das lässt sich nicht rückgängig machen.</strong> Gelöscht werden {inhalt(g)} und alle Texte dazu, auch Fotos,
          die du früher aus dieser Geschichte entfernt hast. Kopien in deinen Backups bleiben.
        </p>
        {#if !g.frei}
          <p>Die Frist ist noch nicht vorbei. Willst du wirklich nicht warten?</p>
        {/if}
        {#if fehler}<p class="fehler" role="alert">{fehler}</p>{/if}
        <div class="knoepfe">
          {#if g.frei}
            <button class="gefahr" onclick={() => endgueltig(g)} disabled={laeuft}>Endgültig löschen</button>
          {:else}
            <button class="gefahr" onclick={() => (schritt = 2)}>Trotzdem jetzt löschen</button>
          {/if}
          <button class="leise" onclick={() => oeffnen(null)}>Abbrechen</button>
        </div>
      {:else}
        <form onsubmit={(e) => endgueltig(g, e)}>
          <label>
            Zur Bestätigung das Wort „löschen“ eintippen
            <input bind:value={wort} autocomplete="off" autocapitalize="off" required />
          </label>
          <label>
            Dein Passwort
            <input type="password" bind:value={passwort} autocomplete="current-password" required />
          </label>
          {#if fehler}<p class="fehler" role="alert">{fehler}</p>{/if}
          <div class="knoepfe">
            <button class="gefahr" disabled={laeuft || wort.trim().toLowerCase() !== 'löschen' || !passwort}>
              Jetzt endgültig löschen
            </button>
            <button type="button" class="leise" onclick={() => oeffnen(null)}>Abbrechen</button>
          </div>
        </form>
      {/if}
    </section>
  {/each}
{/if}
{#if fehler && !offen}<p class="fehler" role="alert">{fehler}</p>{/if}

<style>
  h2 {
    margin: 0 0 0.3rem;
  }
</style>
