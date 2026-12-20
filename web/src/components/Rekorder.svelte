<script lang="ts">
  import { onDestroy } from 'svelte'
  import Mic from '@lucide/svelte/icons/mic'
  import Pause from '@lucide/svelte/icons/pause'
  import Play from '@lucide/svelte/icons/play'
  import Square from '@lucide/svelte/icons/square'
  import Video from '@lucide/svelte/icons/video'
  import { zustand } from '../lib/zustand.svelte'

  type Props = {
    onfertig: (blob: Blob, mime: string, dauer: number) => void
    /** Knopf ragt in die farbige Fläche darüber (Klasse „buehne mit-knopf“) */
    ueberlappt?: boolean
  }
  let { onfertig, ueberlappt = false }: Props = $props()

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

  $effect(() => {
    zustand.nimmtAuf = phase !== 'bereit'
  })

  onDestroy(() => {
    zustand.nimmtAuf = false
    if (rekorder && rekorder.state !== 'inactive') {
      rekorder.onstop = null
      rekorder.stop()
    }
    aufraeumen()
  })
</script>

<div class="rekorder" class:ueberlappt={ueberlappt && phase === 'bereit'}>
  <video bind:this={vorschau} class="vorschau" class:sichtbar={art === 'video' && phase !== 'bereit'} muted playsinline></video>

  {#if phase === 'bereit'}
    <button class="aufnahme" onclick={start} aria-label="Aufnahme starten">
      {#if art === 'video'}<Video size={40} />{:else}<Mic size={40} />{/if}
    </button>
    <p class="hinweis">Antippen und einfach erzählen</p>
    <div class="umschalter" role="radiogroup" aria-label="Art der Aufnahme">
      <button class:aktiv={art === 'audio'} onclick={() => (art = 'audio')} role="radio" aria-checked={art === 'audio'}>
        Nur Ton
      </button>
      <button class:aktiv={art === 'video'} onclick={() => (art = 'video')} role="radio" aria-checked={art === 'video'}>
        Mit Video
      </button>
    </div>
  {:else}
    <div class="laufend">
      <div class="zeit" class:blinkt={phase === 'pause'}>{zeit(sekunden)}</div>
      <div class="pegel"><div style="width: {Math.round(pegel * 100)}%"></div></div>
      <div class="knoepfe">
        <button onclick={pause}>
          {#if phase === 'pause'}<Play size={18} /> Weiter{:else}<Pause size={18} /> Pause{/if}
        </button>
        <button class="haupt" onclick={stopp}><Square size={16} fill="currentColor" /> Fertig</button>
      </div>
    </div>
  {/if}

  {#if fehler}<p class="fehler mitte">{fehler}</p>{/if}
</div>

<style>
  .rekorder {
    display: flex;
    flex-direction: column;
    align-items: center;
    gap: 0.9rem;
    padding: 1rem 0;
  }
  .rekorder.ueberlappt {
    padding-top: 0;
    margin-top: -3.25rem;
  }
  .aufnahme {
    width: 6.5rem;
    height: 6.5rem;
    border-radius: 50%;
    padding: 0;
    background: var(--sonne);
    color: var(--auf-sonne);
    transition: transform 0.12s ease-out;
  }
  .aufnahme:active {
    transform: scale(0.95);
  }
  .hinweis {
    margin: 0;
    font-size: 1.05rem;
  }
  .umschalter {
    display: flex;
    background: var(--karte-2);
    border-radius: 999px;
    padding: 4px;
  }
  .umschalter button {
    background: transparent;
    min-height: 2.4rem;
    padding: 0.35rem 1.1rem;
    border-radius: 999px;
    font-size: 0.95rem;
    font-weight: 400;
    color: var(--text-2);
  }
  .umschalter button.aktiv {
    background: var(--karte);
    color: var(--text);
    font-weight: 600;
  }
  .vorschau {
    display: none;
    max-height: 50vh;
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
    gap: 1.1rem;
  }
  .zeit {
    font-size: 3.4rem;
    line-height: 1.1;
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
    height: 10px;
    background: var(--karte-2);
    border-radius: 5px;
    overflow: hidden;
  }
  .pegel div {
    height: 100%;
    background: var(--sonne);
    transition: width 0.08s;
  }
</style>
