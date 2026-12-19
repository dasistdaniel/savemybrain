<script lang="ts">
  import type { Component } from 'svelte'
  import Namen from './einstellungen/Namen.svelte'
  import Profil from './einstellungen/Profil.svelte'
  import Ki from './einstellungen/Ki.svelte'
  import Einladungen from './einstellungen/Einladungen.svelte'

  // Jede neue Einstellung bekommt hier einen Eintrag und eine eigene Datei
  // in views/einstellungen/. Adresse: #/einstellungen/<pfad>
  type Punkt = { pfad: string; titel: string; text: string; ansicht: Component }
  const PUNKTE: Punkt[] = [
    {
      pfad: 'profil',
      titel: 'Profil und Passwort',
      text: 'Dein Name, für wen du erzählst, Passwort ändern.',
      ansicht: Profil
    },
    {
      pfad: 'namen',
      titel: 'Namen',
      text: 'Namen und seltene Wörter, die beim Abschreiben richtig geschrieben werden sollen.',
      ansicht: Namen
    },
    {
      pfad: 'ki',
      titel: 'KI und Datenschutz',
      text: 'Womit deine Aufnahmen abgeschrieben werden und ob dabei etwas das Haus verlässt.',
      ansicht: Ki
    },
    {
      pfad: 'einladungen',
      titel: 'Freunde fragen',
      text: 'Einladungslinks mit einer Frage an Freunde und Familie: anlegen, teilen, ungültig machen.',
      ansicht: Einladungen
    }
  ]

  type Props = { unterpunkt: string | null }
  let { unterpunkt }: Props = $props()

  const punkt = $derived(PUNKTE.find((p) => p.pfad === unterpunkt) ?? null)
</script>

{#if punkt}
  <p><a href="#/einstellungen">← Einstellungen</a></p>
  <h1>{punkt.titel}</h1>
  <punkt.ansicht />
{:else}
  <h1>Einstellungen</h1>
  {#each PUNKTE as p (p.pfad)}
    <a class="karte eintrag" href="#/einstellungen/{p.pfad}">
      <span class="titel">{p.titel}</span>
      <span class="leise klein">{p.text}</span>
    </a>
  {/each}
{/if}

<style>
  .eintrag {
    display: flex;
    flex-direction: column;
    gap: 0.2rem;
    text-decoration: none;
    color: inherit;
    margin-bottom: 0.5rem;
    padding: 0.8rem 1rem;
  }
  .titel {
    font-weight: 600;
  }
</style>
