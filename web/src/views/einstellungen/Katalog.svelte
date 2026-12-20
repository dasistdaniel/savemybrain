<script lang="ts">
  import { onMount } from 'svelte'
  import Check from '@lucide/svelte/icons/check'
  import Download from '@lucide/svelte/icons/download'
  import Pencil from '@lucide/svelte/icons/pencil'
  import Plus from '@lucide/svelte/icons/plus'
  import Trash2 from '@lucide/svelte/icons/trash-2'
  import Upload from '@lucide/svelte/icons/upload'
  import { api, type Katalog, type KatalogAbschnitt, type KatalogImport } from '../../lib/api'

  let k = $state<Katalog | null>(null)
  let fehler = $state('')
  let meldung = $state('')
  /** Stand vor der letzten Änderung, für „Rückgängig“ */
  let vorher = $state<KatalogAbschnitt[] | null>(null)
  let arbeitet = $state(false)

  // Was gerade bearbeitet wird, immer nur eines
  let frage = $state<{ a: number; i: number; text: string; ziel: number; fest: boolean } | null>(null)
  let umbenennen = $state<{ a: number; name: string } | null>(null)
  let neueFrage = $state<Record<string, string>>({})
  let neuerAbschnitt = $state('')
  let offen = $state<Record<string, boolean>>({})

  let eingabe = $state<HTMLInputElement | null>(null)
  let datei = $state<{ name: string; text: string; inhalt: KatalogImport } | null>(null)

  const gesamt = $derived((k?.abschnitte ?? []).reduce((s, a) => s + a.fragen.length, 0))

  onMount(async () => {
    try {
      k = await api.katalog()
    } catch (e) {
      fehler = (e as Error).message
    }
  })

  async function ausfuehren(tat: () => Promise<void>) {
    if (arbeitet) return false
    arbeitet = true
    fehler = meldung = ''
    try {
      await tat()
      return true
    } catch (e) {
      fehler = (e as Error).message
      return false
    } finally {
      arbeitet = false
    }
  }

  /** Eine Kopie ändern und gleich speichern */
  function aendern(text: string, wie: (a: KatalogAbschnitt[]) => void) {
    return ausfuehren(async () => {
      const alt = $state.snapshot(k!.abschnitte)
      const neu = $state.snapshot(k!.abschnitte)
      wie(neu)
      k = await api.katalogSpeichern(neu)
      vorher = alt
      meldung = text
      frage = umbenennen = null
    })
  }

  function rueckgaengig() {
    const alt = vorher
    if (!alt) return
    ausfuehren(async () => {
      k = await api.katalogSpeichern($state.snapshot(alt))
      vorher = null
      meldung = 'Rückgängig gemacht.'
    })
  }

  function gibtEs(text: string) {
    const t = text.trim().replace(/\s+/g, ' ').toLowerCase()
    return k!.abschnitte.some((a) => a.fragen.some((f) => f.text.toLowerCase() === t))
  }

  async function hinzufuegen(e: SubmitEvent, a: number) {
    e.preventDefault()
    const name = k!.abschnitte[a].name
    const text = (neueFrage[name] ?? '').trim()
    if (!text) return
    if (gibtEs(text)) {
      meldung = ''
      fehler = 'Diese Frage steht schon im Katalog.'
      return
    }
    if (await aendern('Frage hinzugefügt.', (l) => l[a].fragen.push({ text, zuerst: false, beantwortet: false }))) {
      neueFrage[name] = ''
    }
  }

  function frageSpeichern(e: SubmitEvent) {
    e.preventDefault()
    const f = frage
    if (!f || !f.text.trim()) return
    const alt = k!.abschnitte[f.a].fragen[f.i].text
    if (f.text.trim().toLowerCase() !== alt.toLowerCase() && gibtEs(f.text)) {
      meldung = ''
      fehler = 'Diese Frage steht schon im Katalog.'
      return
    }
    aendern('Gespeichert.', (l) => {
      const [x] = l[f.a].fragen.splice(f.i, 1)
      x.text = f.text
      if (f.ziel === f.a) l[f.a].fragen.splice(f.i, 0, x)
      else l[f.ziel].fragen.push(x)
    })
  }

  function abschnittAnlegen(e: SubmitEvent) {
    e.preventDefault()
    const name = neuerAbschnitt.trim()
    if (!name) return
    if (k!.abschnitte.some((a) => a.name.toLowerCase() === name.toLowerCase())) {
      meldung = ''
      fehler = 'Diesen Abschnitt gibt es schon.'
      return
    }
    aendern(`„${name}“ angelegt.`, (l) => l.push({ name, fragen: [] })).then((ok) => {
      if (!ok) return
      neuerAbschnitt = ''
      offen[name] = true
    })
  }

  function abschnittSpeichern(e: SubmitEvent) {
    e.preventDefault()
    const u = umbenennen
    const name = u?.name.trim()
    if (!u || !name) return
    if (k!.abschnitte.some((a, i) => i !== u.a && a.name.toLowerCase() === name.toLowerCase())) {
      meldung = ''
      fehler = 'Diesen Abschnitt gibt es schon.'
      return
    }
    offen[name] = true
    aendern('Umbenannt. Vorhandene Geschichten behalten ihre Kategorie.', (l) => (l[u.a].name = name))
  }

  function abschnittLoeschen(a: number) {
    const x = k!.abschnitte[a]
    if (x.fragen.length && !confirm(`„${x.name}“ mit ${x.fragen.length} Fragen löschen? Deine Geschichten bleiben.`)) return
    aendern(`„${x.name}“ gelöscht.`, (l) => l.splice(a, 1))
  }

  async function gewaehlt() {
    const f = eingabe?.files?.[0]
    if (eingabe) eingabe.value = ''
    if (!f) return
    datei = null
    await ausfuehren(async () => {
      if (f.size > 900_000) throw new Error('Die Datei ist zu groß für einen Fragenkatalog.')
      const text = await f.text()
      datei = { name: f.name, text, inhalt: await api.katalogImport(text, 'pruefen') }
    })
  }

  function importieren(modus: 'ergaenzen' | 'ersetzen') {
    const d = datei
    if (!d) return
    ausfuehren(async () => {
      const alt = $state.snapshot(k!.abschnitte)
      k = (await api.katalogImport(d.text, modus)).katalog
      vorher = alt
      datei = null
      meldung = modus === 'ergaenzen' ? `${d.inhalt.neu} Fragen dazugekommen.` : 'Katalog ersetzt.'
    })
  }

  function zuruecksetzen() {
    if (!confirm('Wieder den mitgelieferten Katalog benutzen? Dein eigener kommt in den Papierkorb im Archiv.')) return
    ausfuehren(async () => {
      const alt = $state.snapshot(k!.abschnitte)
      k = await api.katalogZuruecksetzen()
      vorher = alt
      meldung = 'Der mitgelieferte Katalog ist wieder aktiv.'
    })
  }

  function standardDazu() {
    ausfuehren(async () => {
      const alt = $state.snapshot(k!.abschnitte)
      k = await api.katalogStandardDazu()
      vorher = alt
      meldung = 'Mitgelieferte Fragen ergänzt.'
    })
  }
</script>

{#if k}
  <p class="leise">
    {gesamt} Fragen in {k.abschnitte.length} Abschnitten. Die Abschnitte sind zugleich die Kategorien für deine Geschichten.
    Änderungen werden sofort gespeichert.
  </p>

  <div class="knoepfe">
    <a class="knopf" href="/api/katalog/export" download><Download size={18} /> Exportieren</a>
    <button onclick={() => eingabe?.click()} disabled={arbeitet}><Upload size={18} /> Importieren</button>
    <input bind:this={eingabe} type="file" onchange={gewaehlt} hidden aria-label="Katalogdatei" />
  </div>

  {#if datei}
    <section class="karte import">
      <h2>{datei.name}</h2>
      <p>
        {datei.inhalt.fragen} {datei.inhalt.fragen === 1 ? 'Frage' : 'Fragen'} in {datei.inhalt.abschnitte}
        {datei.inhalt.abschnitte === 1 ? 'Abschnitt' : 'Abschnitten'}, davon {datei.inhalt.neu} neu.
      </p>
      <div class="knoepfe">
        <button class="haupt" onclick={() => importieren('ergaenzen')} disabled={arbeitet || !datei.inhalt.neu}>Neue ergänzen</button>
        <button onclick={() => importieren('ersetzen')} disabled={arbeitet}>Katalog ersetzen</button>
        <button class="leise" onclick={() => (datei = null)}>Abbrechen</button>
      </div>
    </section>
  {/if}

  <div class="abschnitte">
    {#each k.abschnitte as a, ai (a.name)}
      <details bind:open={offen[a.name]}>
        <summary><span class="name">{a.name}</span> <span class="leise klein">{a.fragen.length}</span></summary>

        <ul>
          {#each a.fragen as f, fi (f.text)}
            <li>
              {#if frage && frage.a === ai && frage.i === fi}
                <form onsubmit={frageSpeichern}>
                  <textarea bind:value={frage.text} rows="3" maxlength="500" disabled={frage.fest} aria-label="Frage"></textarea>
                  {#if frage.fest}
                    <p class="leise klein">Schon beantwortet, deshalb bleibt der Wortlaut. Verschieben geht.</p>
                  {/if}
                  <label>
                    Abschnitt
                    <select bind:value={frage.ziel}>
                      {#each k.abschnitte as z, zi (z.name)}<option value={zi}>{z.name}</option>{/each}
                    </select>
                  </label>
                  <div class="knoepfe">
                    <button class="haupt" disabled={arbeitet}>Speichern</button>
                    <button type="button" class="leise" onclick={() => (frage = null)}>Abbrechen</button>
                  </div>
                </form>
              {:else}
                <div class="frage">
                  <p>
                    {f.text}
                    {#if f.beantwortet}<span class="marke"><Check size={15} /> beantwortet</span>{/if}
                    {#if f.zuerst}<span class="marke">kommt zuerst dran</span>{/if}
                  </p>
                  <button
                    class="leise symbol"
                    aria-label="Frage bearbeiten"
                    onclick={() => (frage = { a: ai, i: fi, text: f.text, ziel: ai, fest: f.beantwortet })}><Pencil size={18} /></button
                  >
                  <button
                    class="leise symbol"
                    aria-label="Frage löschen"
                    disabled={arbeitet}
                    onclick={() => aendern('Frage gelöscht.', (l) => l[ai].fragen.splice(fi, 1))}><Trash2 size={18} /></button
                  >
                </div>
              {/if}
            </li>
          {/each}
        </ul>

        <form class="neu" onsubmit={(e) => hinzufuegen(e, ai)}>
          <input bind:value={neueFrage[a.name]} maxlength="500" placeholder="Neue Frage" aria-label="Neue Frage in {a.name}" enterkeyhint="done" />
          <button class="symbol" aria-label="Frage hinzufügen" disabled={arbeitet}><Plus size={20} /></button>
        </form>

        {#if umbenennen?.a === ai}
          <form onsubmit={abschnittSpeichern}>
            <input bind:value={umbenennen.name} maxlength="100" aria-label="Name des Abschnitts" />
            <div class="knoepfe">
              <button class="haupt" disabled={arbeitet}>Speichern</button>
              <button type="button" class="leise" onclick={() => (umbenennen = null)}>Abbrechen</button>
            </div>
          </form>
        {:else}
          <p class="klein">
            <button class="link" onclick={() => (umbenennen = { a: ai, name: a.name })}>Abschnitt umbenennen</button>
            · <button class="link" onclick={() => abschnittLoeschen(ai)}>Abschnitt löschen</button>
          </p>
        {/if}
      </details>
    {/each}
  </div>

  <form class="neu" onsubmit={abschnittAnlegen}>
    <input bind:value={neuerAbschnitt} maxlength="100" placeholder="Neuer Abschnitt, z. B. Garten" aria-label="Neuer Abschnitt" enterkeyhint="done" />
    <button class="symbol" aria-label="Abschnitt hinzufügen" disabled={arbeitet}><Plus size={20} /></button>
  </form>

  {#if k.eigener}
    <section class="standard">
      <h2>Mitgelieferter Katalog</h2>
      <p class="leise">
        {k.fehlende
          ? `${k.fehlende} mitgelieferte ${k.fehlende === 1 ? 'Frage fehlt' : 'Fragen fehlen'} bei dir, gelöscht oder neu durch ein Update.`
          : 'Alle mitgelieferten Fragen sind in deinem Katalog.'}
      </p>
      <div class="knoepfe">
        {#if k.fehlende}<button onclick={standardDazu} disabled={arbeitet}>Fehlende ergänzen</button>{/if}
        <button class="leise" onclick={zuruecksetzen} disabled={arbeitet}>Zurücksetzen</button>
      </div>
    </section>
  {/if}
{/if}

{#if meldung || fehler}
  <div class="hinweis" role="status">
    <span class:fehler>{fehler || meldung}</span>
    {#if !fehler && vorher}<button class="link" onclick={rueckgaengig}>Rückgängig</button>{/if}
    <button class="link" onclick={() => (fehler = meldung = '')}>Schließen</button>
  </div>
{/if}

<style>
  .import {
    margin-top: 1rem;
  }
  .import h2 {
    word-break: break-word;
  }
  .abschnitte {
    margin: 1.5rem 0 1rem;
    border-top: 1px solid var(--linie);
  }
  details {
    border-bottom: 1px solid var(--linie);
  }
  details[open] {
    padding-bottom: 0.6rem;
  }
  summary {
    padding: 0.9rem 0;
    cursor: pointer;
  }
  .name {
    font-family: var(--erzaehlschrift);
    font-size: 1.15rem;
    font-weight: 550;
    margin: 0 0.4rem;
  }
  ul {
    list-style: none;
    margin: 0;
    padding: 0;
  }
  .frage {
    display: flex;
    align-items: flex-start;
    padding: 0.2rem 0;
  }
  .frage p {
    flex: 1;
    margin: 0.55rem 0;
  }
  .symbol {
    flex: none;
    width: 2.75rem;
    padding: 0;
  }
  .marke {
    display: inline-flex;
    align-items: center;
    gap: 0.2rem;
    margin-left: 0.3rem;
    font-size: 0.85rem;
    color: var(--text-2);
  }
  li form {
    padding: 0.6rem 0 1rem;
  }
  details > form:not(.neu) .knoepfe {
    margin-top: 0.6rem;
  }
  .neu {
    display: flex;
    gap: 0.5rem;
    margin: 0.6rem 0;
  }
  input {
    width: 100%;
    min-width: 0;
  }
  .standard {
    margin-top: 2.5rem;
  }
  .hinweis {
    position: sticky;
    bottom: calc(var(--navhoehe) + env(safe-area-inset-bottom) + 0.75rem);
    display: flex;
    flex-wrap: wrap;
    gap: 0.3rem 1rem;
    margin-top: 1rem;
    padding: 0.8rem 1rem;
    border-radius: 12px;
    border: 1px solid var(--linie);
    background: var(--karte);
  }
  .hinweis span {
    flex: 1;
  }
  @media (min-width: 720px) {
    .hinweis {
      bottom: 1rem;
    }
  }
</style>
