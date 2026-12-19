<script lang="ts">
  import { onDestroy } from 'svelte'

  type Props = {
    onfertig: (blob: Blob, mime: string, dauer: number) => void
  }
  let { onfertig }: Props = $props()

  let art = $state<'audio' | 'video'>('audio')
  let phase = $state<'bereit' | 'laeuft' | 'pause'>('bereit')
  let sekunden = $state(0)
  let fehler = $state('')
  let pegel = $state(0)

  let stream: MediaStream | null = null
  let rekorder: MediaRecorder | null = null
  let stuecke: Blob[] = []
  let uhr: number | undefined
  let sperre: WakeLockSentinel | null = null
  let audioCtx: AudioContext | null = null
  let pegelSchleife: number | undefined
  let vorschau = $state<HTMLVideoElement | null>(null)

  function waehleMime(video: boolean): string {
    const kandidaten = video
      ? ['video/webm;codecs=vp9,opus', 'video/webm;codecs=vp8,opus', 'video/webm', 'video/mp4']
      : ['audio/webm;codecs=opus', 'audio/ogg;codecs=opus', 'audio/mp4', 'audio/webm']
    return kandidaten.find((m) => MediaRecorder.isTypeSupported(m)) ?? ''
  }

  function zeit(s: number) {
    const m = Math.floor(s / 60)
    return `${m}:${String(s % 60).padStart(2, '0')}`
  }

  function pegelStarten(s: MediaStream) {
    audioCtx = new AudioContext()
    const analyser = audioCtx.createAnalyser()
    analyser.fftSize = 512
    audioCtx.createMediaStreamSource(s).connect(analyser)
    const daten = new Uint8Array(analyser.fftSize)
    const schritt = () => {
      analyser.getByteTimeDomainData(daten)
      let max = 0
      for (const d of daten) max = Math.max(max, Math.abs(d - 128))
      pegel = Math.min(1, max / 64)
      pegelSchleife = requestAnimationFrame(schritt)
    }
    schritt()
  }

  async function start() {
    fehler = ''
    if (!navigator.mediaDevices?.getUserMedia) {
      fehler = 'Dieser Browser kann hier nicht aufnehmen. Die Seite muss über HTTPS geöffnet sein.'
      return
    }
    try {
      stream = await navigator.mediaDevices.getUserMedia({
        audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true },
        video: art === 'video' ? { width: { ideal: 1280 }, height: { ideal: 720 }, facingMode: 'user' } : false
      })
    } catch (e) {
      fehler = 'Kein Zugriff auf Mikrofon oder Kamera. Bitte im Browser erlauben.'
      return
    }
    const mime = waehleMime(art === 'video')
    rekorder = new MediaRecorder(stream, {
      mimeType: mime || undefined,
      audioBitsPerSecond: 64000,
      videoBitsPerSecond: art === 'video' ? 2_000_000 : undefined
    })
    stuecke = []
    rekorder.ondataavailable = (e) => e.data.size && stuecke.push(e.data)
    rekorder.onstop = () => {
      const typ = rekorder?.mimeType || mime || (art === 'video' ? 'video/webm' : 'audio/webm')
      const blob = new Blob(stuecke, { type: typ })
      const dauer = sekunden
      aufraeumen()
      phase = 'bereit'
      sekunden = 0
      onfertig(blob, typ, dauer)
    }
    rekorder.start(1000)
    phase = 'laeuft'
    sekunden = 0
    uhr = window.setInterval(() => phase === 'laeuft' && sekunden++, 1000)
    pegelStarten(stream)
    if (art === 'video' && vorschau) {
      vorschau.srcObject = stream
      vorschau.play().catch(() => {})
    }
    try {
      sperre = await navigator.wakeLock?.request('screen')
    } catch {}
  }

  function pause() {
    if (!rekorder) return
    if (phase === 'laeuft') {
      rekorder.pause()
      phase = 'pause'
    } else {
      rekorder.resume()
      phase = 'laeuft'
    }
  }

  function stopp() {
    rekorder?.stop()
  }

  function aufraeumen() {
    clearInterval(uhr)
    if (pegelSchleife) cancelAnimationFrame(pegelSchleife)
    audioCtx?.close()
    audioCtx = null
    stream?.getTracks().forEach((t) => t.stop())
    stream = null
    sperre?.release().catch(() => {})
    sperre = null
    if (vorschau) vorschau.srcObject = null
  }

  onDestroy(() => {
    if (rekorder && rekorder.state !== 'inactive') {
      rekorder.onstop = null
      rekorder.stop()
    }
    aufraeumen()
  })
</script>

<div class="rekorder">
  {#if phase === 'bereit'}
    <div class="umschalter" role="radiogroup" aria-label="Art der Aufnahme">
      <button class:aktiv={art === 'audio'} onclick={() => (art = 'audio')} role="radio" aria-checked={art === 'audio'}>
        🎙️ Erzählen
      </button>
      <button class:aktiv={art === 'video'} onclick={() => (art = 'video')} role="radio" aria-checked={art === 'video'}>
        🎥 Mit Video
      </button>
    </div>
  {/if}

  <video bind:this={vorschau} class="vorschau" class:sichtbar={art === 'video' && phase !== 'bereit'} muted playsinline></video>

  {#if phase === 'bereit'}
    <button class="aufnahme" onclick={start} aria-label="Aufnahme starten">
      <span class="punkt"></span>
    </button>
    <p class="hinweis">Antippen und einfach erzählen.</p>
  {:else}
    <div class="laufend">
      <div class="zeit" class:blinkt={phase === 'pause'}>{zeit(sekunden)}</div>
      <div class="pegel"><div style="width: {Math.round(pegel * 100)}%"></div></div>
      <div class="knoepfe">
        <button class="zweit" onclick={pause}>{phase === 'pause' ? '▶ Weiter' : '⏸ Pause'}</button>
        <button class="stopp" onclick={stopp}>■ Fertig</button>
      </div>
    </div>
  {/if}

  {#if fehler}<p class="fehler">{fehler}</p>{/if}
</div>

<style>
  .rekorder {
    display: flex;
    flex-direction: column;
    align-items: center;
    gap: 1rem;
  }
  .umschalter {
    display: flex;
    background: var(--karte-2);
    border-radius: 999px;
    padding: 4px;
  }
  .umschalter button {
    border: 0;
    background: transparent;
    padding: 0.55rem 1.1rem;
    border-radius: 999px;
    font-size: 1rem;
    color: var(--text-2);
  }
  .umschalter button.aktiv {
    background: var(--karte);
    color: var(--text);
    box-shadow: 0 1px 3px rgb(0 0 0 / 0.12);
  }
  .aufnahme {
    width: 96px;
    height: 96px;
    border-radius: 50%;
    border: 4px solid var(--rot);
    background: var(--karte);
    display: grid;
    place-items: center;
  }
  .punkt {
    width: 64px;
    height: 64px;
    border-radius: 50%;
    background: var(--rot);
  }
  .hinweis {
    color: var(--text-2);
    margin: 0;
  }
  .vorschau {
    display: none;
    width: 100%;
    max-height: 50vh;
    border-radius: 12px;
    background: #000;
    transform: scaleX(-1);
  }
  .vorschau.sichtbar {
    display: block;
  }
  .laufend {
    width: 100%;
    display: flex;
    flex-direction: column;
    align-items: center;
    gap: 0.9rem;
  }
  .zeit {
    font-size: 2.6rem;
    font-variant-numeric: tabular-nums;
    font-weight: 600;
  }
  .blinkt {
    animation: blinken 1.2s infinite;
  }
  @keyframes blinken {
    50% {
      opacity: 0.3;
    }
  }
  .pegel {
    width: 70%;
    height: 8px;
    background: var(--karte-2);
    border-radius: 4px;
    overflow: hidden;
  }
  .pegel div {
    height: 100%;
    background: var(--gruen);
    transition: width 0.08s;
  }
  .knoepfe {
    display: flex;
    gap: 0.75rem;
  }
  .stopp {
    background: var(--rot);
    color: white;
    border: 0;
  }
  .fehler {
    color: var(--rot);
    text-align: center;
  }
</style>
