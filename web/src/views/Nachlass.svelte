<script lang="ts">
  /** Für die Person mit dem Nachlassbrief: Code eingeben, warten, danach Überblick und Herunterladen. */
  import Download from '@lucide/svelte/icons/download'
  import { onMount } from 'svelte'
  import { api, tagText } from '../lib/api'
  import { gehe, zustand } from '../lib/zustand.svelte'

  type Props = { woerter: string }
  let { woerter }: Props = $props()

  let text = $state('')
  let fehler = $state('')
  let laeuft = $state(false)
  let wartet = $state<{ von: string; frei_ab: number } | null>(null)

  onMount(() => {
    if (!woerter) return
    try {
      text = decodeURIComponent(woerter).replaceAll('-', ' ')
    } catch {}
    // Der Code soll nicht im Verlauf des Browsers stehen bleiben
    history.replaceState(null, '', '#/nachlass')
  })

  async function eingeben(e: SubmitEvent) {
    e.preventDefault()
    fehler = ''
    laeuft = true
    try {
      const r = await api.nachlassCode(text)
      text = ''
      const ich = await api.ich().catch(() => null)
      if (r.frei && ich?.verwalter) {
        zustand.ich = ich
        gehe('#/nachlass')
      } else {
        // Angemeldet ist hier der Erzähler selbst: ihm zeigt die App jetzt die Warnung
        zustand.ich = ich
        wartet = r
      }
    } catch (x) {
      fehler = (x as Error).message
    } finally {
      laeuft = false
    }
  }
</script>

{#if zustand.ich?.verwalter}
  <h1>Die Erinnerungen von {zustand.ich.anzeigename}</h1>
  <p>
    Du kannst hier alles lesen und anhören. <strong>Geändert oder gelöscht werden kann nichts</strong>, du kannst also
    nichts falsch machen.
  </p>
  <section class="karte">
    <h2>Als Erstes: sichern</h2>
    <p>
      Lade alles als eine Datei herunter und bewahre sie an zwei Orten auf, zum Beispiel auf deinem Computer und auf
      einem USB-Stick. Die Datei funktioniert auch noch, wenn es diese Seite einmal nicht mehr gibt.
    </p>
    <p><a class="knopf haupt" href="/api/herunterladen" download><Download size={18} /> Alles herunterladen</a></p>
    <p class="leise klein">Das kann lange dauern, je nachdem, wie viele Aufnahmen es gibt. Am besten im WLAN. In der Datei liegt eine Anleitung („LIES-MICH“).</p>
  </section>
  <section class="karte">
    <h2>Dann: der Familie zeigen</h2>
    <p>
      Unter <a href="#/einstellungen/familie">Familie</a> gibst du anderen einen eigenen Link. Dort entscheidest du auch,
      was sie sehen. Manche <a href="#/zeitleiste">Geschichten</a> waren bisher privat. Überlege in Ruhe, ob du sie
      zeigen möchtest.
    </p>
  </section>
{:else if wartet}
  <section class="buehne">
    <p class="abschnitt">Der Code stimmt</p>
    <h1>Bitte warte bis zum {tagText(wartet.frei_ab)}</h1>
  </section>
  <section class="danach">
    <p>
      So lange bleibt alles verschlossen, falls der Code aus Versehen eingegeben wurde. {wartet.von} wird jetzt
      gewarnt und kann es stoppen.
    </p>
    <p><strong>Danach gibst du die 12 Wörter hier noch einmal ein.</strong> Schreib dir den Tag auf und bewahre den Brief gut auf.</p>
  </section>
{:else}
  <section class="buehne">
    <h1>Nachlass öffnen</h1>
    <p class="abschnitt">Für Menschen, die einen Nachlassbrief mit 12 Wörtern haben.</p>
  </section>
  <form class="danach" onsubmit={eingeben}>
    <label>
      Die 12 Wörter, der Reihe nach
      <textarea bind:value={text} rows="4" maxlength="500" autocomplete="off" autocapitalize="words" spellcheck="false" required></textarea>
    </label>
    <p class="leise klein">
      Beim ersten Mal beginnt damit eine Wartezeit von 30 Tagen. Wer das Archiv angelegt hat, wird gewarnt. Nach der
      Wartezeit öffnet sich hier das ganze Archiv.
    </p>
    <button class="haupt" disabled={laeuft || !text.trim()}>Weiter</button>
    {#if fehler}<p class="fehler" role="alert">{fehler}</p>{/if}
  </form>
  <p class="mitte klein"><a href="#/">Zur Startseite</a></p>
{/if}

<style>
  .danach {
    padding: 0.8rem 0.4rem;
  }
  .karte h2 {
    margin-top: 0;
  }
</style>
