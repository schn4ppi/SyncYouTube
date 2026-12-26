# Browser-Erweiterung — Änderungsliste

> Diese Liste wird je Version auch als AMO-Versionsnotiz hinterlegt
> (`amo_sign.py` liest den obersten passenden Eintrag beim Einreichen).

## 1.3.0
- **SyncYouTube aus Firefox starten:** Läuft das Programm nicht, heißt der Knopf im
  kleinen Fenster „SyncYouTube starten". Er startet es im Hintergrund und öffnet
  danach die Warteschlange.
- Ein Klick auf ⬇ (oder der Rechtsklick) startet das Programm jetzt ebenfalls und
  lädt gleich, statt nur vorzumerken. Klappt der Start nicht, bleibt der Klick wie
  bisher vorgemerkt.
- Dafür fragt Firefox beim Update einmal nach einer neuen Berechtigung („Nachrichten
  mit anderen Programmen austauschen"). Die Erweiterung kann damit genau ein
  Programm starten, SyncYouTube, und nichts anderes.
- Voraussetzung: eine SyncYouTube-Fassung, die sich bei Firefox anmeldet (nach
  1.4.8), einmal von Hand gestartet. Nur Firefox; Chrome und Edge merken weiter vor.

## 1.2.1
- Heißt jetzt wie die App: **SyncYouTube** (vorher „YouTube → Downloader").
  Meldungen nennen nicht mehr die alte Startdatei „YouTube-Downloader.bat",
  sondern bitten, SyncYouTube zu starten.
- Braucht Firefox 140 oder neuer. Erst ab dieser Fassung kennt Firefox die
  Datenschutz-Angabe der Erweiterung („sammelt nichts"); ältere warnten beim
  Laden. SyncYouTube selbst läuft ohnehin nur unter Windows 10 und neuer.
- Aufgeräumt: die Erkennung der Video-Kennung steht nur noch an einer Stelle.

## 1.2.0
- Offline-Warteschlange: Läuft der Downloader gerade nicht, geht ein Klick
  nicht mehr verloren — das Add-on merkt ihn sich dauerhaft (übersteht auch
  einen Firefox-Neustart) und reiht alles automatisch ein, sobald die App
  wieder läuft. Die App zeigt dann kurz „x vorgemerkte Downloads werden
  geholt". Vorgemerkte Videos zeigen ein gelbes „…"; ein Klick darauf
  entfernt die Vormerkung (blitzt rot mit ✗). Auch ganze Playlists/Mixe
  samt Von-bis lassen sich vormerken. Der ⬇-Knopf erscheint dafür jetzt
  auch, wenn die App aus ist.

## 1.1.2
- Der Playlist-Pfeil wird grün mit Haken ✓, wenn die Playlist schon komplett
  eingereiht wurde — wie beim einzelnen Video. Der Klick verweigert aber
  nicht: er öffnet den Von-bis-Dialog mit dem Hinweis „schon eingereiht,
  Bekanntes wird übersprungen" — so bleibt gezieltes Nachladen (z. B. 51–100)
  möglich. Mixe sind endlos und bekommen nie einen Haken.

## 1.1.1
- Playlists und Mixe lassen sich jetzt direkt von YouTube laden: der ⬇-Pfeil
  (mit gestricheltem Ring) erscheint an Playlist-Karten und am Kopf der
  Playlist-Leiste. Ein Klick fragt „Von–Bis"; bei einem Mix (endlos) werden
  ohne Angabe 50 geladen. Eigener kleiner Dialog — kein Browser-Fenster, das
  sich unterbinden lässt.
- Das Popup zeigt unten die aktive Version und prüft über die App, ob es ein
  Update gibt — mit 1-Klick-Installation (öffnet die signierte Datei, Firefox
  fragt selbst).
- Der grüne Haken flackert nicht mehr kurz zum Download-Pfeil, wenn man den
  Knopf verlässt oder wieder betritt: der Schon-in-der-Bibliothek-Zustand wird
  je Video lokal gemerkt und sofort gesetzt statt jedes Mal neu erfragt.

## 1.1.0
- Der ⬇-Knopf springt in Playlist-Zeilen nicht mehr: je nachdem, ob die Maus
  auf dem Text oder dem Vorschaubild stand, war der Anker ein anderes Element.
  Jetzt ankert der Knopf immer am Vorschaubild — eine Zeile, eine Position.
- Schon geladene Titel sind auf einen Blick erkennbar: der Knopf ist GRÜN mit
  Haken ✓, bevor man klickt (vorher Gold mit Pfeil). Ein Klick darauf blitzt
  rot mit ✗ („hast du schon") und lädt nicht doppelt; bewusstes Nachladen in
  anderem Format weiter über das Rechtsklick-Menü.

## 1.0.9
- Der Knopf springt nicht mehr in die linke obere Bildschirmecke, wenn ein
  Video zu Ende ist. Ursache: Sobald YouTube am Ende den Abspann einblendet
  oder den Player umbaut, hat das Video-Element kurzzeitig keine Maße mehr —
  die Positionsabfrage liefert dann lauter Nullen, und der Knopf wurde an den
  Bildschirmrand geklemmt statt versteckt. Jetzt gilt: ohne brauchbaren Anker
  erscheint der Knopf gar nicht. Außerdem wird er am VIDEO geklemmt statt am
  Bildschirm — er kann dadurch nie mehr neben dem Bild landen.

## 1.0.8
- Eigenes Symbol: die Erweiterung trägt jetzt dasselbe Emblem wie der
  YouTube-Downloader selbst (Logo). Die S-Rille ist echt
  ausgeschnitten und nimmt darum die Farbe der Firefox-Leiste an — hell
  wie dunkel.

## 1.0.7
- Schon in der Bibliothek: Knopf ist jetzt GELB; Klick darauf blitzt kurz rot
  („hast du schon") und lädt nicht doppelt — anderes Format per Rechtsklick.
- Der ⬇-Knopf verschwindet sofort, wenn die Maus das Video verlässt.
- Firefox-Systemmeldungen sind komplett abschaltbar und standardmäßig AUS
  (der Knopf zeigt ✓/✗ direkt am Video); einschaltbar im Popup.
- Beschreibung verweist auf die Änderungsliste bei den GitHub-Releases.

## 1.0.6
- Der ⬇-Knopf wird grün, wenn das Video schon in der Bibliothek liegt
  (Abfrage an die lokale App, 60-s-Zwischenspeicher).

## 1.0.5
- Hover-Knopf im Popup abschaltbar (Rechtsklick bleibt immer).
- Auf der Videoseite sitzt der Knopf am echten Bild statt an der Letterbox.
- Popup-Fehler behoben, durch den Status und Öffnen-Knopf hängen konnten.

## 1.0.4
- Selbst-Update eingeführt: Firefox holt neue Versionen automatisch über
  die GitHub-Releases (update_url + updates.json).

## 1.0.3
- Hover-Knopf erscheint nur noch, wenn die App wirklich läuft.
- Knopf oben links statt oben rechts — verdeckt keine YouTube-Knöpfe mehr;
  nur echte Vorschaubilder, keine Titel-Links.

## 1.0.1 / 1.0.2
- Frühe Fassungen: Rechtsklick-Menü mit Qualitätswahl + ⬇-Hover-Knopf,
  Verbindungsstatus im Popup.
