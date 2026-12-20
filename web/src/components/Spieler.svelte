<script lang="ts">
  /** Schlichter Player für Tonaufnahmen, überall gleich statt je nach Browser anders. */
  import Pause from '@lucide/svelte/icons/pause'
  import Play from '@lucide/svelte/icons/play'

  type Props = {
    src: string
    /** Länge in Sekunden, falls schon bekannt */
    dauer?: number
  }
  let { src, dauer = 0 }: Props = $props()

  let audio: HTMLAudioElement
  let laeuft = $state(false)
  let zeit = $state(0)
  let gemessen = $state(0)
  let sucht = false
  let fehler = $state(false)

  const laenge = $derived(gemessen || dauer)

  function text(s: number) {
    const r = Math.floor(s)
    const m = Math.floor(r / 60)
    const h = Math.floor(m / 60)
    const sek = String(r % 60).padStart(2, '0')
    return h ? `${h}:${String(m % 60).padStart(2, '0')}:${sek}` : `${m}:${sek}`
  }

  function laengeLesen() {
    if (Number.isFinite(audio.duration) && audio.duration > 0) gemessen = audio.duration
  }

  /** Im Browser aufgenommene WebM-Dateien nennen ihre Länge nicht. Einmal ans Ende springen, dann kennt er sie. */
  function laengeSuchen() {
    if (gemessen || audio.duration !== Infinity) return Promise.resolve()
    sucht = true
    return new Promise<void>((weiter) => {
      const fertig = () => {
        clearTimeout(frist)
        audio.removeEventListener('durationchange', pruefen)
        laengeLesen()
        audio.currentTime = 0
        sucht = false
        weiter()
      }
      const pruefen = () => Number.isFinite(audio.duration) && fertig()
      const frist = setTimeout(fertig, 3000)
      audio.addEventListener('durationchange', pruefen)
      audio.currentTime = 1e7
    })
  }

  async function umschalten() {
    if (sucht) return
    if (!audio.paused) return audio.pause()
    fehler = false
    try {
      await laengeSuchen()
      await audio.play()
    } catch (e) {
      fehler = (e as Error).name !== 'AbortError'
    }
  }

  async function springen(e: Event) {
    const ziel = Number((e.target as HTMLInputElement).value)
    await laengeSuchen()
    audio.currentTime = ziel
    zeit = ziel
  }
</script>

<audio
  bind:this={audio}
  {src}
  preload="metadata"
  onloadedmetadata={laengeLesen}
  ondurationchange={laengeLesen}
  ontimeupdate={() => !sucht && (zeit = audio.currentTime)}
  onplay={() => (laeuft = true)}
  onpause={() => (laeuft = false)}
></audio>

<div class="spieler">
  <button onclick={umschalten} aria-label={laeuft ? 'Pause' : 'Abspielen'}>
    {#if laeuft}<Pause size={22} fill="currentColor" />{:else}<Play size={22} fill="currentColor" />{/if}
  </button>
  <input
    type="range"
    min="0"
    max={laenge || 1}
    step="0.1"
    value={zeit}
    disabled={!laenge}
    oninput={springen}
    aria-label="Stelle in der Aufnahme"
    aria-valuetext={text(zeit)}
  />
  <span class="zeit">{text(zeit)}{laenge ? ` / ${text(laenge)}` : ''}</span>
</div>
{#if fehler}<p class="fehler klein">Die Aufnahme lässt sich hier nicht abspielen.</p>{/if}

<style>
  .spieler {
    display: flex;
    align-items: center;
    gap: 0.8rem;
  }
  button {
    flex: none;
    width: 3rem;
    height: 3rem;
    padding: 0;
    border-radius: 50%;
    background: var(--flaeche);
    color: var(--auf-flaeche);
  }
  input {
    flex: 1;
    min-width: 0;
    padding: 0;
    border: 0;
    background: none;
  }
  .zeit {
    flex: none;
    font-size: 0.85rem;
    font-variant-numeric: tabular-nums;
    color: var(--text-2);
  }
</style>
