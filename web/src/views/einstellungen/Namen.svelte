<script lang="ts">
  import { onMount } from 'svelte'
  import { api } from '../../lib/api'

  let text = $state('')
  let gespeichert = $state('')
  let fehler = $state('')
  let speichert = $state(false)
  let meldung = $state('')

  onMount(async () => {
    try {
      const r = await api.namen()
      text = gespeichert = r.namen.join('\n')
    } catch (e) {
      fehler = (e as Error).message
    }
  })

  async function speichern() {
    speichert = true
    meldung = ''
    try {
      const r = await api.namenSpeichern(text.split('\n'))
      text = gespeichert = r.namen.join('\n')
      fehler = ''
      meldung = `Gespeichert: ${r.namen.length} ${r.namen.length === 1 ? 'Eintrag' : 'Einträge'}.`
    } catch (e) {
      fehler = (e as Error).message
    } finally {
      speichert = false
    }
  }
</script>

<p class="leise">
  Namen und seltene Wörter, die beim Abschreiben richtig geschrieben werden sollen: Familie, Freunde, Orte,
  Spitznamen. Einer pro Zeile.
</p>

<section class="karte">
  <textarea bind:value={text} rows="12" placeholder={'Müller\nErika\nOnkel Heinz'} oninput={() => (meldung = '')}></textarea>
  <div class="knoepfe">
    <button class="haupt" onclick={speichern} disabled={speichert || text === gespeichert}>Speichern</button>
  </div>
  {#if meldung}<p class="leise klein">{meldung}</p>{/if}
  {#if fehler}<p class="fehler">{fehler}</p>{/if}
</section>

<p class="leise klein">
  Gilt für neue Abschriften. Bereits abgeschriebene Texte korrigierst du in der jeweiligen Geschichte über
  „Text korrigieren“.
</p>

<style>
  textarea {
    width: 100%;
    box-sizing: border-box;
    font: inherit;
    line-height: 1.6;
    padding: 0.7rem;
    border-radius: 10px;
    border: 1px solid var(--linie);
    resize: vertical;
  }
</style>
