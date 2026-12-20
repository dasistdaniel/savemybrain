import * as tus from 'tus-js-client'
import { api, type Geschichte } from './api'
import { ablage, type Wartend } from './ablage'

/** Lädt eine Datei in Stücken hoch und gibt die Upload-ID zurück. */
export function hochladen(
  blob: Blob,
  mime: string,
  fortschritt: (anteil: number) => void,
  dateiname?: string,
  kopf?: Record<string, string>
): Promise<string> {
  return new Promise((ok, fehler) => {
    const endung = mime.includes('mp4') ? 'mp4' : mime.includes('ogg') ? 'ogg' : 'webm'
    const upload = new tus.Upload(blob, {
      endpoint: '/api/uploads',
      chunkSize: 5 * 1024 * 1024,
      retryDelays: [0, 1000, 3000, 5000, 10000, 30000, 60000],
      metadata: { filetype: mime, filename: dateiname ?? `aufnahme.${endung}` },
      headers: kopf ?? {},
      storeFingerprintForResuming: false,
      onProgress: (gesendet, gesamt) => fortschritt(gesamt ? gesendet / gesamt : 0),
      onError: fehler,
      onSuccess: () => ok(upload.url!.split('/').pop()!)
    })
    upload.start()
  })
}

/** Lädt Fotos nacheinander zu einer Geschichte hoch. */
export async function fotosHochladen(
  geschichteId: string,
  dateien: (File | Blob)[],
  fortschritt: (anteil: number) => void
): Promise<Geschichte | null> {
  let g: Geschichte | null = null
  for (const [i, d] of dateien.entries()) {
    const name = d instanceof File ? d.name : `foto-${i + 1}.jpg`
    const id = await hochladen(d, d.type || 'image/jpeg', (a) => fortschritt((i + a) / dateien.length), name)
    g = await api.fotoDazu(geschichteId, id)
  }
  fortschritt(1)
  return g
}

/** Speichert erst im Browser, lädt dann hoch und legt die Geschichte an. */
export async function sichern(w: Wartend, fortschritt: (anteil: number) => void): Promise<Geschichte> {
  await ablage.speichern(w)
  const fotos = [...(w.fotos ?? [])]
  // Die Aufnahme zählt am meisten; Fotos teilen sich den Rest des Balkens
  const anteil = w.nurFotos ? 0 : fotos.length ? 0.8 : 1
  let g: Geschichte
  if (w.nurFotos && w.geschichteId) {
    g = await api.geschichte(w.geschichteId)
  } else {
    const uploadId = await hochladen(w.blob, w.mime, (a) => fortschritt(a * anteil))
    g = w.geschichteId
      ? await api.aufnahmeDazu(w.geschichteId, uploadId)
      : await api.anlegen({
          upload_id: uploadId,
          titel: w.titel ?? '',
          passiert: w.passiert ?? null,
          frage: w.frage ?? null,
          kategorie: w.kategorie ?? null,
          tags: w.tags ?? [],
          freigabe: w.freigabe ?? 'privat',
          fuer: w.fuer ?? [],
          spaeter: w.spaeter ?? false,
          familienfrage: w.familienfrage ?? null
        })
  }
  // Ab hier gibt es die Aufnahme schon: bei einem Abbruch nur noch die übrigen Fotos senden
  const gesamt = fotos.length
  while (fotos.length) {
    await ablage.speichern({
      ...w,
      blob: new Blob([]),
      nurFotos: true,
      geschichteId: g.id,
      fotos,
      titel: `${fotos.length} ${fotos.length === 1 ? 'Foto' : 'Fotos'} zu „${g.titel}"`
    })
    const erledigt = gesamt - fotos.length
    g =
      (await fotosHochladen(g.id, [fotos[0]], (a) => fortschritt(anteil + ((erledigt + a) / gesamt) * (1 - anteil)))) ?? g
    fotos.shift()
  }
  await ablage.loeschen(w.id)
  return g
}
