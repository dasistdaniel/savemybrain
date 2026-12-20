<script lang="ts">
  /** Lesezugänge für die Familie, Freigaben und weggelegte Fragen. */
  import UserPlus from '@lucide/svelte/icons/user-plus'
  import { onMount } from 'svelte'
  import { api, datumText, familienLink, namenText, type Familienfrage, type GeschichteKurz, type Zugang } from '../../lib/api'
  import { zustand } from '../../lib/zustand.svelte'

  // Nach dem Tod des Erzählers führt der Verwalter die Familie weiter
  const verwalter = zustand.ich?.verwalter ?? false

  let zugaenge = $state<Zugang[] | null>(null)
  let geschichten = $state<GeschichteKurz[]>([])
  let weggelegt = $state<Familienfrage[]>([])
  let fehler = $state('')
  let laeuft = $state(false)
  let kopiert = $state<number | null>(null)

  let neu = $state(false)
  let name = $state('')
  let pin = $state('')
  let mitPin = $state(true)
  // Zugang, der gerade eine neue PIN bekommt
  let aendert = $state<number | null>(null)
  // Nur hier und nur jetzt zu sehen: gespeichert ist die PIN nicht
  let gezeigt = $state<{ id: number; pin: string } | null>(null)

  // Für wen gerade angehakt wird: null = alle
  let blick = $state<Zugang | null>(null)
  const frei = $derived(geschichten.filter(sichtbar).length)

  function sichtbar(g: GeschichteKurz) {
    if (g.spaeter) return false
    return g.freigabe === 'familie' || (blick !== null && g.fuer.some((z) => z.id === blick?.id))
  }

  onMount(async () => {
    try {
      const [z, g] = await Promise.all([api.zugaenge(), api.geschichten()])
      zugaenge = z
      geschichten = g
      if (!verwalter) weggelegt = (await api.familienfragen()).weggelegt
    } catch (e) {
      fehler = (e as Error).message
    }
  })

  function zufallsPin() {
    const leicht = (p: string) => new Set(p).size < 3 || '0123456789'.includes(p) || '9876543210'.includes(p)
    let p: string
    do p = String(crypto.getRandomValues(new Uint32Array(1))[0] % 10000).padStart(4, '0')
    while (leicht(p))
    return p
  }

  async function tun(f: () => Promise<void>) {
    fehler = ''
    laeuft = true
    try {
      await f()
    } catch (e) {
      fehler = (e as Error).message
    } finally {
      laeuft = false
    }
  }

  function anlegen(e: SubmitEvent) {
    e.preventDefault()
    tun(async () => {
      const z = await api.zugangAnlegen(name.trim(), mitPin ? pin : '')
      zugaenge = [...(zugaenge ?? []), z]
      gezeigt = mitPin ? { id: z.id, pin } : null
      neu = false
      name = ''
    })
  }

  function neuePin(e: SubmitEvent, z: Zugang) {
    e.preventDefault()
    tun(async () => {
      const g = await api.zugangNeuePin(z.id, mitPin ? pin : '')
      zugaenge = (zugaenge ?? []).map((x) => (x.id === z.id ? g : x))
      gezeigt = mitPin ? { id: z.id, pin } : null
      aendert = null
    })
  }

  function entfernen(z: Zugang) {
    if (!confirm(`Zugang für ${z.name} entfernen? Der Link geht dann sofort nicht mehr.`)) return
    tun(async () => {
      await api.zugangEntfernen(z.id)
      zugaenge = (zugaenge ?? []).filter((x) => x.id !== z.id)
      blick = null
      geschichten = await api.geschichten()
    })
  }

  async function teilen(z: Zugang) {
    const url = familienLink(z.token)
    if (navigator.share) {
      try {
        // Ohne PIN: wer die Nachricht abfängt, soll nicht beides haben
        await navigator.share({
          title: verwalter ? `Geschichten von ${zustand.ich?.anzeigename}` : 'Meine Geschichten',
          text: `Hallo ${z.name}, hier kannst du ${verwalter ? `Geschichten aus dem Leben von ${zustand.ich?.anzeigename} anhören` : 'Geschichten aus meinem Leben anhören und mir Fragen stellen'}.${z.pin ? ' Die PIN sage ich dir extra.' : ''}`,
          url
        })
        return
      } catch (x) {
        if ((x as Error).name === 'AbortError') return
      }
    }
    try {
      await navigator.clipboard.writeText(url)
      kopiert = z.id
      setTimeout(() => (kopiert = null), 2500)
    } catch {
      prompt('Link zum Kopieren:', url)
    }
  }

  function zusatz(g: GeschichteKurz) {
    const namen = namenText(g.fuer.map((z) => z.name))
    // Ändern geht in der Geschichte selbst, damit hier kein Fehltipp sie schon jetzt freigibt
    if (g.spaeter) return `nach meinem Tod für ${namen || 'alle'}`
    if (blick) return g.freigabe === 'familie' ? 'für alle' : ''
    return namen && `nur ${namen}`
  }

  function umschalten(g: GeschichteKurz) {
    const an = !sichtbar(g)
    let fuer: number[] = []
    if (blick) {
      const id = blick.id
      // Einer Person etwas nehmen, das alle sehen: die anderen behalten es
      const bisher = (g.freigabe === 'familie' ? (zugaenge ?? []) : g.fuer).map((z) => z.id)
      fuer = an ? [...bisher, id] : bisher.filter((x) => x !== id)
    }
    const freigabe = fuer.length ? 'personen' : an ? 'familie' : 'privat'
    return tun(async () => {
      const neu = await api.aendern(g.id, { freigabe, fuer })
      geschichten = geschichten.map((x) => (x.id === g.id ? { ...x, freigabe: neu.freigabe, fuer: neu.fuer, spaeter: neu.spaeter } : x))
    })
  }

  async function alle(an: boolean) {
    const rest = geschichten.filter((g) => !g.spaeter && sichtbar(g) !== an)
    const wer = blick ? blick.name : 'die ganze Familie'
    if (an && !confirm(`${rest.length} ${rest.length === 1 ? 'Geschichte' : 'Geschichten'} für ${wer} freigeben?`)) return
    for (const g of rest) {
      await umschalten(g)
      if (fehler) return
    }
  }

  function vorlegen(f: Familienfrage) {
    tun(async () => {
      weggelegt = (await api.familienfrageUmstellen(f.id, 'vorlegen')).weggelegt
    })
  }

  function datum(t: number) {
    return datumText(new Date(t * 1000).toISOString().slice(0, 10))
  }
</script>

<p class="leise">
  Gib jedem in der Familie einen eigenen Link, auf Wunsch mit PIN. Damit kann man freigegebene Geschichten lesen und
  anhören{verwalter ? '' : ' und dir Fragen stellen'}, aber nichts ändern.
</p>

{#snippet pinFeld()}
  <label class="haken">
    <input type="checkbox" bind:checked={mitPin} />
    <span>Mit PIN schützen</span>
  </label>
  {#if mitPin}
    <label>PIN (4 bis 8 Ziffern) <input bind:value={pin} inputmode="numeric" pattern="[0-9]{'{'}4,8{'}'}" autocomplete="off" required /></label>
  {:else}
    <p class="leise klein">Dann genügt der Link. Wer ihn weitergeschickt bekommt, kann alles Freigegebene lesen.</p>
  {/if}
{/snippet}

{#if fehler}<p class="fehler" role="alert">{fehler}</p>{/if}

{#if zugaenge}
  <section class="karte">
    <h2>Wer darf lesen?</h2>
    {#each zugaenge as z (z.id)}
      <div class="zugang">
        <p>
          <strong>{z.name}</strong>
          <span class="leise klein">
            · {z.pin ? 'mit PIN' : 'ohne PIN'} · {z.gesperrt ? 'gesperrt, zu oft die falsche PIN' : z.zuletzt ? `zuletzt da am ${datum(z.zuletzt)}` : 'noch nicht da gewesen'}
          </span>
        </p>
        {#if gezeigt?.id === z.id}
          <p class="pin">
            PIN für {z.name}: <strong>{gezeigt.pin}</strong><br />
            <span class="klein">Jetzt merken, sie wird nicht noch einmal angezeigt. Sag sie {z.name} am besten persönlich.</span>
          </p>
        {/if}
        {#if aendert === z.id}
          <form onsubmit={(e) => neuePin(e, z)}>
            {@render pinFeld()}
            <p class="leise klein">{z.name} muss den Link danach auf allen Geräten neu öffnen.</p>
            <div class="knoepfe">
              <button class="haupt" disabled={laeuft}>Speichern</button>
              <button type="button" class="leise" onclick={() => (aendert = null)}>Abbrechen</button>
            </div>
          </form>
        {:else}
          <p class="klein">
            <button class="link" onclick={() => teilen(z)}>{kopiert === z.id ? 'Link kopiert' : 'Link teilen'}</button>
            · <button class="link" onclick={() => { aendert = z.id; gezeigt = null; pin = zufallsPin(); mitPin = true }}>{z.pin ? 'PIN ändern' : 'PIN festlegen'}</button>
            · <button class="link" onclick={() => entfernen(z)}>Entfernen</button>
          </p>
        {/if}
      </div>
    {/each}
    {#if neu}
      <form class="neu" onsubmit={anlegen}>
        <label>Für wen? <input bind:value={name} maxlength="60" placeholder="z. B. Lisa" required /></label>
        {@render pinFeld()}
        <div class="knoepfe">
          <button class="haupt" disabled={laeuft || !name.trim()}>Zugang anlegen</button>
          <button type="button" class="leise" onclick={() => (neu = false)}>Abbrechen</button>
        </div>
      </form>
    {:else}
      <button onclick={() => { neu = true; gezeigt = null; pin = zufallsPin(); mitPin = true }}><UserPlus size={18} /> Zugang anlegen</button>
    {/if}
  </section>

  <section class="karte">
    <h2>Was ist sichtbar?</h2>
    {#if zugaenge.length}
      <div class="chips" role="group" aria-label="Für wen?">
        <button class="chip" class:an={!blick} aria-pressed={!blick} onclick={() => (blick = null)}>Für alle</button>
        {#each zugaenge as z (z.id)}
          <button class="chip" class:an={blick?.id === z.id} aria-pressed={blick?.id === z.id} onclick={() => (blick = z)}>{z.name}</button>
        {/each}
      </div>
    {/if}
    <p class="leise klein">
      {#if blick}
        {blick.name} sieht {frei} von {geschichten.length} Geschichten.
      {:else}
        {frei} von {geschichten.length} Geschichten sehen alle, auch wer später dazukommt.
      {/if}
    </p>
    {#each geschichten as g (g.id)}
      <label class="haken">
        <input type="checkbox" checked={sichtbar(g)} disabled={laeuft || g.spaeter} onchange={() => umschalten(g)} />
        <span>{g.titel} <span class="leise klein">{[g.passiert?.slice(0, 4), zusatz(g)].filter(Boolean).join(' · ')}</span></span>
      </label>
    {:else}
      <p>Noch keine Geschichten.</p>
    {/each}
    {#if geschichten.length > 1}
      <div class="knoepfe">
        {#if geschichten.some((g) => !g.spaeter && !sichtbar(g))}<button onclick={() => alle(true)} disabled={laeuft}>Alle freigeben</button>{/if}
        {#if frei}<button class="leise" onclick={() => alle(false)} disabled={laeuft}>Keine freigeben</button>{/if}
      </div>
    {/if}
  </section>

  {#if weggelegt.length}
    <section class="karte">
      <h2>Weggelegte Fragen</h2>
      <p class="leise klein">Wer gefragt hat, sieht nicht, dass du sie weggelegt hast.</p>
      {#each weggelegt as f (f.id)}
        <div class="zugang">
          <p><strong>{f.name}:</strong> {f.text}</p>
          <p class="klein"><button class="link" onclick={() => vorlegen(f)}>Wieder vorlegen</button></p>
        </div>
      {/each}
    </section>
  {/if}
{:else if !fehler}
  <p class="leise">Lädt …</p>
{/if}

<style>
  h2 {
    margin: 0 0 0.6rem;
  }
  .zugang {
    border-bottom: 1px solid var(--linie);
    padding: 0.5rem 0;
    margin-bottom: 0.8rem;
    overflow-wrap: anywhere;
  }
  .zugang p {
    margin: 0.2rem 0;
  }
  .zugang .pin {
    background: var(--karte-2);
    border-radius: 12px;
    padding: 0.7rem 0.9rem;
    margin: 0.5rem 0;
  }
  .pin strong {
    font-size: 1.3rem;
    letter-spacing: 0.15em;
  }
</style>
