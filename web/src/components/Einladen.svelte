<script lang="ts">
  /** Freunde per Link fragen: neue Einladung anlegen, Link teilen, Übersicht. */
  import { api, datumText, einladungsLink, type Einladung } from '../lib/api'

  type Props = {
    /** Ohne Geschichte: freie Frage, die Antwort wird eine neue Geschichte */
    geschichte?: { id: string; titel: string } | null
    /** Antworten kamen an: Geschichte neu laden */
    geaendert?: () => void
  }
  let { geschichte = null, geaendert }: Props = $props()

  let liste = $state<Einladung[]>([])
  let offen = $state(false)
  let name = $state('')
  let frage = $state('')
  let fehler = $state('')
  let kopiert = $state<number | null>(null)

  async function laden() {
    try {
      const alt = liste.reduce((s, e) => s + e.antworten, 0)
      liste = await api.einladungen(geschichte?.id)
      if (alt && liste.reduce((s, e) => s + e.antworten, 0) !== alt) geaendert?.()
    } catch {}
  }

  $effect(() => {
    geschichte?.id
    laden()
  })

  function oeffnen() {
    name = ''
    frage = geschichte ? `Wie hast du „${geschichte.titel}“ erlebt? Was weißt du noch davon?` : ''
    fehler = ''
    offen = true
  }

  async function anlegen() {
    fehler = ''
    try {
      const e = await api.einladen({ name: name.trim(), frage: frage.trim(), geschichte_id: geschichte?.id ?? null })
      liste = [e, ...liste]
      offen = false
      await teilen(e)
    } catch (x) {
      fehler = (x as Error).message
    }
  }

  async function teilen(e: Einladung) {
    const link = einladungsLink(e.token)
    const text = `Hallo ${e.name}, ich sammle Geschichten aus meinem Leben für meine Kinder. Magst du mir dazu etwas erzählen? ${e.frage}`
    if (navigator.share) {
      try {
        await navigator.share({ title: 'Eine Frage an dich', text, url: link })
        return
      } catch (x) {
        if ((x as Error).name === 'AbortError') return
      }
    }
    await kopieren(e)
  }

  async function kopieren(e: Einladung) {
    try {
      await navigator.clipboard.writeText(einladungsLink(e.token))
      kopiert = e.id
      setTimeout(() => (kopiert = null), 2500)
    } catch {
      prompt('Link zum Kopieren:', einladungsLink(e.token))
    }
  }

  async function widerrufen(e: Einladung) {
    if (!confirm(`Link für ${e.name} ungültig machen? Schon gesendete Antworten bleiben.`)) return
    const neu = await api.einladungWiderrufen(e.id)
    liste = liste.map((x) => (x.id === e.id ? neu : x))
  }

  function datum(t: number) {
    return datumText(new Date(t * 1000).toISOString().slice(0, 10))
  }
</script>

<section class="karte einladen">
  <h2>{geschichte ? 'Wer war dabei?' : 'Freunde fragen'}</h2>
  {#if !offen}
    <p class="leise klein">
      {geschichte
        ? 'Schick jemandem, der dabei war, einen Link. Seine Erinnerung kommt als eigene Stimme zu dieser Geschichte.'
        : 'Schick jemandem einen Link mit einer Frage. Die Antwort wird eine neue Geschichte in deinem Archiv.'}
      Ein Konto braucht er nicht.
    </p>
    <button onclick={oeffnen}>＋ Jemanden fragen</button>
  {:else}
    <label>Wen? <input bind:value={name} maxlength="60" placeholder="z. B. Thomas" /></label>
    <label>
      Deine Frage
      <textarea bind:value={frage} rows="3" maxlength="500" placeholder="z. B. Wie hast du mich in der Schulzeit erlebt?"></textarea>
    </label>
    <p class="leise klein">Der Link gilt 60 Tage. {name.trim() || 'Er'} sieht nur diese Frage, nichts anderes aus deinem Archiv.</p>
    <div class="knoepfe">
      <button class="haupt" onclick={anlegen} disabled={!name.trim() || !frage.trim()}>Link erstellen und teilen</button>
      <button class="leise" onclick={() => (offen = false)}>Abbrechen</button>
    </div>
    {#if fehler}<p class="fehler">{fehler}</p>{/if}
  {/if}

  {#each liste as e (e.id)}
    <div class="einladung" class:aus={!e.aktiv}>
      <p>
        <strong>{e.name}</strong>
        <span class="leise klein">
          · {e.antworten === 0 ? 'noch keine Antwort' : e.antworten === 1 ? '1 Antwort' : `${e.antworten} Antworten`}
          {#if !e.aktiv}· Link ungültig{:else}· gilt bis {datum(e.gueltig_bis)}{/if}
        </span>
      </p>
      <p class="frage">„{e.frage}"</p>
      {#if !geschichte && e.geschichte_id}
        <p class="klein"><a href="#/geschichte/{e.geschichte_id}">{e.geschichte_titel ?? 'Zur Geschichte'}</a></p>
      {/if}
      {#if e.aktiv}
        <p class="klein">
          <button class="link" onclick={() => teilen(e)}>Teilen</button>
          · <button class="link" onclick={() => kopieren(e)}>{kopiert === e.id ? 'Kopiert ✓' : 'Link kopieren'}</button>
          · <button class="link" onclick={() => widerrufen(e)}>Ungültig machen</button>
        </p>
      {/if}
    </div>
  {/each}
</section>

<style>
  .einladung {
    border-top: 1px solid var(--linie);
    padding: 0.6rem 0;
    margin-top: 0.6rem;
  }
  .einladung p {
    margin: 0.2rem 0;
  }
  .aus {
    opacity: 0.6;
  }
  .frage {
    font-style: italic;
    color: var(--text-2);
  }
  textarea {
    width: 100%;
    box-sizing: border-box;
    font: inherit;
    padding: 0.6rem;
    border-radius: 10px;
    border: 1px solid var(--linie);
    background: inherit;
    color: inherit;
  }
</style>
