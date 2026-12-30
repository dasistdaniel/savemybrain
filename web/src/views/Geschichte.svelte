<script lang="ts">
  import ArrowLeft from '@lucide/svelte/icons/arrow-left'
  import ImagePlus from '@lucide/svelte/icons/image-plus'
  import MapPin from '@lucide/svelte/icons/map-pin'
  import Lock from '@lucide/svelte/icons/lock'
  import Users from '@lucide/svelte/icons/users'
  import Mic from '@lucide/svelte/icons/mic'
  import Pencil from '@lucide/svelte/icons/pencil'
  import Trash2 from '@lucide/svelte/icons/trash-2'
  import User from '@lucide/svelte/icons/user'
  import { onDestroy } from 'svelte'
  import Einordnung from '../components/Einordnung.svelte'
  import Fotos from '../components/Fotos.svelte'
  import Einladen from '../components/Einladen.svelte'
  import FreigabeWahl from '../components/FreigabeWahl.svelte'
  import NamenFeld from '../components/NamenFeld.svelte'
  import Rekorder from '../components/Rekorder.svelte'
  import Spieler from '../components/Spieler.svelte'
  import Wann from '../components/Wann.svelte'
  import { api, datumText, eintragLink, istTagebuch, namenText, wannText, type Geschichte, type Zugang } from '../lib/api'
  import { sichern } from '../lib/upload'
  import { gehe, zustand } from '../lib/zustand.svelte'

  type Props = { id: string }
  let { id }: Props = $props()

  // Mit dem Nachlass-Code angemeldet: nur lesen und freigeben
  const verwalter = $derived(zustand.ich?.verwalter ?? false)
  let g = $state<Geschichte | null>(null)
  // Zurück und die Schlagworte führen auf den Zeitstrahl, auf dem die Geschichte steht
  const strahl = $derived(g && istTagebuch(g.tags) ? '#/zeitleiste/tagebuch' : '#/zeitleiste')
  let fotos = $state<{ hinzufuegen: () => void } | null>(null)
  let fehler = $state('')
  let bearbeiten = $state(false)
  let neuTitel = $state('')
  let neuPassiert = $state<string | null>(null)
  let neuKategorie = $state<string | null>(null)
  let neuTags = $state<string[]>([])
  let ergaenzen = $state(false)
  let neuNurZuhause = $state(false)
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
    // Solange der PC noch arbeitet, nachsehen. Nach der Abschrift kommen Tags, Personen und Orte schnell.
    if (g?.aufnahmen.some((a) => a.abschrift === 'offen')) abfrage = window.setTimeout(laden, 30000)
    else if (g?.in_arbeit) abfrage = window.setTimeout(laden, 10000)
  }

  $effect(() => {
    id
    laden()
  })

  onDestroy(() => clearTimeout(abfrage))

  function startBearbeiten() {
    if (!g) return
    neuTitel = g.titel
    neuPassiert = g.passiert
    neuKategorie = g.kategorie
    neuTags = [...g.tags]
    neuNurZuhause = g.nur_zuhause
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
        nur_zuhause: neuNurZuhause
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
          titel: `Ergänzung zu „${g?.titel}“`
        },
        (a) => (fortschritt = a)
      )
      ergaenzen = false
      laden()
    } catch {
      fehler = 'Hochladen hat nicht geklappt. Die Aufnahme ist auf diesem Gerät gesichert, siehe Startseite.'
    } finally {
      speichert = false
    }
  }

  let zugaenge = $state<Zugang[]>([])
  let freigeben = $state(false)
  let freigabe = $state('privat')
  let fuer = $state<number[]>([])
  let spaeter = $state(false)

  async function startFreigeben() {
    if (!g) return
    try {
      zugaenge = await api.zugaenge()
      freigabe = g.freigabe
      fuer = g.fuer.map((z) => z.id)
      spaeter = g.spaeter
      freigeben = true
    } catch (e) {
      fehler = (e as Error).message
    }
  }

  async function speichernFreigabe() {
    try {
      g = await api.aendern(id, { freigabe, fuer: $state.snapshot(fuer), ...(verwalter ? {} : { spaeter }) })
      freigeben = false
    } catch (e) {
      fehler = (e as Error).message
    }
  }

  let loeschen = $state(false)

  async function archivieren() {
    speichert = true
    try {
      await api.archivieren(id)
      clearTimeout(abfrage)
      gehe(strahl)
    } catch (e) {
      fehler = (e as Error).message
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

<a class="zurueck" href={strahl}><ArrowLeft size={18} /> {strahl === '#/zeitleiste' ? 'Zeitleiste' : 'Tagebuch'}</a>

{#if fehler && !g}
  <p class="fehler">{fehler}</p>
{:else if g}
  <div class="spalten">
  <div>
  {#if bearbeiten}
    <section class="karte">
      <label>Titel <input bind:value={neuTitel} maxlength="200" /></label>
      <label>Wann ist das passiert? <Wann bind:wert={neuPassiert} /></label>
      <Einordnung bind:kategorie={neuKategorie} bind:tags={neuTags} />
      <NamenFeld titel="Personen" bind:werte={neuPersonen} bekannt={bekanntePersonen} platzhalter="z. B. Erika, Mutter, Onkel Heinz" />
      <NamenFeld titel="Orte" bind:werte={neuOrte} bekannt={bekannteOrte} platzhalter="z. B. Hamburg, Zandvoort" />
      <label class="haken">
        <input type="checkbox" bind:checked={neuNurZuhause} />
        <span>Nie an ein fremdes Sprachmodell schicken</span>
      </label>
      <div class="knoepfe">
        <button class="haupt" onclick={speichernMeta}>Speichern</button>
        <button class="leise" onclick={() => (bearbeiten = false)}>Abbrechen</button>
      </div>
    </section>
  {:else}
    <header>
      <h1>{g.titel}</h1>
      <div class="kopfzeile">
        <p class="leise">{wannText(g.passiert)}</p>
        {#if !verwalter}<button onclick={startBearbeiten}><Pencil size={16} /> Bearbeiten</button>{/if}
      </div>
      {#if g.gefragt_von}<p class="frage">{g.gefragt_von} fragte: „{g.frage}“</p>
      {:else if g.frage && g.frage !== g.titel}<p class="frage">„{g.frage}“</p>{/if}
    </header>
  {/if}

  <Fotos bind:this={fotos} {g} geaendert={verwalter ? undefined : (neu) => (g = neu)} />

  {#each g.aufnahmen as a (a.datei)}
    <section class="karte aufnahme">
      <p class="leise klein">{a.von !== zustand.ich?.user ? `${a.von} erzählt` : verwalter ? `${zustand.ich?.anzeigename} erzählt` : 'Erzählt'} am {datumText(a.aufgenommen)}</p>
      {#if a.nachfrage}<p class="frage">Nachfrage: „{a.nachfrage}“</p>{/if}
      {#if a.typ === 'video'}
        <!-- svelte-ignore a11y_media_has_caption -->
        <video src={a.url} controls playsinline preload="metadata">
          {#if a.vtt}<track kind="captions" src={a.vtt} srclang="de" label="Deutsch" />{/if}
        </video>
      {:else}
        <Spieler src={a.url} />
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
        {#if !verwalter}
          <p class="leise klein">
            <button class="link" onclick={() => startKorrektur(a.datei, a.text ?? '')}>Text korrigieren</button>
          </p>
        {/if}
      {:else if verwalter}
        <p class="leise klein">Zum Lesen gibt es hier nichts, nur zum Anhören.</p>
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

  </div>
  <aside>
  {#if !bearbeiten}
    <div class="einordnung">
      {#if g.kategorie || g.tags.length}
        <div class="chips">
          {#if g.kategorie}<a class="chip kategorie" href="{strahl}?kategorie={encodeURIComponent(g.kategorie)}">{g.kategorie}</a>{/if}
          {#each g.tags as t (t)}<a class="chip" href={istTagebuch([t]) ? strahl : `${strahl}?tag=${encodeURIComponent(t)}`}>{t}</a>{/each}
        </div>
      {/if}
      {#if verwalter}
        <div class="chips namen">
          {#each [...g.personen, ...g.orte] as n, i (i)}<span class="chip">{n}</span>{/each}
        </div>
      {:else if g.personen.length || g.orte.length}
        <div class="chips namen">
          {#each g.personen as p (p)}<a class="chip person" href={eintragLink('personen', p)}><User size={15} /> {p}</a>{/each}
          {#each g.orte as o (o)}<a class="chip ort" href={eintragLink('orte', o)}><MapPin size={15} /> {o}</a>{/each}
        </div>
      {/if}
    </div>
  {/if}

  {#if !bearbeiten}
    {#if freigeben}
      <section class="karte">
        <FreigabeWahl {zugaenge} bind:freigabe bind:fuer bind:spaeter />
        <div class="knoepfe">
          <button class="haupt" onclick={speichernFreigabe} disabled={freigabe === 'personen' && !fuer.length}>Speichern</button>
          <button class="leise" onclick={() => (freigeben = false)}>Abbrechen</button>
        </div>
      </section>
    {:else}
      <p class="sichtbar klein">
        {#if g.freigabe === 'privat'}
          <Lock size={16} /> {verwalter ? 'Die Familie sieht das nicht.' : 'Nur du siehst das.'}
        {:else}
          <Users size={16} />
          {#if g.spaeter}
            Nach deinem Tod {g.fuer.length === 1 ? 'kann' : 'können'} {g.fuer.length ? `nur ${namenText(g.fuer.map((z) => z.name))}` : 'alle aus der Familie'} das sehen.
          {:else if g.fuer.length}
            Außer dir {g.fuer.length > 1 ? 'können' : 'kann'} nur {namenText(g.fuer.map((z) => z.name))} das sehen.
          {:else}
            Alle aus der Familie können das sehen.
          {/if}
        {/if}
        <button class="link" onclick={startFreigeben}>Ändern</button>
      </p>
    {/if}
  {/if}

  {#if speichert}
    <section class="karte mitte">
      <p>Wird gesichert … {Math.round(fortschritt * 100)} %</p>
      <progress value={fortschritt} max="1"></progress>
    </section>
  {:else if ergaenzen}
    <section class="karte">
      <h2>Etwas ergänzen</h2>
      <Rekorder onfertig={ergaenzt} />
      <p class="mitte">
        <button class="link" onclick={() => (ergaenzen = false)}>Abbrechen</button>
      </p>
    </section>
  {:else if !verwalter}
    <div class="knoepfe dazu">
      <button onclick={() => (ergaenzen = true)}><Mic size={18} /> Etwas ergänzen</button>
      <button onclick={() => fotos?.hinzufuegen()}><ImagePlus size={18} /> Fotos hinzufügen</button>
    </div>
  {/if}

  {#if !ergaenzen && !speichert && !bearbeiten && !verwalter}
    <Einladen geschichte={{ id: g.id, titel: g.titel }} geaendert={laden} />
  {/if}

  {#if !ergaenzen && !speichert && !bearbeiten && !verwalter}
    {#if loeschen}
      <section class="karte">
        <h2>Geschichte löschen?</h2>
        <p>
          Sie kommt erst ins Archiv und verschwindet aus Zeitleiste und Suche. Unter Einstellungen → Archiv kannst du sie
          zurückholen oder nach einer Frist endgültig löschen.
        </p>
        <div class="knoepfe">
          <button class="haupt" onclick={archivieren}>Ins Archiv verschieben</button>
          <button class="leise" onclick={() => (loeschen = false)}>Abbrechen</button>
        </div>
      </section>
    {:else}
      <p class="mitte"><button class="leise" onclick={() => (loeschen = true)}><Trash2 size={18} /> Geschichte löschen</button></p>
    {/if}
  {/if}

  {#if fehler}<p class="fehler">{fehler}</p>{/if}
  {#if !verwalter}<p class="leise klein mitte">Ablage: <code>{g.pfad}</code></p>{/if}
  </aside>
  </div>
{/if}

<style>
  header h1 {
    font-size: 2rem;
    margin-bottom: 0.3rem;
  }
  .kopfzeile {
    display: flex;
    justify-content: space-between;
    align-items: center;
  }
  .kopfzeile p {
    margin: 0;
  }
  .frage {
    font-family: var(--erzaehlschrift);
    font-style: italic;
    color: var(--text-2);
  }
  .aufnahme > .klein:first-child {
    margin-top: 0;
  }
  .text {
    margin-top: 1.2rem;
  }
  .text p {
    font-family: var(--erzaehlschrift);
    font-size: 1.12rem;
    line-height: 1.7;
    margin: 0 0 1rem;
  }
  .einordnung {
    display: flex;
    flex-direction: column;
    gap: 0.45rem;
    margin: 1.2rem 0 2rem;
  }
  .sichtbar {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 0.45rem;
    color: var(--text-2);
  }
  .dazu {
    margin: 1.5rem 0 2rem;
  }
  textarea {
    margin-top: 1rem;
  }
  code {
    font-size: 0.8rem;
    word-break: break-all;
  }
  @media (min-width: 1200px) {
    header h1 {
      font-size: 2.4rem;
    }
    aside {
      padding-top: 0.8rem;
    }
    .einordnung {
      margin-top: 0;
    }
    .dazu button {
      width: 100%;
    }
    aside .mitte {
      text-align: left;
    }
    .aufnahme {
      padding: 1.6rem 1.8rem;
    }
  }
</style>
