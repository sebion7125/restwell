#!/usr/bin/env python3
"""Reihenfolge beim Zurückdrehen: alle Abfolgen bis zu einer festen Länge, mit Änderungen des Benutzers dazwischen, gelöschten und gescheiterten Schritten."""
import os
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "paket"))
import schritte as r  # noqa: E402

TIEFE = 6
AUSWAHL = (("f", "t"), ("f",), ("t",))
zahl = 0


def gleich(was, ist, soll):
    if ist != soll:
        sys.exit(f"{was}:\n{ist}\nstatt\n{soll}")


def wechsel(aktiv, s, davor, ziel, uhr):
    """aktiv: {Pfad: (Zustand, Änderung des Benutzers)}. Jeder Wechsel hebt auf, was gerade gilt, und setzt das Ziel ein. Danach ändert der Benutzer alles"""
    return {**aktiv, **{p: (z[0], uhr) for p, z in ziel.items()}}, {"nr": uhr, "sicher": {p: aktiv[p] for p in s}}


def geht(aktiv, alle, uhr, folge):
    global zahl
    zahl += 1
    for s in alle:
        if r.richtung(alle, s["nr"]):
            q = r.quelle(alle, s["nr"])["sicher"]
            # Der Zustand, zu dem es gleich geht, passt lückenlos an den heutigen: Dazwischen hat an diesen Pfaden niemand sonst etwas verschoben
            for p in s["pfade"]:
                erwartet = s["nach"][p] if s["lage"] == r.AN else s["vor"][p]
                gleich(f"{folge}: Schritt {s['nr']} trifft auf fremden Zustand bei {p}", aktiv[p][0], erwartet)
                gleich(f"{folge}: Schritt {s['nr']} führt woandershin bei {p}", q[p][0], s["vor"][p] if s["lage"] == r.AN else s["nach"][p])
            gleich("nie an einer Reparatur vorbei, auch nicht an anderen Einstellungen", [x for x in alle if x["lage"] == r.REPARATUR], [])
        if s.get("geloescht"):
            gleich("Gelöschtes geht nie wieder", r.richtung(alle, s["nr"]), "")
    if len(folge) == TIEFE:
        return
    for s in alle:
        if r.richtung(alle, s["nr"]):
            a, w = wechsel(aktiv, s["pfade"], None, r.quelle(alle, s["nr"])["sicher"], uhr)
            geht(a, r.gewechselt(alle, s["nr"], w), uhr + 1, [*folge, f"wechsel {s['nr']}"])
            if len(folge) < TIEFE - 1:      # hängt fest, wird später zurückgenommen oder gelingt doch noch
                geht(aktiv, r.reparatur(alle, s["nr"]), uhr + 1, [*folge, f"kaputt {s['nr']}"])
        if s["lage"] == r.REPARATUR:
            gleich("zurückgenommen ist wie nie geschehen", {k: v for k, v in r.finden(r.repariert(alle, s["nr"]), s["nr"]).items()}, {k: v for k, v in s.items() if k != "vorher"} | {"lage": s["vorher"]})
            geht(aktiv, r.repariert(alle, s["nr"]), uhr + 1, [*folge, f"repariert {s['nr']}"])
        elif not s.get("geloescht"):
            vorher = {x["nr"] for x in alle if not x.get("geloescht") and x["nr"] != s["nr"] and x["lage"] in (r.AN, r.WEG)}
            danach = r.geloescht(alle, s["nr"])
            genannt = {x["nr"] for x in r.folgen(alle, s["nr"])}
            gleich("Aufräumen ändert nichts daran, was geht", {x["nr"]: r.richtung(r.aufraeumen(danach), x["nr"]) for x in r.aufraeumen(danach)},
                   {x["nr"]: r.richtung(danach, x["nr"]) for x in r.aufraeumen(danach)})
            gleich("Vor dem Löschen wird genannt, was dadurch verfällt", {n for n in vorher if r.finden(danach, n)["lage"] == r.VERFALLEN} <= genannt, True)
            geht(aktiv, r.aufraeumen(danach), uhr + 1, [*folge, f"löschen {s['nr']}"])
    for pfade in AUSWAHL:
        if r.neu_moeglich(alle):
            continue
        ziel = {p: (f"{p}{uhr}", 0) for p in pfade}
        a, w = wechsel(aktiv, pfade, None, ziel, uhr)
        s = {"nr": uhr, "benutzer": "x", "pfade": list(pfade), "vor": {p: aktiv[p][0] for p in pfade}, "nach": {p: ziel[p][0] for p in pfade}}
        geht(a, r.neu(alle, s, w), uhr + 1, [*folge, f"neu {','.join(pfade)}"])


geht({"f": ("f0", 0), "t": ("t0", 0)}, [], 1, [])


# Einzelfälle zum Nachlesen
def schritt(nr, *pfade, benutzer="x"):
    return {"nr": nr, "benutzer": benutzer, "pfade": list(pfade)}


def lagen(alle):
    return {s["nr"]: (s["lage"], r.richtung(alle, s["nr"])) for s in alle}


# A, zurückgedreht B, geändert B1, rückgängig A, geändert A1, wieder angewendet B1, noch einmal rückgängig: A1, nicht A
a = r.neu([], schritt(1, "f"), {"sicher": "A"})
a = r.gewechselt(a, 1, {"sicher": "B1"})
gleich("Wieder anwenden führt zu den eigenen Änderungen", r.quelle(a, 1)["sicher"], "B1")
a = r.gewechselt(a, 1, {"sicher": "A1"})
gleich("Erneut rückgängig ebenso", (r.quelle(a, 1)["sicher"], r.richtung(a, 1)), ("A1", "zurueck"))
# Beispiel aus dem Konzept: 1 Firefox und Thunderbird, 2 Firefox, 3 Thunderbird
a = r.neu(r.neu(r.neu([], schritt(1, "f", "t"), {}), schritt(2, "f"), {}), schritt(3, "t"), {})
gleich("Wechsel 3", lagen(a), {1: (r.AN, ""), 2: (r.AN, "zurueck"), 3: (r.AN, "zurueck")})
gleich("Löschen von 2 sperrt 1", [x["nr"] for x in r.folgen(a, 2)], [1])
a = r.gewechselt(r.gewechselt(a, 2, {}), 3, {})
gleich("Wechsel 5", lagen(a), {1: (r.AN, "zurueck"), 2: (r.WEG, "vor"), 3: (r.WEG, "vor")})
b = r.gewechselt(a, 1, {})
gleich("Wechsel 6", lagen(b), {1: (r.WEG, "vor"), 2: (r.WEG, ""), 3: (r.WEG, "")})
gleich("Löschen von 1 lässt 2 und 3 verfallen", [x["nr"] for x in r.folgen(b, 1)][-2:], [2, 3])
gleich("Wechsel 8", lagen(r.neu(a, schritt(8, "f"), {})), {1: (r.AN, ""), 2: (r.VERFALLEN, ""), 3: (r.WEG, "vor"), 8: (r.AN, "zurueck")})
# Verfallen geht weiter: 5 betrifft nur t, sein Vorgänger 4 aber auch f
a = r.neu(r.neu([], schritt(4, "f", "t"), {}), schritt(5, "t"), {})
a = r.neu(r.gewechselt(r.gewechselt(a, 5, {}), 4, {}), schritt(6, "f"), {})
gleich("Verfallen über einen gemeinsamen Vorgänger", lagen(a), {4: (r.VERFALLEN, ""), 5: (r.VERFALLEN, ""), 6: (r.AN, "zurueck")})
for x, y, soll in ((schritt(1, ".config/a"), schritt(2, ".config/ab"), False), (schritt(1, ".config/a"), schritt(2, ".config/a/b"), True), (schritt(1, "f"), schritt(2, "f", benutzer="y"), False),
                   (schritt(1, "/etc/cups"), schritt(2, "/etc/cups", benutzer="y"), True), (schritt(1, "etc/cups"), schritt(2, "/etc/cups"), False)):
    gleich(f"Gemeinsame Pfade {x['pfade']} {y['pfade']}", (r.betrifft(x, y), r.betrifft(y, x)), (soll, soll))
print(f"alles in Ordnung, {zahl} Abfolgen")
