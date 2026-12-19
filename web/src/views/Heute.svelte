<script lang="ts">
  import { onMount } from 'svelte'
  import Einordnung from '../components/Einordnung.svelte'
  import FotoWahl from '../components/FotoWahl.svelte'
  import Rekorder from '../components/Rekorder.svelte'
  import Wann from '../components/Wann.svelte'
  import { api, type Frage, type NachfrageOffen } from '../lib/api'
  import { ablage, type Wartend } from '../lib/ablage'
  import { sichern } from '../lib/upload'
  import { gehe } from '../lib/zustand.svelte'

  let frage = $state<Frage | null>(null)
  let offen = $state(0)
  let gesamt = $state(0)
  let ueberspringen = $state(0)
  let ohneFrage = $state(false)

  let aufnahme = $state<{ blob: Blob; mime: string; dauer: number; url: string } | null>(null)
  let titel = $state('')
  let passiert = $state<string | null>(null)
  let kategorie = $state<string | null>(null)
  let tags = $state<string[]>([])
  let fotos = $state<File[]>([])
  let speichert = $state(false)
  let fortschritt = $state(0)
  let fehler = $state('')
  let wartend = $state<Wartend[]>([])

  async function frageLaden() {
    const r = await api.frageHeute(ueberspringen)
    frage = r.frage
    offen = r.offen
    gesamt = r.gesamt
  }

  async function wartendLaden() {
    wartend = (await ablage.alle()).sort((a, b) => a.erstellt - b.erstellt)
  }

  let nachfragen = $state<NachfrageOffen[]>([])
  // Je Geschichte nur die erste offene Nachfrage, damit es abwechslungsreich bleibt
  const auswahl = $derived(
    nachfragen.filter((n, i) => nachfragen.findIndex((m) => m.geschichte_id === n.geschichte_id) === i).slice(0, 3)
  )

  async function nachfragenLaden() {
    try {
      nachfragen = await api.nachfragen()
    } catch {}
  }

  async function nachfrageVerwerfen(n: NachfrageOffen) {
    await api.nachfrageVerwerfen(n.geschichte_id, n.id)
    await nachfragenLaden()
  }

  onMount(() => {
    frageLaden()
    wartendLaden()
    nachfragenLaden()
    // Handy aus der Tasche, App wieder vorne: neue Nachfragen holen; sonst jede Minute
    const sichtbar = () => document.visibilityState === 'visible' && nachfragenLaden()
    document.addEventListener('visibilitychange', sichtbar)
    const uhr = window.setInterval(() => document.visibilityState === 'visible' && nachfragenLaden(), 60000)
    return () => {
      document.removeEventListener('visibilitychange', sichtbar)
      clearInterval(uhr)
    }
  })

  function andereFrage() {
    ueberspringen++
    frageLaden()
  }

  function fertig(blob: Blob, mime: string, dauer: number) {
    aufnahme = { blob, mime, dauer, url: URL.createObjectURL(blob) }
    titel = ''
    passiert = null
    kategorie = null
    tags = []
    fotos = []
  }

  function verwerfen() {
    if (!confirm('Diese Aufnahme wirklich verwerfen?')) return
    if (aufnahme) URL.revokeObjectURL(aufnahme.url)
    aufnahme = null
  }

  async function speichern() {
    if (!aufnahme) return
    const f = ohneFrage ? null : frage?.text ?? null
    const w: Wartend = {
      id: crypto.randomUUID(),
      blob: aufnahme.blob,
      mime: aufnahme.mime,
      dauer: aufnahme.dauer,
      erstellt: Date.now(),
      titel: titel.trim() || f || 'Ohne Titel',
      passiert,
      frage: f,
      // Mit Frage kommt die Kategorie vom Server (Lebensabschnitt der Frage)
      kategorie: f ? null : kategorie,
      tags: $state.snapshot(tags),
      fotos: [...fotos]
    }
    await hochladen(w)
  }

  async function hochladen(w: Wartend) {
    speichert = true
    fehler = ''
    fortschritt = 0
    try {
      const g = await sichern(w, (a) => (fortschritt = a))
      if (aufnahme) URL.revokeObjectURL(aufnahme.url)
      aufnahme = null
      fotos = []
      gehe(`#/geschichte/${g.id}`)
    } catch (e) {
      fehler = 'Hochladen hat nicht geklappt. Die Aufnahme ist auf diesem Gerät gesichert und kann später erneut gesendet werden.'
      aufnahme = null
      await wartendLaden()
    } finally {
      speichert = false
    }
  }

  async function wartendVerwerfen(w: Wartend) {
    if (!confirm(`„${w.titel ?? 'Ergänzung'}" endgültig verwerfen?`)) return
    await ablage.loeschen(w.id)
    await wartendLaden()
  }
</script>

{#if wartend.length && !speichert}
  <section class="karte warnung">
    <h2>Noch nicht hochgeladen</h2>
    {#each wartend as w (w.id)}
      <div class="zeile">
        <span>{w.titel ?? 'Ergänzung zu einer Geschichte'} · {Math.round((w.blob.size + (w.fotos ?? []).reduce((s, f) => s + f.size, 0)) / 1e6)} MB</span>
        <span class="knoepfe">
          <button onclick={() => hochladen(w)}>Senden</button>
          <button class="leise" onclick={() => wartendVerwerfen(w)}>Verwerfen</button>
        </span>
      </div>
    {/each}
  </section>
{/if}

{#if speichert}
  <section class="karte mitte">
    <h2>Wird gesichert …</h2>
    <progress value={fortschritt} max="1"></progress>
    <p class="leise">{Math.round(fortschritt * 100)} %. Bitte die Seite offen lassen.</p>
  </section>
{:else if aufnahme}
  <section class="karte">
    <h2>Deine Aufnahme</h2>
    {#if aufnahme.mime.startsWith('video')}
      <!-- svelte-ignore a11y_media_has_caption -->
      <video src={aufnahme.url} controls playsinline></video>
    {:else}
      <audio src={aufnahme.url} controls></audio>
    {/if}
    <label>
      Titel
      <input bind:value={titel} placeholder={(!ohneFrage && frage?.text) || 'Worum geht es?'} maxlength="200" />
    </label>
    <label>
      Wann ist das passiert?
      <Wann bind:wert={passiert} />
    </label>
    <p class="leise klein">Ungefähr reicht. Ohne Jahr landet die Geschichte unter „ohne Datum".</p>
    {#if ohneFrage || !frage}
      <Einordnung bind:kategorie bind:tags />
    {:else}
      <p class="leise klein">Kategorie: {frage.abschnitt}. Tags vergibt der PC nach dem Abschreiben, ändern kannst du sie in der Geschichte.</p>
    {/if}
    <FotoWahl bind:fotos />
    <div class="knoepfe">
      <button class="haupt" onclick={speichern}>Speichern</button>
      <button class="leise" onclick={verwerfen}>Verwerfen</button>
    </div>
    {#if fehler}<p class="fehler">{fehler}</p>{/if}
  </section>
{:else}
  <section class="karte frage">
    {#if ohneFrage}
      <p class="abschnitt">Freie Geschichte</p>
      <h1>Was fällt dir gerade ein?</h1>
      <button class="link" onclick={() => (ohneFrage = false)}>Zurück zur Frage des Tages</button>
    {:else if frage}
      <p class="abschnitt">Frage des Tages · {frage.abschnitt}</p>
      <h1>{frage.text}</h1>
      <div class="knoepfe">
        <button class="link" onclick={andereFrage}>Andere Frage</button>
        <button class="link" onclick={() => (ohneFrage = true)}>Ohne Frage erzählen</button>
      </div>
    {:else}
      <h1>Alle Fragen beantwortet</h1>
      <p>Du kannst trotzdem jederzeit frei erzählen.</p>
    {/if}
  </section>

  <section class="karte">
    <Rekorder onfertig={fertig} />
  </section>

  {#if gesamt}
    <p class="leise mitte klein">{gesamt - offen} von {gesamt} Fragen beantwortet</p>
  {/if}

  {#if nachfragen.length}
    <section class="karte">
      <h2>Nachfragen zu deinen Geschichten</h2>
      {#each auswahl as n (n.id)}
        <div class="nachfrage">
          <p class="leise klein">zu „{n.titel}"</p>
          <p class="text">{n.text}</p>
          <div class="knoepfe">
            <a class="knopf" href="#/geschichte/{n.geschichte_id}?nachfrage={n.id}">Beantworten</a>
            <button class="leise" onclick={() => nachfrageVerwerfen(n)}>Nicht fragen</button>
          </div>
        </div>
      {/each}
      {#if nachfragen.length > auswahl.length}
        <p class="leise klein">Noch {nachfragen.length - auswahl.length} weitere in den einzelnen Geschichten.</p>
      {/if}
    </section>
  {/if}
  {#if fehler}<p class="fehler">{fehler}</p>{/if}
{/if}

<style>
  .frage h1 {
    font-size: 1.6rem;
    line-height: 1.3;
    margin: 0.3rem 0 0.8rem;
  }
  .abschnitt {
    color: var(--akzent);
    font-size: 0.85rem;
    text-transform: uppercase;
    letter-spacing: 0.05em;
    margin: 0;
  }
  .nachfrage {
    padding: 0.6rem 0;
    border-top: 1px solid var(--linie);
  }
  .nachfrage p {
    margin: 0 0 0.3rem;
  }
  .nachfrage .text {
    font-weight: 600;
    margin-bottom: 0.5rem;
  }
  .knopf {
    display: inline-block;
    padding: 0.6rem 1.1rem;
    border-radius: 10px;
    background: var(--akzent);
    color: #fff;
    font-weight: 600;
    text-decoration: none;
  }
  .warnung {
    border-left: 4px solid var(--gelb);
  }
  .zeile {
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 0.5rem;
    flex-wrap: wrap;
    padding: 0.4rem 0;
  }
  video,
  audio {
    width: 100%;
    border-radius: 12px;
  }
  progress {
    width: 100%;
    height: 12px;
  }
</style>
