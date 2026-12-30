<script lang="ts">
  import { onMount } from 'svelte'
  import Spieler from '../components/Spieler.svelte'
  import Einordnung from '../components/Einordnung.svelte'
  import FreigabeWahl from '../components/FreigabeWahl.svelte'
  import FotoWahl from '../components/FotoWahl.svelte'
  import Rekorder from '../components/Rekorder.svelte'
  import Wann from '../components/Wann.svelte'
  import { api, TAGEBUCH, type Familienfrage, type Familienfragen, type Frage, type Zugang } from '../lib/api'
  import { ablage, type Wartend } from '../lib/ablage'
  import { sichern } from '../lib/upload'
  import { gehe, zustand } from '../lib/zustand.svelte'

  let frage = $state<Frage | null>(null)
  let offen = $state(0)
  let gesamt = $state(0)
  let ueberspringen = $state(0)
  let ohneFrage = $state(false)
  let familie = $state<Familienfragen | null>(null)
  // Gewählte Frage aus der Familie; geht der Frage des Tages vor
  let gefragt = $state<Familienfrage | null>(null)
  let zugaenge = $state<Zugang[]>([])
  let freigabe = $state('privat')
  let fuer = $state<number[]>([])
  let spaeter = $state(false)
  const jetzt = $derived(gefragt?.text ?? (ohneFrage ? null : (frage?.text ?? null)))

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

  onMount(() => {
    frageLaden()
    wartendLaden()
    api.familienfragen().then((f) => (familie = f), () => {})
    api.zugaenge().then((z) => (zugaenge = z), () => {})
  })

  function familieBeantworten(f: Familienfrage) {
    gefragt = f
    window.scrollTo({ top: 0, behavior: 'smooth' })
  }

  async function familieWeglegen(f: Familienfrage) {
    try {
      familie = await api.familienfrageUmstellen(f.id, 'weglegen')
    } catch (e) {
      fehler = (e as Error).message
    }
  }

  function andereFrage() {
    ueberspringen++
    frageLaden()
  }

  function fertig(blob: Blob, mime: string, dauer: number) {
    aufnahme = { blob, mime, dauer, url: URL.createObjectURL(blob) }
    titel = ''
    // Ohne Frage erzählt man meist, was gerade passiert ist: heute vorschlagen, änderbar
    passiert = jetzt ? null : heute()
    kategorie = null
    // Frei erzählt ist Tagebuch; wer das Schlagwort entfernt, bekommt eine normale Geschichte
    tags = jetzt ? [] : [TAGEBUCH]
    fotos = []
    // Wer gefragt hat, wartet auf die Antwort. Ob sie auch die anderen sehen, ist eine eigene Entscheidung
    fuer = gefragt?.zugang_id ? [gefragt.zugang_id] : []
    freigabe = fuer.length ? 'personen' : 'privat'
    spaeter = false
  }

  function heute(): string {
    const d = new Date()
    return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
  }

  function verwerfen() {
    if (!confirm('Diese Aufnahme wirklich verwerfen?')) return
    if (aufnahme) URL.revokeObjectURL(aufnahme.url)
    aufnahme = null
  }

  async function speichern() {
    if (!aufnahme) return
    const f = jetzt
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
      kategorie: f && !gefragt ? null : kategorie,
      tags: $state.snapshot(tags),
      freigabe,
      fuer: $state.snapshot(fuer),
      spaeter,
      familienfrage: gefragt?.id ?? null,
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
    if (!confirm(`„${w.titel ?? 'Ergänzung'}“ endgültig verwerfen?`)) return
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
      <Spieler src={aufnahme.url} dauer={aufnahme.dauer} />
    {/if}
    <label>
      Titel
      <input bind:value={titel} placeholder={jetzt || 'Worum geht es?'} maxlength="200" />
    </label>
    <label>
      Wann ist das passiert?
      <Wann bind:wert={passiert} />
    </label>
    <p class="leise klein">Ungefähr reicht. Ohne Jahr landet die Geschichte unter „ohne Datum“.</p>
    {#if gefragt || ohneFrage || !frage}
      <Einordnung bind:kategorie bind:tags />
    {:else}
      <p class="leise klein">Kategorie: {frage.abschnitt}. Tags vergibt der PC nach dem Abschreiben, ändern kannst du sie in der Geschichte.</p>
    {/if}
    <FotoWahl bind:fotos />
    {#if zugaenge.length}<FreigabeWahl {zugaenge} bind:freigabe bind:fuer bind:spaeter />{/if}
    <div class="knoepfe">
      <button class="haupt" onclick={speichern} disabled={freigabe === 'personen' && !fuer.length}>Speichern</button>
      <button class="leise" onclick={verwerfen}>Verwerfen</button>
    </div>
    {#if fehler}<p class="fehler">{fehler}</p>{/if}
  </section>
{:else}
  <section class="buehne mit-knopf">
    {#if gefragt}
      <p class="abschnitt">{gefragt.name} fragt</p>
      <h1>{gefragt.text}</h1>
      {#if !zustand.nimmtAuf}<button class="link" onclick={() => (gefragt = null)}>Zurück zur Frage des Tages</button>{/if}
    {:else if ohneFrage}
      <p class="abschnitt">Freie Geschichte</p>
      <h1>Was fällt dir gerade ein?</h1>
      {#if !zustand.nimmtAuf}<button class="link" onclick={() => (ohneFrage = false)}>Zurück zur Frage des Tages</button>{/if}
    {:else if frage}
      <p class="abschnitt">{frage.abschnitt}</p>
      <h1>{frage.text}</h1>
      <!-- Während der Aufnahme bleibt die Frage stehen, sonst gehörte die Antwort zur falschen -->
      {#if !zustand.nimmtAuf}
        <div class="knoepfe wahl">
          <button class="link" onclick={andereFrage}>Andere Frage</button>
          <button class="link" onclick={() => (ohneFrage = true)}>Ohne Frage erzählen</button>
        </div>
      {/if}
    {:else}
      <h1>Alle Fragen beantwortet</h1>
      <p>Du kannst trotzdem jederzeit frei erzählen.</p>
    {/if}
  </section>

  <Rekorder onfertig={fertig} ueberlappt />

  {#if gesamt}
    <p class="leise mitte klein stand">{gesamt - offen} von {gesamt} Fragen beantwortet</p>
  {/if}

  {#if !zustand.nimmtAuf && familie?.offen.some((f) => f.id !== gefragt?.id)}
    <section>
      <h2>Fragen aus der Familie</h2>
      <div class="familienfragen">
      {#each familie.offen.filter((f) => f.id !== gefragt?.id) as f (f.id)}
        <div class="karte familienfrage">
          <p class="leise klein">{f.name} fragt</p>
          <p class="text">{f.text}</p>
          <div class="knoepfe">
            <button class="haupt" onclick={() => familieBeantworten(f)}>Beantworten</button>
            <button class="leise" onclick={() => familieWeglegen(f)}>Weglegen</button>
          </div>
        </div>
      {/each}
      </div>
    </section>
  {/if}
  {#if fehler}<p class="fehler">{fehler}</p>{/if}
{/if}

<style>
  .familienfrage p {
    margin: 0 0 0.3rem;
  }
  .familienfrage .text {
    font-family: var(--erzaehlschrift);
    font-size: 1.15rem;
    line-height: 1.4;
    margin-bottom: 0.9rem;
    overflow-wrap: anywhere;
  }
  .wahl {
    gap: 0.5rem 1.4rem;
  }
  .stand {
    margin: 1.5rem 0 2rem;
  }
  @media (min-width: 1000px) {
    .karte {
      max-width: 46rem;
    }
    .buehne {
      padding: 4rem 4rem 6.5rem;
    }
    .buehne h1 {
      font-size: 2.6rem;
      max-width: 22em;
    }
    .familienfragen {
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(20rem, 1fr));
      gap: 1rem;
    }
    .familienfrage {
      margin: 0;
    }
  }
  .warnung {
    border: 2px solid var(--gelb);
  }
  .zeile {
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 0.5rem;
    flex-wrap: wrap;
    padding: 0.4rem 0;
  }
</style>
