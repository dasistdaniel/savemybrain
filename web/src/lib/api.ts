export type Ich = {
  user: string
  anzeigename: string
  abschriften_offen: number
  /** mit dem Nachlass-Code angemeldet: lesen, freigeben, herunterladen */
  verwalter: boolean
  /** Jemand hat den Nachlass-Code eingegeben */
  nachlass: { frei_ab: number; frei: boolean } | null
}

export type Frage = { id: string; text: string; abschnitt: string }

export type Aufnahme = {
  datei: string
  typ: 'audio' | 'video'
  von: string
  aufgenommen: string
  abschrift: 'offen' | 'fertig' | 'fehler'
  text: string | null
  url: string
  vtt: string | null
  /** nur bei älteren Antworten auf Nachfragen der KI */
  nachfrage: string | null
}

export type Einladung = {
  id: number
  token: string
  name: string
  frage: string
  geschichte_id: string | null
  geschichte_titel: string | null
  erstellt: number
  gueltig_bis: number
  aktiv: boolean
  antworten: number
  zuletzt: number | null
}

export type GastEinladung = { von: string; name: string; frage: string; antworten: number }

export function einladungsLink(token: string) {
  return `${location.origin}/#/e/${token}`
}

/** Lesezugang einer Person aus der Familie. pin: ob eine nötig ist */
export type Zugang = { id: number; name: string; token: string; erstellt: number; zuletzt: number | null; pin: boolean; gesperrt: boolean }
/** zugang_id fehlt, wenn es den Zugang nicht mehr gibt */
export type Familienfrage = { id: number; name: string; text: string; erstellt: number; zugang_id: number | null }
export type Familienfragen = { offen: Familienfrage[]; weggelegt: Familienfrage[] }

/** Wer eine Geschichte sehen darf: 'privat', 'familie' (alle) oder 'personen' (nur die in fuer) */
export type Freigabe = {
  freigabe: string
  fuer: { id: number; name: string }[]
  /** erst nach dem Tod des Erzählers */
  spaeter: boolean
}

export type Nachlass = {
  /** wann der gültige Brief erstellt wurde */
  brief: number | null
  warte_tage: number
  ausgeloest: number | null
  frei_ab: number | null
  frei: boolean
}

/** Ziel für Benachrichtigungen; alles: nicht nur beim Nachlass-Code */
export type PushZiel = { id: number; dienst: string; adresse: string; alles: boolean; fehler: boolean }

export function tagText(sekunden: number) {
  return new Date(sekunden * 1000).toLocaleDateString('de-DE', { day: 'numeric', month: 'long', year: 'numeric' })
}

export function namenText(namen: string[]) {
  return namen.length < 2 ? (namen[0] ?? '') : `${namen.slice(0, -1).join(', ')} und ${namen.at(-1)}`
}

/** Was die Familie sieht, siehe familie.py */
export type FamilieListe = { id: string; titel: string; passiert: string | null; kategorie: string | null; titelbild: string | null }
export type FamilieFoto = { datei: string; beschreibung: string; aufgenommen: string | null; vorschau: string; gross: string }
export type FamilieGeschichte = {
  id: string
  titel: string
  passiert: string | null
  frage: string | null
  gefragt_von: string | null
  kategorie: string | null
  tags: string[]
  personen: string[]
  orte: string[]
  aufnahmen: Omit<Aufnahme, 'abschrift'>[]
  fotos: FamilieFoto[]
}
export type FamilieZugang = { von: string; name: string; pin: boolean; angemeldet: boolean; fragen: boolean }
export type EigeneFrage = { id: number; text: string; erstellt: number; geschichte_id: string | null; titel: string | null }

export function familienLink(token: string) {
  return `${location.origin}/#/f/${token}`
}

export type VerzeichnisArt = 'personen' | 'orte'

export type VerzeichnisZeile = {
  name: string
  auch: string[]
  beziehung?: string
  lebensdaten?: string
  /** in wie vielen Geschichten */
  n: number
  /** hat eine eigene Datei mit Angaben */
  seite: boolean
}

export type VerzeichnisEintrag = VerzeichnisZeile & {
  art: VerzeichnisArt
  notiz: string
  geschichten: { id: string; titel: string; passiert: string | null; kategorie: string | null; titelbild: string | null }[]
  mit_personen: string[]
  mit_orte: string[]
}

export function eintragLink(art: VerzeichnisArt, name: string) {
  return `#/${art}/${encodeURIComponent(name)}`
}

export type Foto = {
  datei: string
  beschreibung: string
  aufgenommen: string | null
  url: string
  vorschau: string
  gross: string
}

export type Geschichte = Freigabe & {
  id: string
  titel: string
  passiert: string | null
  orte: string[]
  personen: string[]
  frage: string | null
  /** Name, wenn jemand aus der Familie gefragt hat */
  gefragt_von: string | null
  kategorie: string | null
  tags: string[]
  erstellt: string
  pfad: string
  aufnahmen: Aufnahme[]
  fotos: Foto[]
  in_arbeit: boolean
  /** geht an kein fremdes Sprachmodell */
  nur_zuhause: boolean
}

export type GeschichteKurz = Freigabe & {
  id: string
  titel: string
  passiert: string | null
  frage: string | null
  kategorie: string | null
  tags: string[]
  titelbild: string | null
  erstellt: string
  n_aufnahmen: number
}

/** Dieses Schlagwort macht eine Geschichte zum Tagebucheintrag, siehe TAGEBUCH in archive.py */
export const TAGEBUCH = 'Tagebuch'
export const istTagebuch = (tags: string[]) => tags.some((t) => t.toLowerCase() === TAGEBUCH.toLowerCase())

/** Ausschnitt um die Fundstelle; feld ist leer, wenn sie im Erzählten liegt */
export type Treffer = { feld: string; vor: string; treffer: string; nach: string }

export type Archivierte = {
  id: string
  titel: string
  passiert: string | null
  archiviert: string | null
  /** ab dann ohne Passwort löschbar */
  frei_ab: string | null
  frei: boolean
  n_aufnahmen: number
  n_fotos: number
}

export class ApiFehler extends Error {
  constructor(public status: number, message: string) {
    super(message)
  }
}

let beiAbmeldung: () => void = () => {}
export function wennAbgemeldet(f: () => void) {
  beiAbmeldung = f
}

async function anfrage<T>(methode: string, pfad: string, daten?: unknown): Promise<T> {
  const r = await fetch(pfad, {
    method: methode,
    headers: daten === undefined ? {} : { 'Content-Type': 'application/json' },
    body: daten === undefined ? undefined : JSON.stringify(daten)
  })
  if (r.status === 401 && pfad !== '/api/anmelden' && !pfad.startsWith('/api/familie/')) beiAbmeldung()
  if (!r.ok) {
    let text = r.statusText
    try {
      const j = await r.json()
      text = typeof j.detail === 'string' ? j.detail : JSON.stringify(j.detail)
    } catch {}
    throw new ApiFehler(r.status, text)
  }
  return r.json() as Promise<T>
}

export type Profil = {
  anzeigename: string
  aus_env: boolean
}

export type EinrichtungDaten = { code: string; name: string; passwort: string }

export type KatalogFrage = { text: string; zuerst: boolean; beantwortet: boolean }
export type KatalogAbschnitt = { name: string; fragen: KatalogFrage[] }
export type Katalog = {
  /** eigene Fassung statt des mitgelieferten Katalogs */
  eigener: boolean
  abschnitte: KatalogAbschnitt[]
  fehlende: number
}
export type KatalogImport = { fragen: number; abschnitte: number; neu: number; katalog: Katalog }

export type Anbieter = { art: string; host?: string; modell?: string; geraet?: string; extern: boolean }
export type KiStatus = { zeit: number | null; abschrift: Anbieter | null; ki: Anbieter | null }

export const api = {
  katalog: () => anfrage<Katalog>('GET', '/api/katalog'),
  katalogSpeichern: (abschnitte: KatalogAbschnitt[]) => anfrage<Katalog>('PUT', '/api/katalog', { abschnitte }),
  katalogZuruecksetzen: () => anfrage<Katalog>('DELETE', '/api/katalog'),
  katalogStandardDazu: () => anfrage<Katalog>('POST', '/api/katalog/standard'),
  katalogImport: (text: string, modus: 'pruefen' | 'ergaenzen' | 'ersetzen') =>
    anfrage<KatalogImport>('POST', '/api/katalog/import', { text, modus }),
  kiStatus: () => anfrage<KiStatus>('GET', '/api/ki-status'),
  einrichtungNoetig: () => anfrage<{ noetig: boolean }>('GET', '/api/einrichtung'),
  einrichten: (d: EinrichtungDaten) => anfrage<Ich>('POST', '/api/einrichtung', d),
  profil: () => anfrage<Profil>('GET', '/api/profil'),
  profilSpeichern: (anzeigename: string) => anfrage<Profil>('PUT', '/api/profil', { anzeigename }),
  passwortAendern: (alt: string, neu: string) => anfrage('POST', '/api/passwort', { alt, neu }),
  ich: () => anfrage<Ich>('GET', '/api/ich'),
  anmelden: (passwort: string) => anfrage<Ich>('POST', '/api/anmelden', { passwort }),
  abmelden: () => anfrage('POST', '/api/abmelden'),
  frageHeute: (ueberspringen = 0) =>
    anfrage<{ frage: Frage | null; offen: number; gesamt: number }>(
      'GET',
      `/api/fragen/heute?ueberspringen=${ueberspringen}`
    ),
  geschichten: () => anfrage<GeschichteKurz[]>('GET', '/api/geschichten'),
  geschichte: (id: string) => anfrage<Geschichte>('GET', `/api/geschichten/${id}`),
  anlegen: (d: {
    upload_id: string
    titel: string
    passiert: string | null
    frage: string | null
    kategorie: string | null
    tags: string[]
    freigabe: string
    fuer: number[]
    spaeter: boolean
    familienfrage: number | null
  }) =>
    anfrage<Geschichte>('POST', '/api/geschichten', d),
  nachlass: () => anfrage<Nachlass>('GET', '/api/nachlass'),
  nachlassBrief: (passwort: string) =>
    anfrage<{ woerter: string[]; stand: Nachlass }>('POST', '/api/nachlass/brief', { passwort }),
  nachlassUngueltig: () => anfrage<Nachlass>('POST', '/api/nachlass/ungueltig'),
  nachlassStoppen: () => anfrage<Nachlass>('POST', '/api/nachlass/stoppen'),
  nachlassCode: (woerter: string) =>
    anfrage<{ von: string; frei: boolean; frei_ab: number }>('POST', '/api/nachlass/code', { woerter }),
  push: () => anfrage<PushZiel[]>('GET', '/api/push'),
  pushAnlegen: (d: { server?: string; thema?: string; token?: string; adresse?: string; alles: boolean }) =>
    anfrage<PushZiel>('POST', '/api/push', d),
  pushTesten: (id: number) => anfrage<PushZiel>('POST', `/api/push/${id}/testen`),
  pushEntfernen: (id: number) => anfrage('DELETE', `/api/push/${id}`),
  zugaenge: () => anfrage<Zugang[]>('GET', '/api/zugaenge'),
  zugangAnlegen: (name: string, pin: string) => anfrage<Zugang>('POST', '/api/zugaenge', { name, pin }),
  zugangNeuePin: (id: number, pin: string) => anfrage<Zugang>('POST', `/api/zugaenge/${id}/pin`, { pin }),
  zugangEntfernen: (id: number) => anfrage('DELETE', `/api/zugaenge/${id}`),
  familienfragen: () => anfrage<Familienfragen>('GET', '/api/familienfragen'),
  familienfrageUmstellen: (id: number, wie: 'weglegen' | 'vorlegen') =>
    anfrage<Familienfragen>('POST', `/api/familienfragen/${id}/${wie}`),
  familie: {
    zugang: (token: string) =>
      anfrage<FamilieZugang>('GET', `/api/familie/zugang/${encodeURIComponent(token)}`),
    anmelden: (token: string, pin: string) =>
      anfrage('POST', `/api/familie/zugang/${encodeURIComponent(token)}/anmelden`, { pin }),
    geschichten: () => anfrage<FamilieListe[]>('GET', '/api/familie/geschichten'),
    geschichte: (id: string) => anfrage<FamilieGeschichte>('GET', `/api/familie/geschichten/${id}`),
    suchen: (text: string) => anfrage<Record<string, Treffer>>('POST', '/api/familie/suche', { text }),
    fragen: () => anfrage<EigeneFrage[]>('GET', '/api/familie/fragen'),
    frageStellen: (text: string) => anfrage<EigeneFrage[]>('POST', '/api/familie/fragen', { text })
  },
  einladungen: (geschichteId?: string) =>
    anfrage<Einladung[]>('GET', `/api/einladungen${geschichteId ? `?geschichte_id=${geschichteId}` : ''}`),
  einladen: (d: { name: string; frage: string; geschichte_id?: string | null; tage?: number }) =>
    anfrage<Einladung>('POST', '/api/einladungen', d),
  einladungWiderrufen: (id: number) => anfrage<Einladung>('POST', `/api/einladungen/${id}/widerrufen`),
  gastEinladung: (token: string) => anfrage<GastEinladung>('GET', `/api/einladung/${encodeURIComponent(token)}`),
  gastAntwort: (token: string, d: { upload_id: string; name: string; zustimmung: boolean }) =>
    anfrage<{ ok: boolean; antworten: number }>('POST', `/api/einladung/${encodeURIComponent(token)}/antwort`, d),
  verzeichnis: (art: VerzeichnisArt) => anfrage<VerzeichnisZeile[]>('GET', `/api/verzeichnis/${art}`),
  eintrag: (art: VerzeichnisArt, name: string) =>
    anfrage<VerzeichnisEintrag>('GET', `/api/verzeichnis/${art}/eintrag?name=${encodeURIComponent(name)}`),
  eintragSpeichern: (
    art: VerzeichnisArt,
    name: string,
    d: Partial<Pick<VerzeichnisEintrag, 'name' | 'auch' | 'beziehung' | 'lebensdaten' | 'notiz'>>
  ) => anfrage<VerzeichnisEintrag>('PUT', `/api/verzeichnis/${art}/eintrag?name=${encodeURIComponent(name)}`, d),
  zusammenfuehren: (art: VerzeichnisArt, name: string, nach: string) =>
    anfrage<VerzeichnisEintrag>('POST', `/api/verzeichnis/${art}/eintrag/zusammenfuehren?name=${encodeURIComponent(name)}`, {
      nach
    }),
  aendern: (
    id: string,
    d: Partial<Pick<Geschichte, 'titel' | 'passiert' | 'orte' | 'personen' | 'kategorie' | 'tags' | 'nur_zuhause'>> & { freigabe?: string; fuer?: number[]; spaeter?: boolean }
  ) =>
    anfrage<Geschichte>('PATCH', `/api/geschichten/${id}`, d),
  aufnahmeDazu: (id: string, upload_id: string) =>
    anfrage<Geschichte>('POST', `/api/geschichten/${id}/aufnahmen`, { upload_id }),
  fotoDazu: (id: string, upload_id: string, beschreibung = '') =>
    anfrage<Geschichte>('POST', `/api/geschichten/${id}/fotos`, { upload_id, beschreibung }),
  fotoAendern: (id: string, datei: string, beschreibung: string) =>
    anfrage<Geschichte>('PATCH', `/api/geschichten/${id}/fotos/${encodeURIComponent(datei)}`, { beschreibung }),
  fotoEntfernen: (id: string, datei: string) =>
    anfrage<Geschichte>('DELETE', `/api/geschichten/${id}/fotos/${encodeURIComponent(datei)}`),
  suchen: (text: string) => anfrage<Record<string, Treffer>>('POST', '/api/suche', { text }),
  archivieren: (id: string) => anfrage('POST', `/api/geschichten/${id}/archivieren`),
  archivierte: () => anfrage<{ frist_tage: number; geschichten: Archivierte[] }>('GET', '/api/archiviert'),
  wiederherstellen: (id: string) => anfrage('POST', `/api/archiviert/${id}/wiederherstellen`),
  endgueltigLoeschen: (id: string, bestaetigung = '', passwort = '') =>
    anfrage('POST', `/api/archiviert/${id}/loeschen`, { bestaetigung, passwort }),
  kategorien: () => anfrage<{ kategorien: string[]; tags: string[] }>('GET', '/api/kategorien'),
  namen: () => anfrage<{ namen: string[] }>('GET', '/api/namen'),
  namenSpeichern: (namen: string[]) => anfrage<{ namen: string[] }>('PUT', '/api/namen', { namen }),
  abschriftKorrigieren: (id: string, datei: string, text: string) =>
    anfrage<Geschichte>('PUT', `/api/geschichten/${id}/aufnahmen/${encodeURIComponent(datei)}/abschrift`, { text }),
  neuAbschreiben: (id: string, datei: string) =>
    anfrage<Geschichte>('POST', `/api/geschichten/${id}/aufnahmen/${encodeURIComponent(datei)}/neu-abschreiben`)
}

const MONATE = ['Januar', 'Februar', 'März', 'April', 'Mai', 'Juni', 'Juli', 'August', 'September', 'Oktober', 'November', 'Dezember']
export { MONATE }

export function wannText(passiert: string | null): string {
  if (!passiert) return 'ohne Datum'
  const [j, m, t] = passiert.split('-')
  if (t) return `${Number(t)}. ${MONATE[Number(m) - 1]} ${j}`
  if (m) return `${MONATE[Number(m) - 1]} ${j}`
  return j
}

export function datumText(iso: string | null | undefined): string {
  if (!iso) return ''
  const [j, m, t] = iso.split('-')
  return `${t}.${m}.${j}`
}
