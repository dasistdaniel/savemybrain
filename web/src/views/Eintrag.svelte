<script lang="ts">
  import ArrowLeft from '@lucide/svelte/icons/arrow-left'
  import MapPin from '@lucide/svelte/icons/map-pin'
  import User from '@lucide/svelte/icons/user'
  import { api, eintragLink, wannText, type VerzeichnisArt, type VerzeichnisEintrag } from '../lib/api'
  import { gehe } from '../lib/zustand.svelte'

  type Props = { art: VerzeichnisArt; name: string }
  let { art, name }: Props = $props()

  let e = $state<VerzeichnisEintrag | null>(null)
  let fehler = $state('')
  let bearbeiten = $state(false)
  let neu = $state({ name: '', beziehung: '', lebensdaten: '', notiz: '', auch: '' })
  let vereinen = $state(false)
  let ziel = $state('')
  let andere = $state<string[]>([])

  const person = $derived(art === 'personen')

  async function laden() {
    try {
      e = await api.eintrag(art, name)
      fehler = ''
    } catch (x) {
      fehler = (x as Error).message
    }
  }

  $effect(() => {
    art
    name
    bearbeiten = false
    vereinen = false
    laden()
  })

  function startBearbeiten() {
    if (!e) return
    neu = { name: e.name, beziehung: e.beziehung ?? '', lebensdaten: e.lebensdaten ?? '', notiz: e.notiz, auch: e.auch.join(', ') }
    bearbeiten = true
  }

  function weiter(n: VerzeichnisEintrag) {
    e = n
    bearbeiten = false
    vereinen = false
    fehler = ''
    // Neuer Name: Adresse anpassen, ohne neu zu laden
    if (n.name !== name) gehe(eintragLink(art, n.name))
  }

  async function speichern() {
    if (!e) return
    try {
      weiter(
        await api.eintragSpeichern(art, e.name, {
          name: neu.name,
          notiz: neu.notiz,
          auch: neu.auch.split(',').map((x) => x.trim()).filter(Boolean),
          ...(person ? { beziehung: neu.beziehung, lebensdaten: neu.lebensdaten } : {})
        })
      )
    } catch (x) {
      fehler = (x as Error).message
    }
  }

  async function startVereinen() {
    vereinen = true
    ziel = ''
    const l = await api.verzeichnis(art)
    andere = l.map((x) => x.name).filter((x) => x !== e?.name)
  }

  async function zusammenfuehren() {
    if (!e || !ziel.trim()) return
    if (!confirm(`„${e.name}“ und „${ziel.trim()}“ sind ${person ? 'dieselbe Person' : 'derselbe Ort'}? „${e.name}“ wird zu einem anderen Namen von „${ziel.trim()}“.`)) return
    try {
      weiter(await api.zusammenfuehren(art, e.name, ziel.trim()))
    } catch (x) {
      fehler = (x as Error).message
    }
  }

  function absaetze(t: string) {
    return t.split(/\n\s*\n/).map((x) => x.trim()).filter(Boolean)
  }
</script>

<a class="zurueck" href="#/{art}"><ArrowLeft size={18} /> {person ? 'Menschen' : 'Orte'}</a>

{#if fehler && !e}
  <p class="fehler">{fehler}</p>
{:else if e}
  <div class="spalten">
  <div>
  {#if bearbeiten}
    <section class="karte">
      <label>Name <input bind:value={neu.name} maxlength="60" /></label>
      {#if person}
        <label>Wer ist das für dich? <input bind:value={neu.beziehung} maxlength="200" placeholder="z. B. Mutter, Schulfreund, Kollege bei …" /></label>
        <label>Lebensdaten <input bind:value={neu.lebensdaten} maxlength="200" placeholder="z. B. 1952 in Bremen geboren" /></label>
      {/if}
      <label>
        Andere Namen
        <input bind:value={neu.auch} maxlength="1000" placeholder={person ? 'z. B. Mama, Mutti' : 'z. B. HH'} />
      </label>
      <p class="leise klein">Mit Komma trennen. Geschichten, in denen einer dieser Namen steht, erscheinen hier.</p>
      <label>
        Notizen
        <textarea bind:value={neu.notiz} rows="8" placeholder={person ? 'Was sollen deine Kinder über diesen Menschen wissen?' : 'Was verbindest du mit diesem Ort?'}></textarea>
      </label>
      <div class="knoepfe">
        <button class="haupt" onclick={speichern}>Speichern</button>
        <button class="leise" onclick={() => (bearbeiten = false)}>Abbrechen</button>
      </div>
    </section>
  {:else}
    <header>
      <h1>{e.name}</h1>
      {#if e.beziehung || e.lebensdaten}<p class="leise">{[e.beziehung, e.lebensdaten].filter(Boolean).join(' · ')}</p>{/if}
      {#if e.auch.length}<p class="leise klein">Auch: {e.auch.join(', ')}</p>{/if}
      <p class="leise klein">
        <button class="link" onclick={startBearbeiten}>{e.seite ? 'bearbeiten' : person ? 'Mehr über diese Person festhalten' : 'Mehr über diesen Ort festhalten'}</button>
        · <button class="link" onclick={startVereinen}>Zusammenführen</button>
      </p>
    </header>
    {#if e.notiz}
      <section class="karte text">
        {#each absaetze(e.notiz) as p}<p>{p}</p>{/each}
      </section>
    {/if}
  {/if}

  {#if vereinen}
    <section class="karte">
      <h2>Zusammenführen</h2>
      <p class="leise klein">Ist „{e.name}“ {person ? 'dieselbe Person' : 'derselbe Ort'} wie ein anderer Eintrag? Dann wird „{e.name}“ dort ein anderer Name, die Geschichten bleiben unverändert.</p>
      <input bind:value={ziel} list="andere-namen" placeholder="Name des anderen Eintrags" maxlength="60" />
      <datalist id="andere-namen">
        {#each andere as a (a)}<option value={a}></option>{/each}
      </datalist>
      <div class="knoepfe">
        <button class="haupt" onclick={zusammenfuehren} disabled={!ziel.trim()}>Zusammenführen</button>
        <button class="leise" onclick={() => (vereinen = false)}>Abbrechen</button>
      </div>
    </section>
  {/if}

  <h2>{e.geschichten.length === 1 ? '1 Geschichte' : `${e.geschichten.length} Geschichten`}</h2>
  {#each e.geschichten as g (g.id)}
    <a class="karte eintrag" href="#/geschichte/{g.id}">
      <span>
        <span class="titel">{g.titel}</span>
        <span class="leise klein">{wannText(g.passiert)}{g.kategorie ? ` · ${g.kategorie}` : ''}</span>
      </span>
      {#if g.titelbild}<img src={g.titelbild} alt="" loading="lazy" />{/if}
    </a>
  {:else}
    <p class="leise">In keiner Geschichte erwähnt.</p>
  {/each}

  </div>
  {#if e.mit_personen.length || e.mit_orte.length}
    <aside>
    <h2>Kommt vor mit</h2>
    <div class="chips">
      {#each e.mit_personen as p (p)}<a class="chip" href={eintragLink('personen', p)}><User size={15} /> {p}</a>{/each}
      {#each e.mit_orte as o (o)}<a class="chip" href={eintragLink('orte', o)}><MapPin size={15} /> {o}</a>{/each}
    </div>
    </aside>
  {/if}
  </div>

  {#if fehler}<p class="fehler">{fehler}</p>{/if}
{/if}

<style>
  header h1 {
    margin-bottom: 0.2rem;
  }
  header p {
    margin: 0.3rem 0;
  }
  h2 {
    margin-top: 1.8rem;
  }
  .karte h2 {
    margin-top: 0;
  }
  .text {
    margin-top: 1rem;
  }
  .text p {
    font-family: var(--erzaehlschrift);
    font-size: 1.08rem;
    line-height: 1.7;
    margin: 0.6rem 0;
  }
  input {
    width: 100%;
  }
  .karte > input {
    margin-bottom: 0.9rem;
  }
</style>
