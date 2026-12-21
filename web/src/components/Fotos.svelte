<script lang="ts">
  /** Fotos einer Geschichte: Raster, Großansicht, Beschreibung, hinzufügen und entfernen. */
  import ChevronLeft from '@lucide/svelte/icons/chevron-left'
  import ChevronRight from '@lucide/svelte/icons/chevron-right'
  import X from '@lucide/svelte/icons/x'
  import { api, datumText, type FamilieFoto, type Geschichte } from '../lib/api'
  import { fotosHochladen } from '../lib/upload'

  type Props = {
    g: { id: string; fotos: (FamilieFoto & { url?: string })[] }
    /** Fehlt es, lassen sich die Fotos nur ansehen */
    geaendert?: (g: Geschichte) => void
  }
  let { g, geaendert }: Props = $props()

  let offen = $state<number | null>(null)
  let beschreibung = $state('')
  let schreibt = $state(false)
  let laedt = $state(false)
  let fortschritt = $state(0)
  let fehler = $state('')
  let eingabe: HTMLInputElement

  const foto = $derived(offen === null ? null : g.fotos[offen] ?? null)

  function oeffnen(i: number) {
    offen = i
    schreibt = false
    beschreibung = g.fotos[i].beschreibung
  }

  function blaettern(schritt: number) {
    if (offen === null || !g.fotos.length) return
    oeffnen((offen + schritt + g.fotos.length) % g.fotos.length)
  }

  function taste(e: KeyboardEvent) {
    if (offen === null) return
    if (e.key === 'Escape') offen = null
    else if (!schreibt && e.key === 'ArrowRight') blaettern(1)
    else if (!schreibt && e.key === 'ArrowLeft') blaettern(-1)
  }

  export function hinzufuegen() {
    if (!laedt) eingabe.click()
  }

  async function dazu() {
    const dateien = [...(eingabe.files ?? [])]
    eingabe.value = ''
    if (!dateien.length) return
    laedt = true
    fortschritt = 0
    fehler = ''
    try {
      const neu = await fotosHochladen(g.id, dateien, (a) => (fortschritt = a))
      if (neu) geaendert?.(neu)
    } catch (e) {
      fehler = 'Hochladen hat nicht geklappt: ' + (e as Error).message
    } finally {
      laedt = false
    }
  }

  async function beschreibungSpeichern() {
    if (!foto) return
    try {
      geaendert?.(await api.fotoAendern(g.id, foto.datei, beschreibung))
      schreibt = false
    } catch (e) {
      fehler = (e as Error).message
    }
  }

  async function entfernen() {
    if (!foto || !confirm('Dieses Foto aus der Geschichte nehmen? Es kommt in den Papierkorb im Archiv.')) return
    try {
      geaendert?.(await api.fotoEntfernen(g.id, foto.datei))
      offen = null
    } catch (e) {
      fehler = (e as Error).message
    }
  }
</script>

<svelte:window onkeydown={taste} />

{#if g.fotos.length}
  <section class="raster">
    {#each g.fotos as f, i (f.datei)}
      <button class="bild" onclick={() => oeffnen(i)} aria-label={f.beschreibung || 'Foto ansehen'}>
        <img src={f.vorschau} alt={f.beschreibung} loading="lazy" />
      </button>
    {/each}
  </section>
{/if}

{#if laedt}
  <p class="leise klein">Fotos werden hochgeladen … {Math.round(fortschritt * 100)} %</p>
  <progress value={fortschritt} max="1"></progress>
{/if}
{#if fehler}<p class="fehler klein">{fehler}</p>{/if}

<input bind:this={eingabe} type="file" accept="image/*,.heic,.heif" multiple onchange={dazu} hidden />

{#if foto && offen !== null}
  <div class="gross" role="dialog" aria-modal="true" aria-label="Foto">
    <button class="schliessen" aria-label="Schließen" onclick={() => (offen = null)}><X size={22} /></button>
    {#if g.fotos.length > 1}
      <button class="pfeil links" aria-label="Vorheriges Foto" onclick={() => blaettern(-1)}><ChevronLeft size={26} /></button>
      <button class="pfeil rechts" aria-label="Nächstes Foto" onclick={() => blaettern(1)}><ChevronRight size={26} /></button>
    {/if}
    <img src={foto.gross} alt={foto.beschreibung} />
    <div class="unten">
      {#if schreibt}
        <textarea bind:value={beschreibung} rows="3" maxlength="1000" placeholder="Wer oder was ist zu sehen? Wo, wann?"></textarea>
        <div class="knoepfe">
          <button class="haupt" onclick={beschreibungSpeichern}>Speichern</button>
          <button class="leise" onclick={() => (schreibt = false)}>Abbrechen</button>
        </div>
      {:else}
        {#if foto.beschreibung}<p>{foto.beschreibung}</p>{/if}
        <p class="leise klein">
          {#if foto.aufgenommen}Aufgenommen am {datumText(foto.aufgenommen)}{/if}
          {#if geaendert}
          {#if foto.aufgenommen}·{/if}
          <button class="link" onclick={() => (schreibt = true)}>{foto.beschreibung ? 'Beschreibung ändern' : 'Beschreiben'}</button>
          · <a href={foto.url} target="_blank" rel="noopener">Original</a>
          · <button class="link" onclick={entfernen}>Entfernen</button>
          {/if}
        </p>
      {/if}
    </div>
  </div>
{/if}

<style>
  .raster {
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(110px, 1fr));
    gap: 0.4rem;
    margin: 1rem 0;
  }
  @media (min-width: 1000px) {
    .raster {
      grid-template-columns: repeat(auto-fill, minmax(200px, 1fr));
      gap: 0.6rem;
    }
  }
  .bild {
    padding: 0;
    border: none;
    aspect-ratio: 1;
    overflow: hidden;
    border-radius: 14px;
    min-height: 0;
    background: var(--linie);
    cursor: zoom-in;
  }
  .bild img {
    width: 100%;
    height: 100%;
    object-fit: cover;
    display: block;
  }
  .gross {
    position: fixed;
    inset: 0;
    z-index: 50;
    background: #0b0d18;
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;
    padding: 1rem;
    color: #eee;
  }
  .unten .leise {
    color: #c3c3c3;
  }
  .gross img {
    max-width: 100%;
    max-height: 72vh;
    object-fit: contain;
    border-radius: 6px;
  }
  .unten {
    width: min(100%, 40rem);
    margin-top: 0.8rem;
  }
  .unten textarea {
    background: #222;
    color: inherit;
    border: 1px solid #444;
  }
  .unten a,
  .unten .link {
    color: inherit;
  }
  .schliessen,
  .pfeil {
    position: absolute;
    background: rgba(255, 255, 255, 0.12);
    color: #fff;
    border: none;
    border-radius: 50%;
    width: 2.6rem;
    height: 2.6rem;
    padding: 0;
  }
  .schliessen {
    top: 0.8rem;
    right: 0.8rem;
  }
  .pfeil {
    top: 40%;
  }
  .links {
    left: 0.5rem;
  }
  .rechts {
    right: 0.5rem;
  }
</style>
