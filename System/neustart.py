# -*- coding: utf-8 -*-
"""Das Programm frisch starten (25.12.2026).

Startet eine exe von PyInstaller sich selbst, hält der Lader die neue für einen
Hilfsprozess: Sie bekommt den Entpackordner der alten, und der wird gelöscht, sobald
die alte endet. Gemessen an der veröffentlichten 1.4.7: Nach einem Selbst-Update
antwortete die Hauptseite nicht mehr, bis jemand das Programm von Hand neu startete.

Lädt nur, was Python eingebaut hat, keine eigene Bibliotheksdatei: Im Schadensfall
verschwindet der Entpackordner gerade (Wächter tests/test_neustart.py).
"""
import os
import sys

MARKE = "SYNCYOUTUBE_NEU_ENTPACKT"


def neu_starten(befehl, marke=False):
    """`befehl` als eigenständiges Programm starten und diesen Prozess sofort
    beenden (der Port wird frei). Kehrt nicht zurück; scheitert schon der Start,
    kommt OSError und das laufende Programm bleibt."""
    import subprocess
    umgebung = dict(os.environ, PYINSTALLER_RESET_ENVIRONMENT="1")
    if marke:
        umgebung[MARKE] = "1"
    # Popen statt os.execv: execv setzt unter Windows keine Anführungszeichen, ein
    # Pfad mit Leerzeichen käme zerteilt an.
    subprocess.Popen(befehl, close_fds=True, env=umgebung)
    os._exit(0)                                      # nichts darf den Neustart festhalten


def eigener_entpackordner():
    """Als Erstes in der exe: Läuft sie im Ordner ihrer Vorgängerin, einmal neu
    starten. Nötig für den Tausch von 1.4.7 oder älter; den macht noch deren Code.

    Erkennungszeichen: Der Ordner ist älter als die exe. Beim gewöhnlichen Start
    legt der Lader ihn erst nach dem Aufruf an. Die Marke begrenzt auf einen
    Versuch, falls die exe ein Datum in der Zukunft trägt."""
    if os.environ.pop(MARKE, None) or not getattr(sys, "frozen", False):
        return
    try:
        fremd = os.path.getctime(sys._MEIPASS) < os.path.getmtime(sys.executable)
    except (OSError, AttributeError):
        return
    if fremd:
        neu_starten([sys.executable] + sys.argv[1:], marke=True)
