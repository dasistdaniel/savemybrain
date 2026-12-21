<script lang="ts">
  import ArchiveIcon from '@lucide/svelte/icons/archive'
  import ArrowLeft from '@lucide/svelte/icons/arrow-left'
  import Bell from '@lucide/svelte/icons/bell'
  import ScrollText from '@lucide/svelte/icons/scroll-text'
  import ChevronRight from '@lucide/svelte/icons/chevron-right'
  import CircleUser from '@lucide/svelte/icons/circle-user'
  import Cpu from '@lucide/svelte/icons/cpu'
  import Type from '@lucide/svelte/icons/type'
  import UserPlus from '@lucide/svelte/icons/user-plus'
  import Users from '@lucide/svelte/icons/users'
  import type { Component } from 'svelte'
  import { zustand } from '../lib/zustand.svelte'
  import ListChecks from '@lucide/svelte/icons/list-checks'
  import Archiv from './einstellungen/Archiv.svelte'
  import Benachrichtigungen from './einstellungen/Benachrichtigungen.svelte'
  import Familie from './einstellungen/Familie.svelte'
  import Nachlass from './einstellungen/Nachlass.svelte'
  import Katalog from './einstellungen/Katalog.svelte'
  import Namen from './einstellungen/Namen.svelte'
  import Profil from './einstellungen/Profil.svelte'
  import Ki from './einstellungen/Ki.svelte'
  import Einladungen from './einstellungen/Einladungen.svelte'

  // Jede neue Einstellung bekommt hier einen Eintrag und eine eigene Datei
  // in views/einstellungen/. Adresse: #/einstellungen/<pfad>
  type Punkt = { pfad: string; titel: string; text: string; symbol: typeof CircleUser; ansicht: Component }
  const PUNKTE: Punkt[] = [
    {
      pfad: 'profil',
      titel: 'Profil und Passwort',
      text: 'Dein Name, Passwort ändern.',
      symbol: CircleUser,
      ansicht: Profil
    },
    {
      pfad: 'familie',
      titel: 'Familie',
      text: 'Wer deine Geschichten lesen und dir Fragen stellen darf, und welche Geschichten sichtbar sind.',
      symbol: Users,
      ansicht: Familie
    },
    {
      pfad: 'nachlass',
      titel: 'Nachlass',
      text: 'Ein Brief zum Ausdrucken, mit dem deine Familie nach deinem Tod an alles herankommt.',
      symbol: ScrollText,
      ansicht: Nachlass
    },
    {
      pfad: 'benachrichtigungen',
      titel: 'Benachrichtigungen',
      text: 'Nachrichten aufs Handy, über ntfy oder einen anderen Dienst.',
      symbol: Bell,
      ansicht: Benachrichtigungen
    },
    {
      pfad: 'fragen',
      titel: 'Fragenkatalog',
      text: 'Fragen ändern, hinzufügen und löschen, als Datei sichern oder einlesen.',
      symbol: ListChecks,
      ansicht: Katalog
    },
    {
      pfad: 'namen',
      titel: 'Namen',
      text: 'Namen und seltene Wörter, die beim Abschreiben richtig geschrieben werden sollen.',
      symbol: Type,
      ansicht: Namen
    },
    {
      pfad: 'ki',
      titel: 'KI und Datenschutz',
      text: 'Womit deine Aufnahmen abgeschrieben werden und ob dabei etwas das Haus verlässt.',
      symbol: Cpu,
      ansicht: Ki
    },
    {
      pfad: 'einladungen',
      titel: 'Freunde fragen',
      text: 'Einladungslinks mit einer Frage an Freunde und Familie: anlegen, teilen, ungültig machen.',
      symbol: UserPlus,
      ansicht: Einladungen
    },
    {
      pfad: 'archiv',
      titel: 'Archiv',
      text: 'Gelöschte Geschichten zurückholen oder endgültig löschen.',
      symbol: ArchiveIcon,
      ansicht: Archiv
    }
  ]

  type Props = { unterpunkt: string | null }
  let { unterpunkt }: Props = $props()

  const punkt = $derived(PUNKTE.find((p) => p.pfad === unterpunkt) ?? null)
</script>

{#snippet liste()}
  {#each PUNKTE as p (p.pfad)}
    <a class="zeile" class:an={p === punkt} href="#/einstellungen/{p.pfad}" aria-current={p === punkt ? 'page' : undefined}>
      <p.symbol size={22} strokeWidth={1.8} aria-hidden="true" />
      <span class="name">
        <span class="titel">{p.titel}</span>
        <span class="leise klein">{p.text}</span>
      </span>
      <ChevronRight size={20} aria-hidden="true" />
    </a>
  {/each}
{/snippet}

{#if punkt}
  <div class="neben" class:allein={zustand.nimmtAuf}>
    <!-- Nur auf großen Bildschirmen. Fehlt, solange etwas offen ist, das beim Weggehen verloren wäre -->
    {#if !zustand.nimmtAuf}
      <nav class="auswahl nicht-drucken" aria-label="Einstellungen">{@render liste()}</nav>
    {/if}
    <div class="punkt">
      <a class="zurueck" href="#/einstellungen"><ArrowLeft size={18} /> Einstellungen</a>
      <h1>{punkt.titel}</h1>
      <punkt.ansicht />
    </div>
  </div>
{:else}
  <h1>Einstellungen</h1>
  <div class="uebersicht">{@render liste()}</div>
{/if}

<style>
  .zeile {
    display: flex;
    align-items: center;
    gap: 1rem;
    padding: 1rem 0;
    border-bottom: 1px solid var(--linie);
    text-decoration: none;
    color: var(--akzent);
  }
  .name {
    flex: 1;
    display: flex;
    flex-direction: column;
    gap: 0.1rem;
  }
  .titel {
    font-weight: 600;
    color: var(--text);
  }
  .auswahl {
    display: none;
  }
  @media (min-width: 1200px) {
    .uebersicht {
      display: grid;
      grid-template-columns: 1fr 1fr;
      gap: 0 3rem;
      margin-bottom: 2rem;
    }
    .neben:not(.allein) {
      display: grid;
      grid-template-columns: 16rem minmax(0, 1fr);
      gap: 0 3rem;
      align-items: start;
    }
    .neben:not(.allein) .zurueck {
      display: none;
    }
    .punkt {
      max-width: 46rem;
    }
    .allein .punkt {
      margin-inline: auto;
    }
    .auswahl {
      display: block;
      position: sticky;
      top: 2rem;
    }
    .auswahl .zeile {
      padding: 0.6rem 0.8rem;
      border: 0;
      border-radius: 12px;
      gap: 0.8rem;
    }
    .auswahl .zeile.an,
    .auswahl .zeile:hover {
      background: var(--karte-2);
    }
    .auswahl .leise,
    .auswahl .zeile > :global(svg:last-child) {
      display: none;
    }
  }
  @media (hover: hover) {
    .uebersicht .zeile:hover .titel {
      text-decoration: underline;
      text-underline-offset: 0.2em;
    }
  }
</style>
