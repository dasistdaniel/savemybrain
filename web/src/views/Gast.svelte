<script lang="ts">
  /** Seite für eingeladene Freunde: ohne Konto, nur diese eine Frage. */
  import Rekorder from '../components/Rekorder.svelte'
  import { api, type GastEinladung } from '../lib/api'
  import { hochladen } from '../lib/upload'

  type Props = { token: string }
  let { token }: Props = $props()

  let e = $state<GastEinladung | null>(null)
  let fehler = $state('')
  let name = $state('')
  let aufnahme = $state<{ blob: Blob; mime: string; url: string } | null>(null)
  let zustimmung = $state(false)
  let sendet = $state(false)
  let fortschritt = $state(0)
  let fertig = $state(false)

  $effect(() => {
    api.gastEinladung(token).then(
      (x) => {
        e = x
        name = x.name
      },
      (x) => (fehler = (x as Error).message)
    )
  })

  function aufgenommen(blob: Blob, mime: string) {
    aufnahme = { blob, mime, url: URL.createObjectURL(blob) }
    fertig = false
  }

  function verwerfen() {
    if (!confirm('Diese Aufnahme verwerfen?')) return
    if (aufnahme) URL.revokeObjectURL(aufnahme.url)
    aufnahme = null
  }

  async function senden() {
    if (!aufnahme || !zustimmung) return
    sendet = true
    fortschritt = 0
    fehler = ''
    try {
      const id = await hochladen(aufnahme.blob, aufnahme.mime, (a) => (fortschritt = a), undefined, { 'X-Einladung': token })
      const r = await api.gastAntwort(token, { upload_id: id, name: name.trim(), zustimmung })
      if (e) e.antworten = r.antworten
      URL.revokeObjectURL(aufnahme.url)
      aufnahme = null
      fertig = true
    } catch (x) {
      fehler = 'Senden hat nicht geklappt: ' + (x as Error).message + '. Die Aufnahme ist noch da, bitte noch einmal versuchen.'
    } finally {
      sendet = false
    }
  }
</script>

{#if fehler && !e}
  <section class="karte mitte">
    <h1>Hm.</h1>
    <p>{fehler}</p>
    <p class="leise klein">Frag am besten bei der Person nach, die dir den Link geschickt hat.</p>
  </section>
{:else if !e}
  <p class="leise mitte">…</p>
{:else}
  <section class="karte frage">
    <p class="abschnitt">{e.von} möchte dich etwas fragen</p>
    <h1>{e.frage}</h1>
  </section>

  {#if sendet}
    <section class="karte mitte">
      <h2>Wird gesendet …</h2>
      <progress value={fortschritt} max="1"></progress>
      <p class="leise">{Math.round(fortschritt * 100)} %. Bitte die Seite offen lassen.</p>
    </section>
  {:else if fertig}
    <section class="karte mitte">
      <h2>Danke, {name.trim() || e.name}! 💛</h2>
      <p>Deine Antwort ist bei {e.von} angekommen.</p>
      <p class="leise klein">Dir fällt noch etwas ein? Du kannst einfach noch eine Aufnahme machen.</p>
      <button onclick={() => (fertig = false)}>Noch etwas erzählen</button>
    </section>
  {:else if aufnahme}
    <section class="karte">
      <h2>Deine Aufnahme</h2>
      {#if aufnahme.mime.startsWith('video')}
        <!-- svelte-ignore a11y_media_has_caption -->
        <video src={aufnahme.url} controls playsinline></video>
      {:else}
        <audio src={aufnahme.url} controls></audio>
      {/if}
      <label>Dein Name <input bind:value={name} maxlength="60" /></label>
      <label class="zustimmung">
        <input type="checkbox" bind:checked={zustimmung} />
        <span>
          Ich bin einverstanden, dass diese Aufnahme dauerhaft in {e.von}s Erinnerungsarchiv bleibt, auch für
          {e.von}s Familie.
        </span>
      </label>
      <div class="knoepfe">
        <button class="haupt" onclick={senden} disabled={!zustimmung}>Senden</button>
        <button class="leise" onclick={verwerfen}>Verwerfen</button>
      </div>
      {#if fehler}<p class="fehler">{fehler}</p>{/if}
    </section>
  {:else}
    <section class="karte">
      <Rekorder onfertig={aufgenommen} />
      <p class="leise klein mitte">Einfach erzählen, so lange du magst. Vor dem Senden kannst du es dir noch einmal anhören.</p>
    </section>
  {/if}

  <details class="leise klein">
    <summary>Wo landet meine Aufnahme?</summary>
    <p>
      {e.von} sammelt mit SaveMyBrain Geschichten aus seinem Leben für seine Kinder. Deine Aufnahme wird auf
      {e.von}s eigenem Server zu Hause gespeichert, nicht bei einer Firma. Ein Programm auf {e.von}s Computer
      schreibt sie als Text ab. Hören und lesen können sie {e.von} und später seine Familie. Du brauchst dafür kein
      Konto. Möchtest du eine Aufnahme zurückziehen, sag {e.von} einfach Bescheid.
    </p>
  </details>
{/if}

<style>
  .abschnitt {
    color: var(--akzent);
    font-size: 0.85rem;
    text-transform: uppercase;
    letter-spacing: 0.05em;
    margin: 0;
  }
  video,
  audio {
    width: 100%;
    border-radius: 12px;
  }
  progress {
    width: 100%;
  }
  .zustimmung {
    display: flex;
    flex-direction: row;
    gap: 0.6rem;
    align-items: flex-start;
    font-weight: 400;
    margin: 1rem 0;
  }
  .zustimmung input {
    margin-top: 0.25rem;
    flex: none;
  }
  details {
    margin-top: 1.5rem;
  }
</style>
