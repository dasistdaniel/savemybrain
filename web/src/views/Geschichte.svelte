<script lang="ts">
  import { onDestroy } from 'svelte'
  import Einordnung from '../components/Einordnung.svelte'
  import Fotos from '../components/Fotos.svelte'
  import Einladen from '../components/Einladen.svelte'
  import NamenFeld from '../components/NamenFeld.svelte'
  import Rekorder from '../components/Rekorder.svelte'
  import Wann from '../components/Wann.svelte'
  import { api, datumText, eintragLink, wannText, type Geschichte, type Nachfrage, type NachfragenModus } from '../lib/api'
  import { sichern } from '../lib/upload'
  import { zustand } from '../lib/zustand.svelte'

  type Props = { id: string }
  let { id }: Props = $props()

  let g = $state<Geschichte | null>(null)
  let fehler = $state('')
  let bearbeiten = $state(false)
  let neuTitel = $state('')
  let neuPassiert = $state<string | null>(null)
  let neuKategorie = $state<string | null>(null)
  let neuTags = $state<string[]>([])
  let ergaenzen = $state(false)
  let antwortAuf = $state<Nachfrage | null>(null)
  let neuModus = $state<NachfragenModus>('auto')
  let neuPersonen = $state<string[]>([])
  let neuOrte = $state<string[]>([])
  let bekanntePersonen = $state<string[]>([])
  let bekannteOrte = $state<string[]>([])
  let speichert = $state(false)
  let fortschritt = $state(0)
  let abfrage: number | undefined

  async function laden() {
    try {
      g = await api.geschichte(id)
      fehler = ''
    } catch (e) {
      fehler = 'Geschichte nicht gefunden.'
    }
    clearTimeout(abfrage)
    // Solange der PC noch arbeitet, nachsehen. Nach der Abschrift kommen Tags und Nachfragen schnell.
    if (g?.aufnahmen.some((a) => a.abschrift === 'offen')) abfrage = window.setTimeout(laden, 30000)
    else if (g?.in_arbeit) abfrage = window.setTimeout(laden, 10000)
  }

  $effect(() => {
    id
    laden().then(() => {
      // Von der Startseite: #/geschichte/<id>?nachfrage=<nid> öffnet gleich den Rekorder
      const nid = new URLSearchParams(zustand.route.split('?')[1] ?? '').get('nachfrage')
      const n = g?.nachfragen.find((x) => x.id === nid)
      if (n) beantworten(n)
    })
  })

  function beantworten(n: Nachfrage | null) {
    antwortAuf = n
    ergaenzen = true
  }

  async function verwerfen(n: Nachfrage) {
    try {
      g = await api.nachfrageVerwerfen(id, n.id)
    } catch (e) {
      fehler = (e as Error).message
    }
  }
  onDestroy(() => clearTimeout(abfrage))

  function startBearbeiten() {
    if (!g) return
    neuTitel = g.titel
    neuPassiert = g.passiert
    neuKategorie = g.kategorie
    neuTags = [...g.tags]
    neuModus = g.nachfragen_modus
    neuPersonen = [...g.personen]
    neuOrte = [...g.orte]
    bearbeiten = true
    // Vorschläge: alle Namen und anderen Namen, die es schon gibt
    const namen = (l: { name: string; auch: string[] }[]) => l.flatMap((e) => [e.name, ...e.auch])
    api.verzeichnis('personen').then((l) => (bekanntePersonen = namen(l)), () => {})
    api.verzeichnis('orte').then((l) => (bekannteOrte = namen(l)), () => {})
  }

  async function speichernMeta() {
    if (!g) return
    try {
      g = await api.aendern(g.id, {
        titel: neuTitel,
        passiert: neuPassiert,
        kategorie: neuKategorie,
        tags: $state.snapshot(neuTags),
        personen: $state.snapshot(neuPersonen),
        orte: $state.snapshot(neuOrte),
        nachfragen_modus: neuModus
      })
      bearbeiten = false
    } catch (e) {
      fehler = (e as Error).message
    }
  }

  async function ergaenzt(blob: Blob, mime: string, dauer: number) {
    speichert = true
    fortschritt = 0
    try {
      g = await sichern(
        {
          id: crypto.randomUUID(),
          blob,
          mime,
          dauer,
          erstellt: Date.now(),
          geschichteId: id,
          nachfrageId: antwortAuf?.id ?? null,
          titel: antwortAuf ? `Antwort zu „${g?.titel}"` : `Ergänzung zu „${g?.titel}"`
        },
        (a) => (fortschritt = a)
      )
      ergaenzen = false
      antwortAuf = null
      laden()
    } catch {
      fehler = 'Hochladen hat nicht geklappt. Die Aufnahme ist auf diesem Gerät gesichert, siehe Startseite.'
    } finally {
      speichert = false
    }
  }

  let korrigiere = $state<string | null>(null)
  let korrekturText = $state('')

  function startKorrektur(datei: string, text: string) {
    korrigiere = datei
    korrekturText = text
  }

  async function speichernKorrektur() {
    if (!g || !korrigiere) return
    speichert = true
    try {
      g = await api.abschriftKorrigieren(g.id, korrigiere, korrekturText)
      korrigiere = null
      fehler = ''
    } catch (e) {
      fehler = (e as Error).message
    } finally {
      speichert = false
    }
  }

  function absaetze(text: string) {
    return text.split(/\n\s*\n/).map((t) => t.trim()).filter(Boolean)
  }
</script>

<p><a href="#/zeitleiste">← Zeitleiste</a></p>

{#if fehler && !g}
  <p class="fehler">{fehler}</p>
{:else if g}
  {#if bearbeiten}
    <section class="karte">
      <label>Titel <input bind:value={neuTitel} maxlength="200" /></label>
      <label>Wann ist das passiert? <Wann bind:wert={neuPassiert} /></label>
      <Einordnung bind:kategorie={neuKategorie} bind:tags={neuTags} />
      <NamenFeld titel="Personen" bind:werte={neuPersonen} bekannt={bekanntePersonen} platzhalter="z. B. Erika, Mutter, Onkel Heinz" />
      <NamenFeld titel="Orte" bind:werte={neuOrte} bekannt={bekannteOrte} platzhalter="z. B. Hamburg, Zandvoort" />
      <label>
        Nachfragen vom PC
        <select bind:value={neuModus}>
          <option value="auto">Automatisch (nicht bei belastenden Themen)</option>
          <option value="an">Immer</option>
          <option value="aus">Nie</option>
        </select>
      </label>
      <div class="knoepfe">
        <button class="haupt" onclick={speichernMeta}>Speichern</button>
        <button class="leise" onclick={() => (bearbeiten = false)}>Abbrechen</button>
      </div>
    </section>
  {:else}
    <header>
      <h1>{g.titel}</h1>
      <p class="leise">
        {wannText(g.passiert)}
        · <button class="link" onclick={startBearbeiten}>bearbeiten</button>
      </p>
      {#if g.frage && g.frage !== g.titel}<p class="frage">„{g.frage}"</p>{/if}
      {#if g.kategorie || g.tags.length}
        <div class="chips">
          {#if g.kategorie}<a class="chip kategorie" href="#/zeitleiste?kategorie={encodeURIComponent(g.kategorie)}">{g.kategorie}</a>{/if}
          {#each g.tags as t (t)}<a class="chip" href="#/zeitleiste?tag={encodeURIComponent(t)}">{t}</a>{/each}
        </div>
      {/if}
      {#if g.personen.length || g.orte.length}
        <div class="chips namen">
          {#each g.personen as p (p)}<a class="chip person" href={eintragLink('personen', p)}>👤 {p}</a>{/each}
          {#each g.orte as o (o)}<a class="chip ort" href={eintragLink('orte', o)}>📍 {o}</a>{/each}
        </div>
      {/if}
    </header>
  {/if}

  <Fotos {g} geaendert={(neu) => (g = neu)} />

  {#each g.aufnahmen as a (a.datei)}
    <section class="karte aufnahme">
      <p class="leise klein">{a.von === zustand.ich?.user ? 'Erzählt' : `${a.von} erzählt`} am {datumText(a.aufgenommen)}</p>
      {#if a.nachfrage}<p class="frage">Nachfrage: „{a.nachfrage}"</p>{/if}
      {#if a.typ === 'video'}
        <!-- svelte-ignore a11y_media_has_caption -->
        <video src={a.url} controls playsinline preload="metadata">
          {#if a.vtt}<track kind="captions" src={a.vtt} srclang="de" label="Deutsch" />{/if}
        </video>
      {:else}
        <audio src={a.url} controls preload="metadata"></audio>
      {/if}
      {#if korrigiere === a.datei}
        <textarea bind:value={korrekturText} rows={Math.min(20, Math.max(6, Math.ceil(korrekturText.length / 45)))}></textarea>
        <p class="leise klein">Absätze mit einer Leerzeile trennen. Die Aufnahme selbst bleibt unverändert.</p>
        <div class="knoepfe">
          <button class="haupt" onclick={speichernKorrektur} disabled={speichert}>Speichern</button>
          <button class="leise" onclick={() => (korrigiere = null)}>Abbrechen</button>
        </div>
      {:else if a.text}
        <div class="text">
          {#each absaetze(a.text) as p}<p>{p}</p>{/each}
        </div>
        <p class="leise klein">
          <button class="link" onclick={() => startKorrektur(a.datei, a.text ?? '')}>Text korrigieren</button>
        </p>
      {:else if a.abschrift === 'fehler'}
        <p class="fehler klein">
          Das Abschreiben hat nicht geklappt. Die Aufnahme selbst ist sicher.
          <button class="link" onclick={async () => { g = await api.neuAbschreiben(id, a.datei); laden() }}>
            Erneut versuchen
          </button>
        </p>
      {:else if a.abschrift === 'fertig'}
        <p class="leise klein">
          In dieser Aufnahme wurde keine Sprache erkannt.
          <button class="link" onclick={() => startKorrektur(a.datei, '')}>Text selbst eintragen</button>
        </p>
      {:else}
        <p class="leise klein">Abschrift folgt, sobald der PC sie bearbeitet hat.</p>
      {/if}
    </section>
  {/each}

  {#if speichert}
    <section class="karte mitte">
      <p>Wird gesichert … {Math.round(fortschritt * 100)} %</p>
      <progress value={fortschritt} max="1"></progress>
    </section>
  {:else if ergaenzen}
    <section class="karte">
      {#if antwortAuf}
        <p class="abschnitt">Nachfrage</p>
        <h2>{antwortAuf.text}</h2>
      {:else}
        <h2>Etwas ergänzen</h2>
      {/if}
      <Rekorder onfertig={ergaenzt} />
      <p class="mitte">
        <button class="link" onclick={() => { ergaenzen = false; antwortAuf = null }}>Abbrechen</button>
      </p>
    </section>
  {:else}
    {#if g.nachfragen.length}
      <section class="karte nachfragen">
        <h2>Nachfragen</h2>
        {#each g.nachfragen as n (n.id)}
          <div class="nachfrage">
            <p>{n.text}</p>
            <div class="knoepfe">
              <button class="haupt" onclick={() => beantworten(n)}>Beantworten</button>
              <button class="leise" onclick={() => verwerfen(n)}>Nicht fragen</button>
            </div>
          </div>
        {/each}
      </section>
    {:else if g.ki_sensibel && g.nachfragen_modus === 'auto'}
      <p class="leise klein mitte">Zu dieser Geschichte stellt der PC keine Nachfragen. Ändern kannst du das unter „bearbeiten“.</p>
    {/if}
    <p class="mitte"><button onclick={() => beantworten(null)}>＋ Etwas ergänzen</button></p>
  {/if}

  {#if !ergaenzen && !speichert && !bearbeiten}
    <Einladen geschichte={{ id: g.id, titel: g.titel }} geaendert={laden} />
  {/if}

  {#if fehler}<p class="fehler">{fehler}</p>{/if}
  <p class="leise klein mitte">Ablage: <code>{g.pfad}</code></p>
{/if}

<style>
  header h1 {
    margin-bottom: 0.2rem;
  }
  .namen {
    margin-top: 0.4rem;
  }
  .frage {
    font-style: italic;
    color: var(--text-2);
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
    margin: 0 0 0.5rem;
  }
  video,
  audio {
    width: 100%;
    border-radius: 12px;
  }
  .text p {
    line-height: 1.65;
    margin: 0.8rem 0;
  }
  progress {
    width: 100%;
  }
  textarea {
    width: 100%;
    box-sizing: border-box;
    font: inherit;
    line-height: 1.6;
    padding: 0.7rem;
    border-radius: 10px;
    border: 1px solid var(--linie);
    background: inherit;
    color: inherit;
    resize: vertical;
  }
  code {
    font-size: 0.8rem;
    word-break: break-all;
  }
</style>
