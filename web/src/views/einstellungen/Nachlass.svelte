<script lang="ts">
  /** Nachlassbrief erstellen und drucken. Die Wörter gibt es nur jetzt, der Server kennt sie danach nicht mehr. */
  import Printer from '@lucide/svelte/icons/printer'
  import { onMount } from 'svelte'
  import { renderSVG } from 'uqr'
  import { api, tagText, type Nachlass } from '../../lib/api'
  import { zustand } from '../../lib/zustand.svelte'

  let n = $state<Nachlass | null>(null)
  let pushZiele = $state<number | null>(null)
  let fehler = $state('')
  let laeuft = $state(false)
  let neu = $state(false)
  let passwort = $state('')
  let adresse = $state(location.origin)
  let hinweise = $state('')
  let woerter = $state<string[] | null>(null)

  const zuhause = $derived(/^https?:\/\/(localhost|127\.|10\.|192\.168\.|172\.(1[6-9]|2\d|3[01])\.|[^./]+(:|$))/.test(adresse.trim()))
  const ziel = $derived(adresse.trim().replace(/\/+$/, ''))
  const qr = $derived(woerter ? renderSVG(`${ziel}/#/nachlass/${woerter.join('-')}`, { border: 1 }) : '')

  onMount(async () => {
    try {
      n = await api.nachlass()
      pushZiele = (await api.push()).length
    } catch (e) {
      fehler = (e as Error).message
    }
  })

  // Wer die Seite mit dem frischen Brief verlässt, bekommt die Wörter nie wieder zu sehen
  $effect(() => {
    if (!woerter) return
    const warnen = (e: BeforeUnloadEvent) => e.preventDefault()
    window.addEventListener('beforeunload', warnen)
    // Navigation ausblenden wie bei einer Aufnahme, gegen Fehltipps
    zustand.nimmtAuf = true
    return () => {
      window.removeEventListener('beforeunload', warnen)
      zustand.nimmtAuf = false
    }
  })

  async function erstellen(e: SubmitEvent) {
    e.preventDefault()
    fehler = ''
    laeuft = true
    try {
      const r = await api.nachlassBrief(passwort)
      woerter = r.woerter
      n = r.stand
      if (zustand.ich) zustand.ich.nachlass = null
      neu = false
      window.scrollTo(0, 0)
    } catch (x) {
      fehler = (x as Error).message
    } finally {
      passwort = ''
      laeuft = false
    }
  }

  async function ungueltig() {
    if (!confirm('Den Brief ungültig machen? Danach kommt niemand mehr damit an dein Archiv, bis du einen neuen erstellst.')) return
    try {
      n = await api.nachlassUngueltig()
      if (zustand.ich) zustand.ich.nachlass = null
    } catch (x) {
      fehler = (x as Error).message
    }
  }

  function fertig() {
    if (confirm('Hast du den Brief ausgedruckt? Die 12 Wörter werden danach nie wieder angezeigt.')) woerter = null
  }
</script>

{#if fehler}<p class="fehler" role="alert">{fehler}</p>{/if}

{#if woerter}
  <div class="nicht-drucken">
    <p>Das ist dein Brief. <strong>Druck ihn jetzt aus</strong>, die Wörter siehst du nur dieses eine Mal.</p>
    <div class="knoepfe">
      <button class="haupt" onclick={() => window.print()}><Printer size={18} /> Drucken</button>
      <button onclick={fertig}>Fertig</button>
    </div>
    <p class="leise klein">Speicherst du ihn als PDF, kann jeder mit dieser Datei die Wartezeit starten. Papier ist sicherer.</p>
  </div>
  <article class="brief">
    <h1>Nachlassbrief</h1>
    <p class="fuer">für die Erinnerungen von {zustand.ich?.anzeigename}</p>
    <p>
      Ich habe Geschichten aus meinem Leben aufgenommen. Mit diesem Brief kommst du nach meinem Tod an alle heran. Du
      brauchst dafür nur ein Handy oder einen Computer mit Internet.
    </p>
    <div class="kern">
      <ol class="woerter">
        {#each woerter as w, i (i)}<li>{w}</li>{/each}
      </ol>
      <!-- eslint-disable-next-line svelte/no-at-html-tags -- selbst erzeugtes SVG -->
      <div class="qr">{@html qr}</div>
    </div>
    <h2>So geht es</h2>
    <ol class="schritte">
      <li>Scanne das Muster oben mit der Handykamera. Oder öffne <strong>{ziel}</strong> und tippe unten auf „Ich habe einen Nachlassbrief“.</li>
      <li>Prüfe die 12 Wörter oder gib sie ein, und tippe auf „Weiter“.</li>
      <li>Jetzt heißt es {n?.warte_tage ?? 30} Tage warten. Das schützt mich, falls jemand den Brief zu früh findet.</li>
      <li>Gib die 12 Wörter danach noch einmal ein. Nun öffnet sich alles.</li>
      <li>Lade zuerst alles herunter und bewahre es an zwei Orten auf.</li>
    </ol>
    <h2>Was du noch wissen sollst</h2>
    {#if hinweise.trim()}<p class="hinweise">{hinweise.trim()}</p>
    {:else}<div class="linien" aria-hidden="true"><i></i><i></i><i></i><i></i></div>{/if}
    <p class="fuss">Erstellt am {tagText(Date.now() / 1000)}. Ein neuerer Brief macht diesen ungültig.</p>
  </article>
{:else if n}
  <p class="leise">
    Ein Brief zum Ausdrucken, mit 12 geheimen Wörtern und einer Anleitung. Wer ihn hat, kommt nach deinem Tod an alle
    Geschichten, auch an die privaten.
  </p>

  <section class="karte">
    <h2>So ist es abgesichert</h2>
    <ul>
      <li>Nach Eingabe der Wörter passiert {n.warte_tage} Tage lang nichts.</li>
      <li>Du wirst sofort gewarnt und kannst mit einem Tipp stoppen, auch nach Ablauf noch.</li>
      <li>Danach gilt auch, was du „erst nach meinem Tod“ freigegeben hast.</li>
      <li>Wer den Brief hat, kann lesen, herunterladen und freigeben, aber nichts ändern oder löschen.</li>
    </ul>
    {#if pushZiele === 0}
      <p class="hinweis">
        <strong>Dein Handy wird noch nicht benachrichtigt.</strong> Die Warnung siehst du bisher nur, wenn du die App öffnest.
        <a href="#/einstellungen/benachrichtigungen">Benachrichtigungen einrichten</a>
      </p>
    {/if}
  </section>

  {#if n.brief && !neu}
    <section class="karte">
      <h2>Dein Brief</h2>
      <p>Erstellt am {tagText(n.brief)}. Er ist gültig.</p>
      <div class="knoepfe">
        <button onclick={() => (neu = true)}>Neuen Brief erstellen</button>
        <button class="leise" onclick={ungueltig}>Ungültig machen</button>
      </div>
    </section>
  {:else}
    <form class="karte" onsubmit={erstellen}>
      <h2>{n.brief ? 'Neuer Brief' : 'Brief erstellen'}</h2>
      {#if n.brief}<p><strong>Der bisherige Brief gilt dann sofort nicht mehr.</strong></p>{/if}
      <label>
        Adresse dieser Seite
        <input bind:value={adresse} type="url" maxlength="200" required />
      </label>
      {#if zuhause}<p class="hinweis klein">Diese Adresse geht vermutlich nur bei dir zu Hause. Trag besser die ein, die auch unterwegs funktioniert.</p>{/if}
      <label>
        Eigene Hinweise für den Brief (freiwillig)
        <textarea bind:value={hinweise} rows="4" maxlength="1200" placeholder="z. B. wer sich mit dem Server auskennt"></textarea>
      </label>
      <p class="leise klein">Sie stehen nur auf dem Papier und werden nicht gespeichert. Ohne Text bleiben Linien zum Ausfüllen.</p>
      <label>
        Dein Passwort
        <input type="password" bind:value={passwort} autocomplete="current-password" required />
      </label>
      <div class="knoepfe">
        <button class="haupt" disabled={laeuft || !passwort}>Brief erstellen</button>
        {#if n.brief}<button type="button" class="leise" onclick={() => (neu = false)}>Abbrechen</button>{/if}
      </div>
    </form>
  {/if}
{:else if !fehler}
  <p class="leise">Lädt …</p>
{/if}

<style>
  .karte h2 {
    margin-top: 0;
  }
  ul {
    padding-left: 1.2rem;
  }
  li {
    margin: 0.4rem 0;
  }
  .hinweis {
    background: var(--karte-2);
    border-radius: 12px;
    padding: 0.7rem 0.9rem;
  }
  /* Der Brief ist Papier: immer hell, auch wenn die App dunkel ist */
  .brief {
    background: #fff;
    color: #111;
    border: 1px solid var(--linie);
    border-radius: 6px;
    padding: 1.5rem;
    margin: 1.5rem 0;
    line-height: 1.5;
    overflow-wrap: anywhere;
  }
  .brief h1 {
    margin: 0;
  }
  .brief h2 {
    font-size: 1.1rem;
    margin: 1.2rem 0 0.4rem;
  }
  .fuer {
    margin: 0 0 1rem;
    font-size: 1.1rem;
  }
  .kern {
    display: flex;
    flex-wrap: wrap;
    gap: 1.2rem;
    align-items: center;
    border: 2px solid #111;
    border-radius: 8px;
    padding: 1rem;
  }
  .woerter {
    flex: 1 1 14rem;
    columns: 2;
    margin: 0;
    padding-left: 1.6rem;
    font-size: 1.15rem;
    font-weight: 700;
  }
  .woerter li {
    break-inside: avoid;
    margin: 0.25rem 0;
  }
  .qr {
    width: 9.5rem;
    flex: none;
  }
  .qr :global(svg) {
    display: block;
    width: 100%;
    height: auto;
  }
  .schritte {
    margin: 0;
    padding-left: 1.4rem;
  }
  .hinweise {
    white-space: pre-wrap;
  }
  .linien i {
    display: block;
    height: 2rem;
    border-bottom: 1px solid #999;
  }
  .fuss {
    margin: 1.5rem 0 0;
    font-size: 0.85rem;
  }
  @media print {
    .brief {
      border: 0;
      padding: 0;
      margin: 0;
      font-size: 11pt;
    }
  }
</style>
