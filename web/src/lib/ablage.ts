/**
 * Aufnahmen werden im Browser (IndexedDB) zwischengespeichert, bis der Upload
 * fertig ist. So geht nichts verloren, wenn die Verbindung abbricht oder das
 * Handy die Seite neu lädt.
 */

export type Wartend = {
  id: string
  blob: Blob
  mime: string
  dauer: number
  erstellt: number
  /** neue Geschichte … */
  titel?: string
  passiert?: string | null
  frage?: string | null
  kategorie?: string | null
  tags?: string[]
  freigabe?: string
  /** Zugänge, bei freigabe 'personen' */
  fuer?: number[]
  spaeter?: boolean
  /** Antwort auf eine Frage aus der Familie */
  familienfrage?: number | null
  /** … oder Ergänzung zu einer bestehenden */
  geschichteId?: string
  /** Fotos, die zur Geschichte gehören */
  fotos?: Blob[]
  /** Aufnahme ist schon oben, nur die Fotos fehlen noch */
  nurFotos?: boolean
}

const DB_NAME = 'savemybrain'
const STORE = 'wartend'

function oeffnen(): Promise<IDBDatabase> {
  return new Promise((ok, fehler) => {
    const r = indexedDB.open(DB_NAME, 1)
    r.onupgradeneeded = () => r.result.createObjectStore(STORE, { keyPath: 'id' })
    r.onsuccess = () => ok(r.result)
    r.onerror = () => fehler(r.error)
  })
}

async function mit<T>(modus: IDBTransactionMode, f: (s: IDBObjectStore) => IDBRequest<T>): Promise<T> {
  const db = await oeffnen()
  return new Promise((ok, fehler) => {
    const tx = db.transaction(STORE, modus)
    const r = f(tx.objectStore(STORE))
    tx.oncomplete = () => {
      db.close()
      ok(r.result)
    }
    tx.onerror = () => fehler(tx.error)
  })
}

export const ablage = {
  speichern: (w: Wartend) => mit('readwrite', (s) => s.put(w)),
  loeschen: (id: string) => mit('readwrite', (s) => s.delete(id)),
  alle: () => mit<Wartend[]>('readonly', (s) => s.getAll() as IDBRequest<Wartend[]>)
}
