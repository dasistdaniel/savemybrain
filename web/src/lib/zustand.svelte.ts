import type { Ich } from './api'

export const zustand = $state({
  ich: null as Ich | null,
  geprueft: false,
  // Frische Installation: erst einrichten, dann anmelden
  einrichtung: false,
  // Während einer Aufnahme (und solange ein frischer Nachlassbrief zu sehen ist) ist die Navigation weg, damit kein Fehltipp sie abbricht
  nimmtAuf: false,
  // Suchtext der Zeitleiste: bleibt stehen, wenn man aus einer Geschichte zurückkommt
  suche: '',
  route: location.hash || '#/'
})

window.addEventListener('hashchange', () => {
  zustand.route = location.hash || '#/'
  window.scrollTo(0, 0)
})

export function gehe(ziel: string) {
  location.hash = ziel
}
