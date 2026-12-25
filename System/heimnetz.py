# -*- coding: utf-8 -*-
"""Kommt das Handy durch die Windows-Firewall? (Entscheide 25.09.2026, gebaut 25.12.2026)

Zwei Teile:
  lage(ip, port)     liest ohne Adminrechte, ob eine Verbindung aus dem Heimnetz bei
                     diesem Programm ankommt (Netzprofil des Adapters und die Regeln).
  freigeben(port)    legt nach dem „Ja“ in der Admin-Abfrage von Windows genau EINE
                     Regel an: TCP, der eingestellte Port, nur Profil Privat, nur das
                     lokale Subnetz, nur das lauschende Programm.

Mit Adminrechten läuft nur ein eigener, kurzer Aufruf desselben Programms mit dem
Schalter `--heimnetz-freigeben PORT` (`nur_freigeben`); er legt die Regel an und endet.
Öffentliche Netze werden nie geöffnet, fremde Regeln nie geändert oder gelöscht.

Nur ctypes, COM-Helfer aus windows_kennung. Importiert nichts aus dem Programm.
Tests fassen die echte Firewall nie an (conftest `_keine_echte_firewall`).
"""
import ctypes
import os
import sys
import time

import windows_kennung as wk

SCHALTER = "--heimnetz-freigeben"
GRUPPE = "SyncYouTube"
DOMAENE, PRIVAT, OEFFENTLICH = 1, 2, 4               # NET_FW_PROFILE_TYPE2
_TCP, _JEDES = 6, 256                                # NET_FW_IP_PROTOCOL
_ABGELEHNT = 1223                                    # ERROR_CANCELLED: „Nein“ in der Admin-Abfrage


# ---------------------------------------------------------------- Bewertung (reine Logik)

def _port_passt(ports, port):
    """Nennt eine Port-Angabe der Firewall („*“, „80,443“, „8000-9000“) den Port?"""
    for teil in (ports or "*").split(","):
        von, _, bis = teil.strip().partition("-")
        if von == "*" or (von.isdigit() and int(von) <= port <= int(bis if bis.isdigit() else von)):
            return True
    return False


def _betrifft(regel, profil, prog, port):
    """Gilt die Regel für Verbindungen aus dem Heimnetz zu diesem Programm und Port?
    Regeln für Dienste und Store-Apps nennen kein Programm, meinen aber nicht uns.
    Eine Store-App verrät sich nur am Besitzer (gemessen: Paket und Programm leer)."""
    pfad = os.path.expandvars(regel["programm"] or "")
    ferne = (regel["ferne"] or "*").lower()
    return (bool(regel["profile"] & profil)
            and not regel["dienst"] and not regel["paket"] and (pfad or not regel["besitzer"])
            and regel["protokoll"] in (_TCP, _JEDES)
            and (regel["protokoll"] == _JEDES or _port_passt(regel["ports"], port))
            and (not pfad or os.path.normcase(os.path.normpath(pfad)) == os.path.normcase(os.path.normpath(prog)))
            and (ferne == "*" or "localsubnet" in ferne))


def bewerten(stand, profil, prog, port):
    """(Zustand, Name der Sperr-Regel): frei · gesperrt · sperrregel · alles_zu.
    Eine Sperr-Regel gewinnt bei Windows immer gegen jede Freigabe."""
    if not stand["an"]:
        return "frei", ""
    if stand["alles_zu"]:
        return "alles_zu", ""
    passend = [r for r in stand["regeln"] if _betrifft(r, profil, prog, port)]
    for r in passend:
        if not r["erlaubt"]:
            return "sperrregel", r["name"]
    if stand["offen"] or any(not r["gesichert"] for r in passend):
        return "frei", ""
    return "gesperrt", ""


def lage(ip, port):
    """{"zustand", "regel"}: wie `bewerten`, dazu oeffentlich · firmennetz ·
    unbekannt. Unklares heißt „unbekannt“, nie „gesperrt“: lieber kein Hinweis als
    ein falscher."""
    try:
        with wk._Apartment():
            profil = _netzprofil(ip)
            if not profil:
                return {"zustand": "unbekannt", "regel": ""}
            zustand, regel = bewerten(_firewall_lesen(profil), profil, programm(), port)
    except Exception:                                # noqa: BLE001 — eine Auskunft reißt nie die Seite
        return {"zustand": "unbekannt", "regel": ""}
    if zustand != "frei" and profil != PRIVAT:
        return {"zustand": "oeffentlich" if profil == OEFFENTLICH else "firmennetz", "regel": ""}
    return {"zustand": zustand, "regel": regel}


# ---------------------------------------------------------------- die eine Regel

def soll(prog, port, datum):
    return {"name": f"SyncYouTube Heimnetz (TCP {port})", "gruppe": GRUPPE,
            "beschreibung": f"Von SyncYouTube auf Knopfdruck angelegt am {datum}: Handy und Fernseher "
                            "im eigenen Netz erreichen das Programm. Nur privates Netz, nur lokales Subnetz.",
            "programm": prog, "protokoll": _TCP, "ports": str(port),
            "profile": PRIVAT, "ferne": "LocalSubnet"}


def freigeben(port):
    """Admin-Abfrage zeigen und auf das Ergebnis warten: ok · abgelehnt · fehler."""
    if getattr(sys, "frozen", False):
        datei, argumente = sys.executable, f"{SCHALTER} {port}"
    else:
        # Das lauschende Programm selbst (Basis-Python), nicht der Umleiter der venv:
        # Die Regel gilt dem Pfad, unter dem Windows den Server sieht.
        datei, argumente = programm(), f'"{os.path.abspath(__file__)}" {SCHALTER} {port}'
    try:
        code = _erhoeht_ausfuehren(datei, argumente)
    except OSError:
        return "fehler"
    return "abgelehnt" if code is None else "ok" if code == 0 else "fehler"


def nur_freigeben():
    """Steht der Schalter in den Argumenten: die Regel anlegen und enden, sonst nichts
    tun. Läuft mit Adminrechten, darum nimmt er nur eine Portnummer an und gibt nur
    das eigene Programm frei. Ende 0: angelegt · 1: gescheitert · 2: kein gültiger Port."""
    if SCHALTER not in sys.argv:
        return
    rest = sys.argv[sys.argv.index(SCHALTER) + 1:]
    if len(rest) != 1 or not rest[0].isdecimal() or not 0 < int(rest[0]) < 65536:
        raise SystemExit(2)
    try:
        with wk._Apartment():
            _regel_schreiben(soll(programm(), int(rest[0]), time.strftime("%d.%m.%Y")))
    except Exception:                                # noqa: BLE001 — der Aufrufer liest den Rückgabewert
        raise SystemExit(1) from None
    raise SystemExit(0)


# ---------------------------------------------------------------- Windows

def programm():
    """Pfad des Programms, das gerade lauscht, so wie die Firewall ihn sieht."""
    puffer = ctypes.create_unicode_buffer(32768)
    k32 = ctypes.WinDLL("kernel32")
    k32.GetModuleFileNameW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_ulong]
    k32.GetModuleFileNameW(None, puffer, len(puffer))
    return puffer.value


_P = ctypes.POINTER
_LONG, _BOOL = ctypes.c_long, ctypes.c_short         # BOOL steht hier für VARIANT_BOOL


class _VARIANT(ctypes.Structure):
    _fields_ = [("vt", ctypes.c_ushort), ("r1", ctypes.c_ushort), ("r2", ctypes.c_ushort),
                ("r3", ctypes.c_ushort), ("zeiger", ctypes.c_void_p), ("rest", ctypes.c_void_p)]


def _oleaut():
    d = ctypes.WinDLL("oleaut32")
    d.SysAllocString.argtypes, d.SysAllocString.restype = [ctypes.c_wchar_p], ctypes.c_void_p
    d.SysFreeString.argtypes, d.SysFreeString.restype = [ctypes.c_void_p], None
    d.VariantClear.argtypes = [ctypes.c_void_p]
    return d


def _erzeugen(clsid, iid):
    z = ctypes.c_void_p()
    wk._ole32().CoCreateInstance(ctypes.byref(wk._guid(clsid)), None, 1 | 4,     # im Prozess oder als Dienst
                                 ctypes.byref(wk._guid(iid)), ctypes.byref(z))
    return z


def _holen(obj, index, typ, *vorab):
    """Eigenschaft Nr. index lesen; `vorab` sind Eingaben (z. B. das Profil)."""
    wert = typ()
    wk._methode(obj, index, *[_LONG] * len(vorab), _P(typ))(*vorab, ctypes.byref(wert))
    return wert if typ is ctypes.c_void_p else wert.value


def _text(obj, index):
    z = _holen(obj, index, ctypes.c_void_p)
    if not z.value:
        return ""
    try:
        return ctypes.wstring_at(z.value)
    finally:
        _oleaut().SysFreeString(z)


def _text_setzen(obj, index, text):
    ole = _oleaut()
    b = ole.SysAllocString(text)
    try:
        wk._methode(obj, index, ctypes.c_void_p)(b)
    finally:
        ole.SysFreeString(b)


# vtable-Plätze nach netfw.h (0 bis 6: IDispatch). INetFwPolicy2: 8 FirewallEnabled ·
# 12 BlockAllInboundTraffic · 18 Rules · 23 DefaultInboundAction. INetFwRules: 8 Add ·
# 11 _NewEnum. INetFwRule: Lesen auf dem genannten Platz, Schreiben eins dahinter.
# INetFwRule3: 45 LocalAppPackageId · 47 LocalUserOwner · 55 SecureFlags.
_FWPOLICY2 = ("E2B3C97F-6AE1-41AC-817A-F6F92166D7DD", "98325047-C671-4174-8D81-DEFCD3F03186")
_FWRULE = ("2C5BC43E-3369-4C33-AB0C-BE9469677AF4", "AF230D27-BABA-4E42-ACED-F524F22CFCE2")
_IID_RULE3 = "B21563FF-D696-4222-AB46-4E89B73AB34A"
_IID_ENUMVARIANT = "00020404-0000-0000-C000-000000000046"
_NAME, _BESCHREIBUNG, _PROGRAMM, _DIENST, _PROTOKOLL, _PORTS, _FERNE = 7, 9, 11, 13, 15, 17, 23
_RICHTUNG, _AKTIV, _GRUPPE, _PROFILE, _AKTION = 27, 33, 35, 37, 41
_EINGEHEND = _ERLAUBEN = 1


def _regeln(policy):
    """Alle Regeln der Reihe nach als INetFwRule; jede gilt nur bis zur nächsten."""
    regeln = _holen(policy, 18, ctypes.c_void_p)
    roh = enum = None
    try:
        roh = _holen(regeln, 11, ctypes.c_void_p)
        enum = wk._abfragen(roh, _IID_ENUMVARIANT)
        weiter = wk._methode(enum, 3, ctypes.c_ulong, _P(_VARIANT), _P(ctypes.c_ulong))
        ole = _oleaut()
        while True:
            v, n = _VARIANT(), ctypes.c_ulong()
            weiter(1, ctypes.byref(v), ctypes.byref(n))
            if not n.value:
                return
            r = None
            try:
                r = wk._abfragen(ctypes.c_void_p(v.zeiger), _FWRULE[1])
                yield r
            finally:
                wk._freigeben(r)
                ole.VariantClear(ctypes.byref(v))
    finally:
        wk._freigeben(enum, roh, regeln)


def _firewall_lesen(profil):
    """Was für eingehende Verbindungen in diesem Profil gilt (nur lesend)."""
    policy = _erzeugen(*_FWPOLICY2)
    try:
        stand = {"an": bool(_holen(policy, 8, _BOOL, profil)),
                 "alles_zu": bool(_holen(policy, 12, _BOOL, profil)),
                 "offen": _holen(policy, 23, _LONG, profil) == _ERLAUBEN, "regeln": []}
        for r in _regeln(policy):
            if (_holen(r, _RICHTUNG, _LONG) != _EINGEHEND or not _holen(r, _AKTIV, _BOOL)
                    or not _holen(r, _PROFILE, _LONG) & profil):
                continue
            r3 = wk._abfragen(r, _IID_RULE3)
            try:
                paket, besitzer, gesichert = _text(r3, 45), _text(r3, 47), _holen(r3, 55, _LONG)
            finally:
                wk._freigeben(r3)
            stand["regeln"].append({
                "name": _text(r, _NAME), "erlaubt": _holen(r, _AKTION, _LONG) == _ERLAUBEN,
                "profile": _holen(r, _PROFILE, _LONG), "protokoll": _holen(r, _PROTOKOLL, _LONG),
                "ports": _text(r, _PORTS), "programm": _text(r, _PROGRAMM), "dienst": _text(r, _DIENST),
                "paket": paket, "besitzer": besitzer, "ferne": _text(r, _FERNE), "gesichert": gesichert})
        return stand
    finally:
        wk._freigeben(policy)


def _regel_fuellen(r, s):
    # Protokoll vor den Ports: Ports nimmt Windows nur bei TCP oder UDP an.
    for platz, wert in ((_NAME, s["name"]), (_BESCHREIBUNG, s["beschreibung"]), (_PROGRAMM, s["programm"]),
                        (_PROTOKOLL, s["protokoll"]), (_PORTS, s["ports"]), (_FERNE, s["ferne"]),
                        (_RICHTUNG, _EINGEHEND), (_GRUPPE, s["gruppe"]), (_PROFILE, s["profile"]),
                        (_AKTION, _ERLAUBEN)):
        if isinstance(wert, str):
            _text_setzen(r, platz + 1, wert)
        else:
            wk._methode(r, platz + 1, _LONG)(wert)
    wk._methode(r, _AKTIV + 1, _BOOL)(-1)             # VARIANT_TRUE


def _regel_schreiben(s):
    """Die Regel anlegen (braucht Adminrechte). Eine eigene Regel gleichen Namens wird
    weiterbenutzt, wenn sie demselben Programm gilt oder ihr Programm nicht mehr da
    ist; so sammelt sich nach einem Umzug nichts an."""
    policy = _erzeugen(*_FWPOLICY2)
    regeln = neu = None
    try:
        for r in _regeln(policy):
            if _text(r, _NAME) == s["name"] and _text(r, _GRUPPE) == s["gruppe"]:
                bisher = _text(r, _PROGRAMM)
                if os.path.normcase(bisher) == os.path.normcase(s["programm"]) or not os.path.isfile(bisher):
                    _regel_fuellen(r, s)
                    return
        neu = _erzeugen(*_FWRULE)
        _regel_fuellen(neu, s)
        regeln = _holen(policy, 18, ctypes.c_void_p)
        wk._methode(regeln, 8, ctypes.c_void_p)(neu)
    finally:
        wk._freigeben(neu, regeln, policy)


# Netzwerklisten-Verwaltung: INetworkListManager 9 GetNetworkConnections ·
# IEnumNetworkConnections 8 Next · INetworkConnection 7 GetNetwork, 12 GetAdapterId ·
# INetwork 18 GetCategory (0 öffentlich, 1 privat, 2 Domäne).
_NETZLISTE = ("DCB00C01-570F-4A9B-8D69-199FDBA5723B", "DCB00000-570F-4A9B-8D69-199FDBA5723B")


def _netzprofil(ip):
    """Firewall-Profil des Adapters, der diese Adresse trägt, oder None."""
    manager = _erzeugen(*_NETZLISTE)
    enum = None
    try:
        enum = _holen(manager, 9, ctypes.c_void_p)
        weiter = wk._methode(enum, 8, ctypes.c_ulong, _P(ctypes.c_void_p), _P(ctypes.c_ulong))
        while True:
            verbindung, n, netz = ctypes.c_void_p(), ctypes.c_ulong(), None
            weiter(1, ctypes.byref(verbindung), ctypes.byref(n))
            if not n.value:
                return None
            try:
                adapter = wk._GUID()
                wk._methode(verbindung, 12, _P(wk._GUID))(ctypes.byref(adapter))
                if ip in _adressen(adapter):
                    netz = _holen(verbindung, 7, ctypes.c_void_p)
                    return {0: OEFFENTLICH, 1: PRIVAT, 2: DOMAENE}.get(_holen(netz, 18, _LONG))
            finally:
                wk._freigeben(netz, verbindung)
    finally:
        wk._freigeben(enum, manager)


def _adressen(adapter):
    """IPv4-Adressen eines Adapters aus der Registry (ohne Adminrechte lesbar)."""
    import uuid
    import winreg
    pfad = (r"SYSTEM\CurrentControlSet\Services\Tcpip\Parameters\Interfaces"
            "\\{" + str(uuid.UUID(bytes_le=bytes(adapter))) + "}")
    adressen = set()
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, pfad) as k:
            for name in ("DhcpIPAddress", "IPAddress"):
                try:
                    wert = winreg.QueryValueEx(k, name)[0]
                except OSError:
                    continue
                adressen.update([wert] if isinstance(wert, str) else wert or [])
    except OSError:
        pass
    return adressen


class _SHELLEXECUTEINFO(ctypes.Structure):
    _fields_ = [("cbSize", ctypes.c_ulong), ("fMask", ctypes.c_ulong), ("hwnd", ctypes.c_void_p),
                ("lpVerb", ctypes.c_wchar_p), ("lpFile", ctypes.c_wchar_p), ("lpParameters", ctypes.c_wchar_p),
                ("lpDirectory", ctypes.c_wchar_p), ("nShow", ctypes.c_int), ("hInstApp", ctypes.c_void_p),
                ("lpIDList", ctypes.c_void_p), ("lpClass", ctypes.c_wchar_p), ("hkeyClass", ctypes.c_void_p),
                ("dwHotKey", ctypes.c_ulong), ("hIcon", ctypes.c_void_p), ("hProcess", ctypes.c_void_p)]


def _erhoeht_ausfuehren(datei, argumente, warten=60):
    """Programm mit Adminrechten starten und auf sein Ende warten. Rückgabewert des
    Programms, None bei „Nein“ in der Admin-Abfrage."""
    shell = ctypes.WinDLL("shell32", use_last_error=True)
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
    k32.GetExitCodeProcess.argtypes = [ctypes.c_void_p, _P(ctypes.c_ulong)]
    k32.CloseHandle.argtypes = [ctypes.c_void_p]
    info = _SHELLEXECUTEINFO(fMask=0x40 | 0x100,     # Prozess-Griff behalten, nicht nebenher
                             lpVerb="runas", lpFile=datei, lpParameters=argumente, nShow=0)
    info.cbSize = ctypes.sizeof(info)
    with wk._Apartment():
        if not shell.ShellExecuteExW(ctypes.byref(info)):
            fehler = ctypes.get_last_error()
            if fehler == _ABGELEHNT:
                return None
            raise ctypes.WinError(fehler)
    if not info.hProcess:
        raise OSError("kein Prozess")
    try:
        if k32.WaitForSingleObject(info.hProcess, warten * 1000):
            raise OSError("Zeit abgelaufen")
        code = ctypes.c_ulong()
        k32.GetExitCodeProcess(info.hProcess, ctypes.byref(code))
        return code.value
    finally:
        k32.CloseHandle(info.hProcess)


if __name__ == "__main__":
    nur_freigeben()
