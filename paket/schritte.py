"""Zurückdrehen von Einstellungen: welcher Schritt wann rückgängig gemacht oder wieder angewendet werden darf. Ohne Dateizugriffe.

Ein Schritt ist ein Zurückdrehen: {nr, benutzer, pfade, lage, wechsel: [...]}. Rückgängig und Wiederanwenden sind weitere Wechsel desselben
Schritts. Nummern steigen immer, Uhrzeiten spielen keine Rolle. Es zählen nur Schritte mit gemeinsamen Pfaden. Pfade im Home ohne Schrägstrich
vorn, die des Systems mit. Regeln: docs/zurueckdrehen.md, Abschnitt 4
"""
AN, WEG, VERFALLEN, REPARATUR = "angewendet", "rueckgaengig", "verfallen", "reparatur"


def betrifft(a, b):
    """Haben zwei Schritte gemeinsame Pfade? Auch wenn einer im anderen liegt. Das System gehört allen Benutzern"""
    return any((x + "/").startswith(y + "/") or (y + "/").startswith(x + "/")
               for x in a["pfade"] for y in b["pfade"] if x.startswith("/") == y.startswith("/") and (x.startswith("/") or a["benutzer"] == b["benutzer"]))


def finden(alle, nr):
    return next(s for s in alle if s["nr"] == nr)


def _andere(alle, s):
    return [x for x in alle if x["nr"] != s["nr"] and betrifft(x, s)]


def im_weg(alle, nr):
    """Was dem nächsten Wechsel dieses Schritts entgegensteht: der Schritt, der zuerst an der Reihe ist, None = nichts"""
    s = finden(alle, nr)
    andere = _andere(alle, s)
    kaputt = neu_moeglich(alle)
    if kaputt:
        return kaputt if kaputt is not s else None
    if s["lage"] == AN:
        spaeter = [x for x in andere if x["nr"] > nr and x["lage"] == AN]
        return max(spaeter, key=lambda x: x["nr"]) if spaeter else None
    if s["lage"] == WEG:
        frueher = [x for x in andere if x["nr"] < nr and x["lage"] == WEG]
        return min(frueher, key=lambda x: x["nr"]) if frueher else None
    return None


def richtung(alle, nr):
    """Was mit dem Schritt gerade geht: "zurueck" (rückgängig machen), "vor" (wieder anwenden) oder "" (höchstens herausholen)"""
    s = finden(alle, nr)
    if s.get("geloescht") or s["lage"] not in (AN, WEG) or im_weg(alle, nr):
        return ""
    return "zurueck" if s["lage"] == AN else "vor"


def neu_moeglich(alle):
    """None oder der Schritt, der zuerst repariert werden muss. Eine offene Reparatur sperrt alles, auch an ganz anderen Einstellungen: So gibt es nie
    zwei zugleich, und keine kann die andere verdrängen"""
    return next((x for x in alle if x["lage"] == REPARATUR), None)


def quelle(alle, nr):
    """Der Wechsel, dessen geschützte Kopie beim nächsten Wechsel gilt: immer der letzte. Ein früherer kennt spätere Änderungen des Benutzers nicht"""
    return finden(alle, nr)["wechsel"][-1]


def _verfallen(alle, ab):
    """Alle rückgängig gemachten Schritte, die auf ab aufbauen oder dieselben Pfade betreffen, und was wiederum auf ihnen aufbaut"""
    faellt = [ab]
    for x in sorted(alle, key=lambda x: x["nr"]):
        if x["nr"] != ab["nr"] and x["lage"] == WEG and any(betrifft(x, y) for y in faellt):
            x["lage"] = VERFALLEN
            faellt.append(x)


def _kopie(alle):
    return [{**s, "wechsel": list(s["wechsel"])} for s in alle]


def neu(alle, s, wechsel):
    """Nach einem gelungenen neuen Zurückdrehen. Alle Funktionen geben eine neue Liste zurück und lassen die alte, wie sie ist"""
    alle = _kopie(alle)
    s = {**s, "lage": AN, "wechsel": [wechsel]}
    _verfallen(alle, s)
    return [*alle, s]


def gewechselt(alle, nr, wechsel):
    """Nach einem gelungenen Rückgängigmachen oder Wiederanwenden"""
    alle = _kopie(alle)
    s = finden(alle, nr)
    s["lage"] = WEG if s["lage"] == AN else AN
    s["wechsel"].append(wechsel)
    return alle


def reparatur(alle, nr):
    alle = _kopie(alle)
    s = finden(alle, nr)
    s["vorher"], s["lage"] = s["lage"], REPARATUR
    return alle


def repariert(alle, nr, wechsel=None):
    """Ohne wechsel: vollständig zurückgenommen, als hätte es den Versuch nicht gegeben. Sonst ist er doch noch gelungen"""
    alle = _kopie(alle)
    s = finden(alle, nr)
    s["lage"] = s.pop("vorher")
    return gewechselt(alle, nr, wechsel) if wechsel else alle


def folgen(alle, nr):
    """Welche Schritte durch das Löschen dieses Schritts nur noch herauszuholen wären"""
    s, danach = finden(alle, nr), geloescht(alle, nr)
    if s["lage"] == AN:      # frühere kommen an ihm nicht mehr vorbei
        weg = [x for x in _andere(alle, s) if x["nr"] < nr and x["lage"] == AN]
    else:
        weg = [x for x in alle if x["lage"] != finden(danach, x["nr"])["lage"]] if any(x["nr"] == nr for x in danach) else []
    return [x for x in weg if not x.get("geloescht")]


def geloescht(alle, nr):
    """Die Daten sind weg, die Lage bleibt als Vermerk, solange andere Schritte davon abhängen (siehe aufraeumen)"""
    alle = _kopie(alle)
    s = finden(alle, nr)
    s["geloescht"] = True
    if s["lage"] == WEG:
        _verfallen(alle, s)
        s["lage"] = VERFALLEN
    return alle


def aufraeumen(alle):
    """Vermerke gelöschter Schritte, die niemanden mehr sperren, kommen weg"""
    return [s for s in alle if not s.get("geloescht") or s["lage"] == AN and any(x["nr"] < s["nr"] and not x.get("geloescht") for x in _andere(alle, s))]
