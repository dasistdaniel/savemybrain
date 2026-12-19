<script lang="ts">
  /** Fotos auswählen, bevor sie zusammen mit der Aufnahme hochgeladen werden. */
  import { onDestroy } from 'svelte'

  type Props = { fotos: File[] }
  let { fotos = $bindable() }: Props = $props()

  let eingabe: HTMLInputElement
  const urls = new Map<File, string>()

  function url(f: File) {
    if (!urls.has(f)) urls.set(f, URL.createObjectURL(f))
    return urls.get(f)!
  }

  function gewaehlt() {
    const neu = [...(eingabe.files ?? [])].filter((f) => f.type.startsWith('image/') || /\.(heic|heif)$/i.test(f.name))
    fotos = [...fotos, ...neu]
    eingabe.value = ''
  }

  function weg(f: File) {
    URL.revokeObjectURL(url(f))
    urls.delete(f)
    fotos = fotos.filter((x) => x !== f)
  }

  onDestroy(() => urls.forEach((u) => URL.revokeObjectURL(u)))
</script>

<div class="fotowahl">
  {#if fotos.length}
    <div class="raster">
      {#each fotos as f (f)}
        <div class="bild">
          <img src={url(f)} alt={f.name} />
          <button class="weg" aria-label="Foto entfernen" onclick={() => weg(f)}>✕</button>
        </div>
      {/each}
    </div>
  {/if}
  <label class="knopf">
    📷 {fotos.length ? 'Weitere Fotos' : 'Fotos dazu'}
    <input bind:this={eingabe} type="file" accept="image/*,.heic,.heif" multiple onchange={gewaehlt} hidden />
  </label>
</div>

<style>
  .fotowahl {
    margin: 0.8rem 0;
  }
  .raster {
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(84px, 1fr));
    gap: 0.4rem;
    margin-bottom: 0.6rem;
  }
  .bild {
    position: relative;
    aspect-ratio: 1;
  }
  img {
    width: 100%;
    height: 100%;
    object-fit: cover;
    border-radius: 8px;
    background: var(--linie);
  }
  .weg {
    position: absolute;
    top: 3px;
    right: 3px;
    padding: 0 0.4rem;
    border-radius: 50%;
    font-size: 0.8rem;
    line-height: 1.6;
    background: rgba(0, 0, 0, 0.6);
    color: #fff;
    border: none;
  }
  .knopf {
    display: inline-block;
    cursor: pointer;
    padding: 0.45rem 0.9rem;
    border: 1px solid var(--linie);
    border-radius: 999px;
    font-size: 0.9rem;
  }
</style>
