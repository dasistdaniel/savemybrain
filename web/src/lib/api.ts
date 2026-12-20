export type Ich = { user: string; anzeigename: string; abschriften_offen: number }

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

export type Geschichte = {
  id: string
  titel: string
  passiert: string | null
  orte: string[]
  personen: string[]
  frage: string | null
  kategorie: string | null
  tags: string[]
  freigabe: string
  erstellt: string
  pfad: string
  aufnahmen: Aufnahme[]
  fotos: Foto[]
  in_arbeit: boolean
  /** geht an kein fremdes Sprachmodell */
  nur_zuhause: boolean
}

export type GeschichteKurz = {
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
  if (r.status === 401 && pfad !== '/api/anmelden') beiAbmeldung()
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
  }) =>
    anfrage<Geschichte>('POST', '/api/geschichten', d),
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
    d: Partial<Pick<Geschichte, 'titel' | 'passiert' | 'orte' | 'personen' | 'freigabe' | 'kategorie' | 'tags' | 'nur_zuhause'>>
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
