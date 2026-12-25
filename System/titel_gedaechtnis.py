# -*- coding: utf-8 -*-
"""Erinnerung an gelöschte und entfernte Titel (JN58, 25.12.2026).

Vorgabe 29.09.2026: „Aus Playlist entfernen löscht keinen Titel von der Platte,
endgültiges Löschen ist ok, in beidem bauen. Doch in der Historie soll erkennbar
sein, dass wir diese Datei mal hatten.“ Und: Gelöschtes taucht nicht wieder auf.

Zwei Gründe, zwei Bedeutungen (dieselben wie in SyncFindus):
  GELOESCHT  die Datei ging in den Papierkorb. „Neues entdecken“ schlägt den
             Titel nicht mehr vor. Ein Download von Hand bleibt immer möglich.
  PLAYLIST   nur aus einer Playlist genommen, die Datei bleibt: ein Eintrag im
             Verlauf, keine Sperre.

Hier steht nur Logik auf der Liste; laden, speichern und sperren tut
`youtube_app` (`_entfernt`, Datei `entfernte_titel.json`).
"""
import links

GELOESCHT = "geloescht"
PLAYLIST = "playlist"


def lesbar(roh):
    """Die geladene Datei als Liste brauchbarer Einträge; Fremdes fällt weg."""
    if not isinstance(roh, list):
        return []
    return [z for z in roh if isinstance(z, dict) and z.get("id")]


def eintrag(key, e, grund, jetzt, playlist=""):
    """Was vom Titel `key` (Bibliotheks-Eintrag `e`) in Erinnerung bleibt."""
    return {"id": key.split("|", 1)[0], "titel": e.get("titel") or e.get("name") or "",
            "kanal": e.get("kuenstler") or e.get("uploader") or "",
            "datei": e.get("name") or "", "qualitaet": e.get("qualitaet") or "",
            "groesse": e.get("groesse") or 0, "grund": grund, "playlist": playlist, "ts": jetzt}


def merken(liste, neu):
    """`neu` aufnehmen: je Titel, Grund und Playlist genau eine Zeile, die jüngste."""
    def wer(z):
        return z.get("id"), z.get("grund"), z.get("playlist") or ""
    return [z for z in lesbar(liste) if wer(z) != wer(neu)] + [neu]


def gesperrt(liste):
    """YouTube-Ids, die „Neues entdecken“ nicht wieder vorschlägt."""
    return {z["id"] for z in lesbar(liste)
            if z.get("grund") == GELOESCHT and links._plausible_id(z["id"])}


def verlauf(liste, vorhanden):
    """Die Zeilen fürs Fenster, neueste zuerst. `da`: der Titel liegt (wieder) in
    der Bibliothek; `holbar`: er fehlt und hat eine YouTube-Adresse."""
    zeilen = []
    for z in sorted(lesbar(liste), key=lambda z: z.get("ts") or 0, reverse=True):
        da = z["id"] in vorhanden
        zeilen.append({**z, "da": da, "holbar": not da and links._plausible_id(z["id"])})
    return zeilen
