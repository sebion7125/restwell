#!/usr/bin/env python3
"""Liest die JSON-Ausgabe von "restic backup", schreibt den Fortschritt in eine Datei für
die Oberfläche und gibt am Ende dieselben Angaben aus wie restic sonst auch.

Für die Cloud reicht das nicht: restic zählt in jeder Etappe von vorn und hält schon für erledigt,
was es nur gelesen hat. Dort wird deshalb zusätzlich gemessen (nur lesend, unter /proc):
  hochgeladen   was ssh oder rclone unterhalb von restic geschrieben hat (gepackt, mit etwas Overhead)
  Vorrat        was restic gepackt, aber noch nicht hochgeladen hat (Reste der temporären Pakete)
  gelesen       Leseposition der offenen Dateien
Der Stand der Auswahl ist daraus geschätzt, sicher ist nur der vom Beginn der Etappe.
Geht das Messen nicht, bleibt eine einfachere Anzeige. Fällt alles aus, läuft die Sicherung weiter."""
import json
import os
import select
import stat
import sys
import time
from collections import deque

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
try:
    from sprache import txt     # noqa: E402
except Exception:               # ohne Übersetzung geht es auf Deutsch weiter
    def txt(text):
        return text


MIB = 2**20
FENSTER, MINDESTENS = 900, 600      # Sekunden: Glättung des Tempos, vorher "wird ermittelt"
STILL = 60                          # so lange ohne Upload gilt noch als normal
VORAUS = 200 * MIB                  # so weit liest restic höchstens voraus (ohne Messung)


def gb(n):
    for e in ("B", "KiB", "MiB", "GiB"):
        if n < 1024:
            return f"{n:.0f} {e}" if e == "B" else f"{n:.1f} {e}"
        n /= 1024
    return f"{n:.3f} TiB"


def dauer(sek):
    m = int(sek // 60)
    return f"{m // 60}:{m % 60:02d} h" if m >= 60 else f"{max(m, 1)} min"


def zahl(name):
    try:
        return float(os.environ.get(name) or 0)
    except ValueError:
        return 0.0


def rest_mit_plan(menge, tempo, limit, plan, jetzt=None):
    """Restzeit in Sekunden, wenn sich das Tempolimit je nach Uhrzeit ändert.
    menge in Bytes (gepackt), tempo gemessen in Bytes/s beim jetzigen limit (KiB/s, 0 = keins),
    plan = "LIMIT ANDERES VON BIS". Gibt (Sekunden, Uhrzeit des nächsten Wechsels) zurück, ohne Plan (…, "")."""
    teile = plan.split()
    if len(teile) != 4 or tempo <= 0:
        return menge / tempo, ""
    eins, zwei = int(teile[0]), int(teile[1])
    von, bis = (int(x[:2]) * 60 + int(x[3:]) for x in teile[2:])
    if eins == zwei or von == bis:
        return menge / tempo, ""

    def bei(anderes):
        """Bremst jetzt das Limit, ändert sich das Tempo mit ihm. Bremst die Leitung, hilft ein höheres nichts."""
        if anderes == limit:
            return tempo
        if not anderes:                 # wie schnell es ohne Limit geht, ist unbekannt: vorsichtig rechnen
            return tempo
        return tempo * anderes / limit if limit and tempo >= 0.6 * limit * 1024 else min(tempo, anderes * 1024)
    t = time.localtime(jetzt)
    minute, sek, erster = t.tm_hour * 60 + t.tm_min + t.tm_sec / 60, 0.0, ""
    fenster = {True: bei(zwei) * ((bis - von) % 1440) * 60, False: bei(eins) * ((von - bis) % 1440) * 60}
    for _ in range(3):                  # höchstens: Rest dieses Fensters, das andere, dann ganze Tage
        drin = (minute - von) % 1440 < (bis - von) % 1440
        ende = bis if drin else von
        dauert = ((ende - minute) % 1440 or 1440) * 60
        v = bei(zwei if drin else eins)
        if menge <= v * dauert:
            return sek + menge / v, erster
        menge, sek, minute = menge - v * dauert, sek + dauert, ende
        erster = erster or f"{ende // 60:02d}:{ende % 60:02d}"
        tage = menge // sum(fenster.values())
        menge, sek = menge - tage * sum(fenster.values()), sek + tage * 86400
    return sek + menge / tempo, erster


class Messung:
    """Zähler von restic und seinem ssh (oder rclone). zugriff: None = noch nichts gefunden, False = geht nicht."""

    def __init__(self, dienst):
        self.dienst, self.restic, self.ssh = dienst, None, None
        self.zugriff, self.gesucht, self.erster = None, 0.0, None
        self.zaehler, self.hoch = None, 0           # letzter Stand von wchar, seit Beginn hochgeladen
        self.pakete, self.dateien, self.gelesen = {}, {}, 0
        self.vorrat, self.wartend = 0, 0
        self.neu = None                             # Pfade, die in dieser Etappe dazukommen

    @staticmethod
    def _stat(pid):
        with open(f"/proc/{pid}/stat", encoding="utf-8", errors="replace") as f:
            s = f.read()
        return s[s.index("(") + 1:s.rindex(")")], int(s[s.rindex(")") + 2:].split()[1])

    def _suchen(self):
        """restic unterhalb des Dienstes (nicht das einer anderen Sicherung) und dessen ssh oder rclone"""
        alle = {}
        for p in os.listdir("/proc"):
            if p.isdigit():
                try:
                    alle[int(p)] = self._stat(p)
                except (OSError, ValueError):
                    pass
        self.restic = self.ssh = None
        for p, (name, ober) in alle.items():
            if name != "restic":
                continue
            while ober in alle and ober != self.dienst:
                ober = alle[ober][1]
            if ober == self.dienst:
                self.restic = p
                self.ssh = next((q for q, (n, o) in alle.items() if o == p and n in ("ssh", "rclone")), None)

    def etappe(self):
        """Pfadliste der Etappe aus der Befehlszeile von restic (die ist immer lesbar)"""
        with open(f"/proc/{self.restic}/cmdline", "rb") as f:
            a = [os.fsdecode(x) for x in f.read().split(b"\0")]
        return a[a.index("--files-from-raw") + 1] if "--files-from-raw" in a else None

    def lesen(self):
        jetzt = time.monotonic()
        if self.ssh is None or not os.path.exists(f"/proc/{self.ssh}"):
            if jetzt - self.gesucht < 2:
                return
            self.gesucht = jetzt
            self._suchen()
            self.zaehler = None
            if self.restic and self.erster is None:
                self.erster = jetzt
        # Läuft restic schon eine Weile ohne Messwert (etwa S3, da lädt restic selbst hoch), dann geht es hier nicht
        if self.zugriff is None and self.erster and jetzt - self.erster > 20:
            self.zugriff = False
        if not self.ssh:
            return
        try:
            self._dateien()
            with open(f"/proc/{self.ssh}/io", encoding="ascii") as f:
                n = int(next(z for z in f if z.startswith("wchar")).split()[1])
        except PermissionError:
            self.zugriff = False
            return
        except (FileNotFoundError, ProcessLookupError, StopIteration):      # gerade beendet
            return
        self.zugriff = True
        # Vor dem ersten Paket holt restic nur sein Verzeichnis ab, das zählt nicht als Upload
        if self.zaehler is not None and self.pakete:
            self.hoch += max(0, n - self.zaehler)
        self.zaehler = n

    def _dateien(self):
        ordner = f"/proc/{self.restic}/fd"
        pakete, dateien = {}, {}
        for fd in os.listdir(ordner):
            try:
                pfad = os.readlink(f"{ordner}/{fd}")
                if not pfad.startswith("/") or pfad.startswith(("/dev/", "/proc/", "/sys/", "/var/lib/sicherung/")):
                    continue
                s = os.stat(f"{ordner}/{fd}")
                if not stat.S_ISREG(s.st_mode):
                    continue
                with open(f"/proc/{self.restic}/fdinfo/{fd}", encoding="ascii") as f:
                    pos = int(f.readline().split()[1])
            except (FileNotFoundError, ProcessLookupError):
                continue
            if "restic-temp-pack" in pfad:
                # Beim Füllen steht die Position am Ende, beim Hochladen läuft sie von vorn durch
                laeuft = self.pakete.get(s.st_ino, (0, False))[1] or pos < s.st_size
                pakete[s.st_ino] = (s.st_size - pos if laeuft else s.st_size, laeuft)
            else:
                dateien[(fd, pfad)] = (pos, s.st_size)
        self.pakete = pakete or ({0: (0, False)} if self.pakete else {})
        self.vorrat = sum(r for r, _ in pakete.values())
        self.wartend = sum(r for r, l in pakete.values() if l)
        for k, (pos, n) in dateien.items():
            if self._zaehlt(k[1]):
                self.gelesen += max(0, pos - self.dateien.get(k, (0, 0))[0])
        for k, (pos, n) in self.dateien.items():
            if k not in dateien and self._zaehlt(k[1]):     # geschlossen, also zu Ende gelesen
                self.gelesen += max(0, n - pos)
        self.dateien = dateien

    def _zaehlt(self, pfad):
        if self.neu is None:
            return False
        while pfad not in self.neu:
            if pfad in ("/", ""):
                return False
            pfad = os.path.dirname(pfad)
        return True


class Cloud:
    """Fügt die Messwerte zu einer Anzeige zusammen. Eine Etappe = ein Aufruf dieses Programms,
    was darüber hinaus gelten soll (Tempo, Menge des Laufs), steht in cloud-verlauf.json."""

    def __init__(self, datei, dienst):
        self.verlauf = os.path.join(os.path.dirname(datei), "cloud-verlauf.json")
        self.m, self.dienst = Messung(dienst), dienst
        self.ganz, self.oben = int(zahl("FORTSCHRITT_GESAMT")), int(zahl("FORTSCHRITT_BASIS"))
        self.tempo_frueher = zahl("FORTSCHRITT_TEMPO")
        self.nr = self.von = None
        self.umfang = max(0, self.ganz - self.oben)     # was diese Etappe dazubringt
        self.status, self.erster_status, self.anteil = {}, None, None
        self.jetzt = self.beginn = time.monotonic()
        self.marke, self.bewegt, self.je = 0, (self.beginn, time.time()), False
        self.spur, self.gelesen_um, self.uebernommen = None, 0.0, 0
        self.kurz = deque()
        self.hinweis, self.hinweis_bis = "", 0.0
        try:
            with open(self.verlauf, encoding="utf-8") as f:
                v = json.load(f)
            self.v = v if isinstance(v, dict) else {}
        except (OSError, ValueError):
            self.v = {}
        luecke = time.time() - self.v.get("zeit", 0)
        if not 0 <= luecke < 300:                       # Pause oder Störung: Tempo neu messen
            self.v["proben"] = []
        limit = os.environ.get("FORTSCHRITT_LIMIT", "")
        if self.v.get("limit", limit) != limit:         # anderes Tempolimit: der alte Schnitt gilt nicht mehr
            self.v["proben"] = []
        self.v["limit"] = limit
        self.aktiv = self.v.get("aktiv", 0.0) + (luecke if self.v.get("proben") else 0)
        self.proben = deque(self.v.get("proben") or [])
        if self.v.get("lauf") != dienst:
            self.v.update(lauf=dienst, lauf_ab=self.v.get("gesamt", 0), journal=time.time())
        self.vorher = self.v.get("gesamt", 0)           # Summe aller früheren Etappen
        self.stand = self.oben
        alt = self.v.get("stand", 0) if self.v.get("ganz") == self.ganz else 0
        if self.ganz and alt - self.oben > 32 * MIB:
            self.uebernommen = alt
            self.merken(txt("Nach der Unterbrechung zählt zunächst nur der sichere Stand. Was davon schon verzeichnet war, "
                        "wird beim Einlesen wieder angerechnet, höchstens die letzten Minuten gehen noch einmal hoch."), 1800)
        self.gesichert_um = 0.0

    def merken(self, text, sek):
        self.hinweis, self.hinweis_bis = text, time.monotonic() + sek

    def _etappe(self):
        """Nummer, Umfang und neue Pfade stehen in den Dateien, die etappen.py angelegt hat"""
        pfad = self.m.etappe()
        if not pfad:
            self.nr = 0
            return
        ordner, name = os.path.split(pfad)

        def liste(p):
            with open(p, "rb") as f:
                return {os.fsdecode(x) for x in f.read().split(b"\0") if x}
        self.von = sum(x.isdigit() for x in os.listdir(ordner))
        nr = int(name)
        davor = f"{ordner}/{nr - 1:03d}"
        if nr > 1:
            alt = liste(davor)
        else:
            with open(os.path.join(os.path.dirname(ordner), "schon"), encoding="utf-8") as f:
                alt = set(json.load(f) or [])
        self.m.neu = liste(pfad) - alt
        if nr < self.von:
            with open(f"{ordner}/basis-{nr + 1:03d}", encoding="ascii") as f:
                self.umfang = max(0, int(f.read()) - self.oben)
        self.nr = nr

    def faktor(self):
        """Wie viel Platz das Packen im Mittel spart, aus den fertigen Etappen"""
        if self.v.get("gepackt", 0) > 256 * MIB:
            return min(10.0, max(1.0, self.v["neu"] / self.v["gepackt"]))
        return min(10.0, max(1.0, zahl("FORTSCHRITT_FAKTOR") or 1.0))

    def _schaetzen(self):
        """Wie viel von der Auswahl ist oben? Alles Neue in ungepackten Bytes."""
        b, m = self.status.get("bytes_done", 0), self.m
        if not self.ganz:           # keine Etappen: restic zählt richtig, nur der Vorrat ist noch nicht oben
            return max(0, b - m.vorrat) if m.zugriff else b
        if not m.zugriff:
            return max(self.oben, b - VORAUS)
        # Neu bearbeitet ist höchstens, was restic überhaupt bearbeitet hat, und mindestens, was über
        # den alten Stand hinausgeht oder an neuen Dateien nachweislich gelesen wurde.
        hoechstens = min(b, self.umfang)
        mindestens = min(hoechstens, max(b - self.oben, m.gelesen - 64 * MIB, 0))
        gepackt = m.hoch + m.vorrat
        neu = min(hoechstens, max(mindestens, gepackt * self.faktor()))
        packen = min(self.faktor(), max(1.0, neu / gepackt)) if gepackt else 1.0
        return self.oben + max(0, int(neu - m.vorrat * packen))

    def lage(self):
        """upload, lesen, vorbereitung, abschluss, steht oder unbekannt"""
        if not self.m.zugriff:
            return "unbekannt" if self.m.zugriff is False else "vorbereitung"
        still = self.jetzt - self.bewegt[0]
        if self.je and still <= STILL:
            return "upload"
        if self.m.wartend > 0:                          # fertige Pakete, aber keines geht hinaus
            return "steht" if still > STILL else "upload" if self.je else "vorbereitung"
        if self.jetzt - self.gelesen_um <= STILL:
            return "lesen"
        if still <= 300:
            fertig = self.status and self.status.get("bytes_done", 0) >= self.status.get("total_bytes", 1)
            return "abschluss" if fertig else "vorbereitung" if not self.je else "lesen"
        return "steht"

    def takt(self, status=None):
        vorhin, self.jetzt = self.jetzt, time.monotonic()
        if status is not None:
            self.status = status
            self.erster_status = self.erster_status or self.jetzt
        self.m.lesen()
        if self.nr is None and self.ganz and self.m.restic:
            try:
                self._etappe()
            except (OSError, ValueError):
                self.nr = 0
        if self.m.hoch - self.marke >= 65536:           # kleiner sind nur Lebenszeichen der Verbindung
            self.marke, self.bewegt, self.je = self.m.hoch, (self.jetzt, time.time()), True
        spur = (self.status.get("bytes_done"), self.status.get("total_bytes"), self.m.gelesen,
                sum(p for p, _ in self.m.dateien.values()))
        if spur != self.spur:
            if self.spur is not None:
                self.gelesen_um = self.jetzt
            self.spur = spur
        lage = self.lage()
        # Nur was mit Hochladen zu tun hat, bestimmt das Tempo. Stillstand gehört dazu, Einlesen nicht.
        if lage not in ("lesen", "unbekannt"):
            self.aktiv += min(5.0, self.jetzt - vorhin)
        gesamt = self.vorher + self.m.hoch
        if not self.proben or self.aktiv - self.proben[-1][0] >= 5:
            self.proben.append([round(self.aktiv, 1), gesamt])
            while len(self.proben) > 2 and self.aktiv - self.proben[1][0] >= FENSTER:
                self.proben.popleft()
        self.kurz.append((self.jetzt, self.m.hoch))
        while len(self.kurz) > 2 and self.jetzt - self.kurz[1][0] >= 60:
            self.kurz.popleft()

        s = self._schaetzen()
        if s < self.stand:
            if self.stand - s <= 16 * MIB:              # Messrauschen
                s = self.stand
            else:
                self.merken(txt("Die Schätzung war um {0} zu hoch und wurde korrigiert.").format(gb(self.stand - s)), 300)
        self.stand = s
        if self.uebernommen and s >= self.uebernommen:
            self.uebernommen, self.hinweis = 0, ""
        if self.jetzt - self.gesichert_um >= 10:
            self.sichern()
        return self._bild(lage, gesamt)

    def _bild(self, lage, gesamt):
        """Alles, was angezeigt wird"""
        ganz = self.ganz or self.status.get("total_bytes", 0)
        d = {"cloud": True, "lage": lage, "gesamt": max(ganz, self.stand), "bytes": self.stand,
             "prozent": min(99.99, self.stand / ganz * 100) if ganz else 0, "sicher": self.oben,
             "dateien": self.status.get("files_done", 0), "etappe": [self.nr, self.von] if self.nr else None,
             "etappen": bool(self.ganz), "messung": self.m.zugriff is not False, "rest": None, "rest_grund": ""}
        if self.hinweis and self.jetzt < self.hinweis_bis:
            d["hinweis"] = self.hinweis
        offen = [{"name": k[1], "pos": p, "groesse": n} for k, (p, n) in self.m.dateien.items()]
        offen.sort(key=lambda x: -x["groesse"])
        d["offen"] = offen[:3] or [{"name": n} for n in (self.status.get("current_files") or [])[:3]]
        if self.m.zugriff:
            d["lauf"] = gesamt - self.v["lauf_ab"]
            if self.kurz and self.kurz[-1][0] - self.kurz[0][0] >= 10:
                d["tempo"] = (self.kurz[-1][1] - self.kurz[0][1]) / (self.kurz[-1][0] - self.kurz[0][0])
        if lage == "steht":
            d["seit"] = self.bewegt[1]
        offen_bytes = max(0, ganz - self.stand)
        spanne = self.proben[-1][0] - self.proben[0][0] if self.proben else 0
        if self.m.zugriff is False:
            if self.ganz and self.tempo_frueher > 0:
                d["rest"], d["rest_grund"] = offen_bytes / self.tempo_frueher, txt("nur aus früheren Etappen geschätzt")
        elif lage == "steht":
            d["rest_grund"] = txt("unbekannt, solange nichts hochgeht")
        elif not self.ganz:         # tägliche Änderungen: das meiste ist bekannt und wird nur abgehakt
            d["rest"] = self.status.get("seconds_remaining")
        elif spanne < MINDESTENS:
            d["rest_grund"] = txt("wird ermittelt")
        else:
            v = (self.proben[-1][1] - self.proben[0][1]) / spanne
            if v >= 1024:
                d["rest"], wechsel = rest_mit_plan(offen_bytes / self.faktor(), v, int(zahl("FORTSCHRITT_LIMIT")),
                                                   os.environ.get("FORTSCHRITT_PLAN", ""))
                d["schnitt"] = v
                if wechsel:
                    d["rest_grund"] = txt("jetzt im Schnitt {0}/s, um {1} Uhr wechselt das Tempolimit").format(gb(v), wechsel)
            else:
                d["rest_grund"] = txt("wird ermittelt")
        return d

    def zusammenfassung(self, m):
        for k, q in (("neu", "data_added"), ("gepackt", "data_added_packed")):
            self.v[k] = self.v.get(k, 0) + m.get(q, 0)
        self.stand = self.oben + self.umfang if self.ganz else self.stand

    def sichern(self):
        self.gesichert_um = self.jetzt
        self.v.update(zeit=time.time(), aktiv=round(self.aktiv, 1), gesamt=self.vorher + self.m.hoch,
                      proben=list(self.proben), ganz=self.ganz, stand=self.stand)
        with open(self.verlauf + ".neu", "w", encoding="utf-8") as f:
            json.dump(self.v, f)
        os.replace(self.verlauf + ".neu", self.verlauf)

    def journal(self, d, quelle, abstand):
        """Alle halbe Stunde eine Zeile, auch über Etappen hinweg"""
        if time.time() - self.v.get("journal", 0) < abstand:
            return
        self.v["journal"] = time.time()
        wie = txt("etwa") if d["messung"] else txt("mindestens")
        z = [txt("{0}: {1} {2:.2f} %, {3} von {4}").format(quelle, wie, d['prozent'], gb(d['bytes']), gb(d['gesamt']))]
        if d.get("etappe"):
            z.append(txt("Etappe {0} von {1}").format(d['etappe'][0], d['etappe'][1]))
        if "lauf" in d:
            z.append(txt("in diesem Lauf hochgeladen: {0}").format(gb(d['lauf'])))
        z.append({"steht": txt("seit {0} Uhr geht nichts hoch").format(time.strftime('%H:%M', time.localtime(d.get('seit')))),
                  "lesen": txt("liest schon Gesichertes ein"), "unbekannt": txt("Upload nicht messbar")}.get(
                      d["lage"], txt("Tempo {0}/s").format(gb(d['tempo'])) if "tempo" in d else ""))
        if d["rest"]:
            z.append(txt("noch etwa {0}").format(dauer(d['rest'])) + (f" ({d['rest_grund']})" if d["rest_grund"] else ""))
        elif d["rest_grund"]:
            z.append(txt("Restzeit {0}").format(d['rest_grund']))
        print(", ".join(x for x in z if x), flush=True)


def zeilen(warten):
    """Zeilen von stdin. Mit warten=True kommt jede Sekunde None, wenn restic schweigt."""
    rest = b""
    while True:
        if warten and not select.select([0], [], [], 1.0)[0]:
            yield None
            continue
        neu = os.read(0, 65536)
        if not neu:
            break
        *fertig, rest = (rest + neu).split(b"\n")
        yield from fertig
    if rest:
        yield rest


def erstes_bild(cloud):
    try:
        return cloud.takt()
    except Exception:           # die Anzeige darf die Sicherung nie aufhalten
        return {}


def main():
    datei, ziel, quelle, pid = sys.argv[1:5]
    basis = {"ziel": ziel, "quelle": quelle, "text": txt("Sichere {0}").format(quelle), "pid": int(pid), "beginn": time.time(),
             "teil": os.environ.get("FORTSCHRITT_TEIL", "")}
    if basis["teil"]:
        quelle += f", {basis['teil']}"

    def schreiben(**mehr):
        try:
            with open(datei + ".neu", "w", encoding="utf-8") as f:
                json.dump({**basis, **mehr}, f, ensure_ascii=False)
            os.replace(datei + ".neu", datei)
        except OSError:
            pass

    # Ins Journal nur alle 5 Prozent und höchstens alle 5 Minuten: also nie mehr als
    # 20 Zeilen pro Quelle und bei kurzen Läufen gar keine. In die Cloud alle halbe Stunde.
    zuletzt, stufe = time.monotonic(), 0
    abstand = zahl("JOURNAL_ABSTAND") or 300
    cloud = None
    if ziel == "cloud":
        try:
            cloud = Cloud(datei, int(pid))
        except Exception as x:      # die Anzeige darf die Sicherung nie aufhalten
            print(txt("Genaue Fortschrittsanzeige nicht möglich: {0!r}").format(x), flush=True)
    # Beim Wechsel der Etappe gleich mit dem erreichten Stand beginnen, sonst fiele der Balken kurz auf 0
    schreiben(**(erstes_bild(cloud) if cloud else {}))
    getaktet = 0.0

    def takt(status=None):
        nonlocal cloud, getaktet
        if time.monotonic() - getaktet < 0.8:
            return
        getaktet = time.monotonic()
        try:
            d = cloud.takt(status)
            schreiben(**d)
            cloud.journal(d, quelle, zahl("JOURNAL_CLOUD") or 1800)
        except Exception as x:
            print(txt("Genaue Fortschrittsanzeige ausgefallen: {0!r}").format(x), flush=True)
            cloud = None

    for zeile in zeilen(bool(cloud)):
        if zeile is None:
            if cloud:
                takt()
            continue
        text = zeile.decode("utf-8", "replace").rstrip()
        try:
            m = json.loads(text)
            art = m.get("message_type")
        except (ValueError, AttributeError):
            if text:
                print(text, flush=True)
            continue
        if art == "status" and cloud:
            takt(m)
        elif art == "status":
            ganz = int(zahl("FORTSCHRITT_GESAMT"))
            if ganz:    # Cloud, aber die genaue Anzeige ist ausgefallen: nur zeigen, was sicher ist
                fertig = max(int(zahl("FORTSCHRITT_BASIS")), m.get("bytes_done", 0) - VORAUS)
                m.update(bytes_done=fertig, total_bytes=max(ganz, fertig), percent_done=min(0.999, fertig / ganz),
                         seconds_remaining=None)
            schreiben(prozent=m.get("percent_done", 0) * 100, bytes=m.get("bytes_done", 0),
                      gesamt=m.get("total_bytes", 0), dateien=m.get("files_done", 0),
                      rest=m.get("seconds_remaining"), datei=(m.get("current_files") or [""])[0])
            prozent = m.get("percent_done", 0) * 100
            if prozent // 5 > stufe and time.monotonic() - zuletzt >= abstand:
                zuletzt, stufe = time.monotonic(), prozent // 5
                rest = m.get("seconds_remaining")
                print(txt("{0}: {1:.0f} %, {2} von {3}").format(quelle, prozent, gb(m.get('bytes_done', 0)), gb(m.get('total_bytes', 0)))
                      + (txt(", noch etwa {0}").format(dauer(rest)) if rest else ""), flush=True)
        elif art == "error":
            print(txt("Fehler:"), m.get("item", ""), (m.get("error") or {}).get("message", ""), flush=True)
        elif art == "summary":
            try:        # daraus liest dienst.sh, welcher Stand der neue ist
                with open(os.environ.get("FORTSCHRITT_STAND") or os.devnull, "w", encoding="utf-8") as f:
                    f.write(text + "\n")
            except OSError:
                pass
            print(txt("Dateien: {0} neu, {1} geändert, {2} unverändert").format(m['files_new'], m['files_changed'], m['files_unmodified']))
            if "data_added_packed" in m:      # erst ab restic 0.17
                print(txt("Dazugekommen: {0} ({1} gepackt)").format(gb(m['data_added']), gb(m['data_added_packed'])))
            else:
                print(txt("Dazugekommen: {0}").format(gb(m['data_added'])))
            print(txt("Verarbeitet: {0} Dateien, {1} in {2:.1f} min, Stand {3}").format(m['total_files_processed'], gb(m['total_bytes_processed']), m['total_duration'] / 60, m.get('snapshot_id', '')[:8]), flush=True)
            if cloud:
                cloud.zusammenfassung(m)
        elif text and art is None:
            print(text, flush=True)
    if cloud:
        try:
            cloud.sichern()
        except OSError:
            pass


if __name__ == "__main__":
    main()
