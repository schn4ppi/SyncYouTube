# -*- coding: utf-8 -*-
"""Eine Audio-Prüfung in der Oberfläche (Entscheid 27.10.2026, Frage 8 der Gesamtprüfung).

„Ist das ein Tontitel?“ stand an neun Stellen in drei Fassungen. Wer nur auf die
Kategorie sah, hielt ein Video, von dem bloß noch die MP3 da ist, für ein Video:
die Liste zeigte 🎥, überblendet wurde nicht, der Player spielte aber Ton. Jetzt
fragt jede Stelle `istAudioTitel`, und die urteilt wie bisher der Player: zuerst
die Datei, die der Server wirklich ausliefert, nur ohne diese Angabe Kategorie
und Tonspur.
"""
import glob
import os
import re
import sys

MODUL_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TEST_DIR = os.path.dirname(os.path.abspath(__file__))
for _pfad in (MODUL_DIR, TEST_DIR):
    if _pfad not in sys.path:
        sys.path.insert(0, _pfad)

from test_medientasten_verhalten import _js_funktion, _lauf, _pc  # noqa: E402

NUR_TON_DA = "{id:'a',vorhanden:true,kategorie:'Video',vcodec:'h264',acodec:'aac',dateiart:'audio'}"
VIDEO_TROTZ_MP3 = "{id:'b',vorhanden:true,kategorie:'MP3',acodec:'mp3',dateiart:'video'}"


def test_die_ausgelieferte_datei_entscheidet(tmp_path):
    (e,) = _lauf(tmp_path, _js_funktion(_pc(), "istAudioTitel"), f"""
console.log(JSON.stringify({{e:[
  {NUR_TON_DA}, {VIDEO_TROTZ_MP3},
  {{kategorie:'MP3',dateiart:''}}, {{kategorie:'Video',acodec:'opus'}},
  {{kategorie:'Video',vcodec:'vp9',acodec:'opus'}}, {{kategorie:'Video'}}, null, undefined
].map(istAudioTitel)}}));""")
    assert e["e"] == [True, False, True, True, False, False, False, False]


def test_symbol_und_ueberblenden_folgen_der_datei(tmp_path):
    q = _pc()
    (e,) = _lauf(tmp_path, *(_js_funktion(q, f) for f in ("istAudioTitel", "katIcon", "xfIstAudio", "libFind")), f"""
globalThis.libdaten=[{NUR_TON_DA},{VIDEO_TROTZ_MP3}];
console.log(JSON.stringify({{e:[libdaten.map(katIcon), xfIstAudio('a'), xfIstAudio('b'), xfIstAudio('fehlt')]}}));""")
    assert e["e"] == [["🎵", "🎥"], True, False, False]


def test_intelligente_liste_und_abspielart_folgen_der_datei(tmp_path):
    q = _pc()
    (e,) = _lauf(tmp_path, *(_js_funktion(q, f) for f in ("istAudioTitel", "smartBerechnen", "artPasst", "musikBekannt")), f"""
globalThis.libdaten=[{NUR_TON_DA},{VIDEO_TROTZ_MP3}]; globalThis.playArt='mp3';
console.log(JSON.stringify({{e:[smartBerechnen({{kat:'MP3'}}), smartBerechnen({{kat:'Video'}}), libdaten.map(artPasst)]}}));""")
    assert e["e"] == [["a"], ["b"], [True, False]]


# Wächter: Woran man eine eigene Prüfung erkennt, ohne auf Namen zu achten.
_EIGENE = re.compile(r"\.dateiart\b|!\s*\w+\.vcodec\s*&&\s*\w+\.acodec")


def eigene_pruefungen(text):
    """Zeilen, die selbst urteilen, statt `istAudioTitel` zu fragen."""
    return [z.strip() for z in text.splitlines()
            if _EIGENE.search(z) and not z.lstrip().startswith("function istAudioTitel(")]


def test_nur_eine_stelle_urteilt():
    dateien = sorted(glob.glob(os.path.join(MODUL_DIR, "pc_oberflaeche", "skript", "*.js")))
    assert len(dateien) > 10
    texte = {os.path.basename(d): open(d, encoding="utf-8").read() for d in dateien}
    assert sum(t.count("function istAudioTitel(") for t in texte.values()) == 1
    funde = {name: z for name, t in texte.items() if (z := eigene_pruefungen(t))}
    assert funde == {}, funde


def test_gegenprobe_eigene_pruefung_wird_gefunden():
    assert len(eigene_pruefungen("const a=x.dateiart==='audio';\nif(!x.vcodec&&x.acodec)f();\n"
                                 "if(x.vcodec)p.push(x.vcodec);\nif(istAudioTitel(x))f();")) == 2
