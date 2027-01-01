"""Zurückdrehen von Einstellungen: der Austausch selbst. Regeln und Tabellen: docs/zurueckdrehen.md, Abschnitte 2 und 3

Ein Eintrag der Ablage hat je Teil (Home, System) einen Ordner:
  plan.json          {basis, punkte: [{pfad, neu}], behalten}. neu: Das Ziel enthält diesen Pfad
  sicher/            unabhängige Kopie des Zustands vor dem Wechsel, unveränderlich ab Beginn des Austauschs. Dazu sicher.json, das Verzeichnis
                     des Originals, kopie.json, das der Kopie, und inhalt.json, die Prüfsumme jeder Datei
  vorige/N/          geschützte Kopien früherer Versuche, bei denen schon getauscht wurde. Seitdem kann das Original geändert sein, dann gibt es das Alte nur hier
  tausch/            vor dem Austausch das Ziel, danach das Original. Dazu ziel.json, das Verzeichnis des Ziels
  aktiv.json         Verzeichnis dessen, was nach dem Austausch aktiv ist. Daran sieht man später, was sich geändert hat
  aussen.json        Dateien des Originals, die außerhalb der Auswahl noch einen Namen hatten (Hardlink)
  getauscht          liegt da, solange tausch/ ein Original enthalten kann. Dann räumt nichts den Eintrag von selbst weg
  eingesetzt         liegt da, sobald das Ziel einmal aktiv gewesen sein kann. Was einmal aktiv war, sind Daten des Benutzers und kein Zwischenstand mehr:
                     Vielleicht hat es noch ein Programm offen oder unter einem zweiten Namen. Restwell löscht davon nie von selbst etwas
  zusatz/N/          was weder Ziel noch Original ist und trotzdem aktiv war
Teil arbeitet in einem solchen Ordner, mit den Rechten dessen, dem der Teil gehört. Vorgang führt root aus. Er allein schreibt das Protokoll, und
zwar immer, bevor geschieht, was darin steht. Jeder Aufruf eines Teils darf an jeder Stelle abbrechen und wiederholt werden.
"""
import contextlib
import errno
import os
import shutil
import stat
import subprocess
import sys
import time

import dateien as d
from dateien import Problem
from sprache import txt

VORBEREITET, LAEUFT, FERTIG, REPARATUR = "vorbereitet", "laeuft", "fertig", "reparatur"
SELINUX = "/sys/fs/selinux/enforce"      # gibt es nur, wenn SELinux läuft
GELUNGEN, ZURUECK, ABGELEHNT = "gelungen", "zurueckgenommen", "abgelehnt"


class Abweichung(Problem):
    """Ein Programm hat genau während des Austauschs etwas geändert. Ein zweiter Versuch kann gelingen"""


def pfad_gut(p):
    return isinstance(p, str) and p and not p.startswith("/") and "\0" not in p and not {"", ".", ".."} & set(p.split("/"))


class Teil:
    def __init__(self, ort):
        self.ort, plan = ort, d.lesen(os.path.join(ort, "plan.json"))
        if not isinstance(plan, dict) or not os.path.isabs(plan.get("basis", "")) or not plan.get("punkte") or not all(pfad_gut(p.get("pfad")) for p in plan["punkte"]) \
                or not all(pfad_gut(k) for k in plan.get("behalten", [])):
            raise Problem(txt("Der Plan zum Zurückdrehen ist unlesbar."))
        self.basis, self.behalten = plan["basis"], plan.get("behalten", [])
        self.neu = {p["pfad"]: bool(p["neu"]) for p in plan["punkte"]}
        self.pfade = list(self.neu)
        if any(a != b and (b + "/").startswith(a + "/") for a in self.pfade for b in self.pfade):
            raise Problem(txt("Der Plan zum Zurückdrehen ist unlesbar."))

    def jetzt(self, p):
        return os.path.join(self.basis, p)

    def in_(self, art, p=""):
        return d.unter(os.path.join(self.ort, art), p)

    def hier(self):
        fd = os.open(self.ort, os.O_RDONLY | os.O_DIRECTORY)
        try:
            return d.einhaengung(fd)
        finally:
            os.close(fd)

    # --- solange noch nichts ausgetauscht ist
    def probe(self):
        """Kann das Dateisystem beide Arten des Umbenennens? Lieber jetzt scheitern als beim Start"""
        a, b, c = (self.in_("probe" + x) for x in "123")
        for x in a, b, c:
            d.loeschen(x)
        d.schreiben(a, 1)
        d.schreiben(b, 2)
        d.umbenennen(a, b, d.TAUSCHEN)
        d.umbenennen(a, c)
        for x in b, c:
            d.loeschen(x)

    def ziel_merken(self):
        """Wenn das Ziel vollständig in tausch/ liegt"""
        d.schreiben(self.in_("ziel.json"), {"verzeichnis": self._ziel(), "behalten": {}})

    def _ziel(self):
        return self._ohne(self._tausch(), self.behalten)

    def _tausch(self):
        return {p: d.verzeichnis(self.in_("tausch", p)) for p in self.pfade}

    @staticmethod
    def _ohne(verz, weg):
        """Ohne, was heutig bleibt. Das wird eigens erneuert, und dabei ändert sich auch die Zeit der Ordner darüber"""
        oben, aus = {o for k in weg for o in _oberhalb(k)}, {}
        for p, eins in verz.items():
            for x, w in eins.items():
                voll = d.unter(p, x)
                if not any((voll + "/").startswith(k + "/") for k in weg):
                    aus[voll] = [*w[:4], 0, w[5], 0, *w[7:]] if voll in oben else w
        return aus

    def vorbereiten(self, sekunden=None):
        """Prüft alles, bringt sicher/ und das heutig Bleibende auf den jetzigen Stand und nennt, was wo liegt. Aktives fasst es nicht an"""
        frist = time.monotonic() + sekunden if sekunden else None
        if os.path.realpath(self.basis) != self.basis:
            raise Problem(txt("{0} ist eine Verknüpfung auf einen anderen Ordner. Das lässt sich so nicht zurückdrehen.").format(self.basis))
        merk, davor = d.lesen(self.in_("ziel.json")), None
        if not merk or merk["verzeichnis"] != self._ziel():
            raise self._veraendert()
        if os.path.lexists(self.in_("eingesetzt")):      # Es war schon einmal aktiv. Vielleicht schreibt noch jemand hinein, auch in das, was heutig blieb
            davor = d.lesen(self.in_("aktiv.json"))
            if davor != self._tausch():
                raise self._veraendert()
        self._sichern(frist)
        erneuert = self._behalten(merk, frist)
        for p in self.pfade:      # Die Ordner darüber braucht der Austausch auf beiden Seiten
            with d.darueber(self.in_("tausch", p), anlegen=True):
                pass
        vor, ziel = {p: d.kennung(self.jetzt(p)) for p in self.pfade}, {p: d.kennung(self.in_("tausch", p)) for p in self.pfade}
        fehlt = [p for p in self.pfade if bool(ziel[p]) != self.neu[p] and not any((k + "/").startswith(p + "/") for k in self.behalten)]
        if fehlt:
            raise Problem(txt("Im Zwischenordner fehlt {0}. Es wurde nichts ausgetauscht.").format(fehlt[0]))
        verz = d.lesen(self.in_("sicher.json"))
        for p in self.pfade:      # seit dem Kopieren unverändert dieselbe Datei?
            if (vor[p] or 0) != (verz[p][""][5] if verz[p] else 0):
                raise Problem(txt("{0} hat sich während des Austauschs geändert.").format(p))
        # Das Verzeichnis des Ziels mit allem, was heutig bleibt: Daran erkennt aufheben_was(), ob damit jemand gearbeitet hat
        d.schreiben(self.in_("aussen.json"), self.aussen())
        d.schreiben(self.in_("zeiten.json"), self._tausch_aendert_zeit())
        aktiv = self._tausch()
        if merk["verzeichnis"] != self._ohne(aktiv, self.behalten) or davor and self._ohne(davor, erneuert) != self._ohne(aktiv, erneuert):
            raise self._veraendert()      # Sonst gälte als Ziel, was gerade noch jemand hineingeschrieben hat
        for k, w in erneuert.items():      # Liegt dort noch genau das, oder hat jemand über einen offenen Ordner etwas anderes hingelegt?
            if d.kennung(self.in_("tausch", k)) != w:
                raise self._veraendert()
        d.schreiben(self.in_("aktiv.json"), aktiv)
        os.sync()      # Erst wenn alles davon wirklich auf der Platte ist, darf der Austausch beginnen
        return {"vor": vor, "ziel": ziel}

    def aussen(self, art=""):
        """[Pfad]: Dateien, die außerhalb der Auswahl noch einen zweiten Namen haben. Liegen alle Namen darin, kommt von außen niemand heran"""
        zahl, doppelt = {}, []
        for p in self.pfade:
            for x, s, _, _ in d.alles(self.in_(art, p) if art else self.jetzt(p)):
                if stat.S_ISREG(s.st_mode) and s.st_nlink > 1:
                    zahl[s.st_dev, s.st_ino] = zahl.get((s.st_dev, s.st_ino), 0) + 1
                    doppelt.append((d.unter(p, x), s))
        return sorted(p for p, s in doppelt if s.st_nlink > zahl[s.st_dev, s.st_ino])

    def _pruefen(self):
        """Verzeichnis des Aktiven. Lehnt ab, was sich nicht sicher austauschen lässt"""
        hier, aus = self.hier(), {}
        for p in self.pfade:
            aus[p] = d.verzeichnis(self.jetzt(p), hier)
            if os.geteuid() and aus[p] and aus[p][""][0] == "o" and not aus[p][""][1] & stat.S_IWUSR:      # Der Kernel verschiebt so einen Ordner nicht
                raise Problem(txt("{0} ist schreibgeschützt. Ändern kannst du das im Terminal mit: chmod u+w '{0}'").format(self.jetzt(p)))
            o = os.path.dirname(self.jetzt(p))      # Auch wo noch nichts liegt, muss derselbe Ort sein
            while not os.path.lexists(o):
                o = os.path.dirname(o)
            fd = d.ordner_oeffnen(o)
            try:
                if d.einhaengung(fd)[:2] != hier[:2]:
                    raise Problem(txt("{0} liegt auf einem anderen Laufwerk als die Ablage. Das lässt sich so nicht zurückdrehen.").format(self.jetzt(p)))
            finally:
                os.close(fd)
        return aus

    def _sichern(self, frist):
        """sicher/ neu aufbauen. Was sich seit dem letzten Mal nicht geändert hat, wird von dort übernommen statt neu kopiert, aber nur, wenn auch
        die Kopie selbst noch unberührt ist"""
        alt, kopie, summen = d.lesen(self.in_("sicher.json")) or {}, *self._verzeichnisse()
        if alt and (not self._summen_ganz(kopie, summen) or kopie != self._kopie()):
            alt = {}
        for _ in range(3):
            heute = self._pruefen()
            if heute == alt:
                return
            schon = {d.unter(self.jetzt(p), x): (d.unter(self.in_("sicher", p), x), summen[p][x])
                     for p in self.pfade for x, w in heute[p].items() if x and w[0] == "d" and alt.get(p, {}).get(x) == w}
            d.loeschen(self.in_("sicher.neu"))
            k, fehler = d.Kopierer(frist, schon, self.hier()), None
            try:
                for p in self.pfade:
                    if heute[p]:
                        k.kopieren(self.jetzt(p), self.in_("sicher.neu", p))
            except FileNotFoundError:      # gerade verschwunden: Der Vergleich danach merkt es
                pass
            except d.Kopierfehler as x:
                fehler = x
            os.sync()      # Schreibt ein Programm über eingeblendeten Speicher (mmap), stellt der Kernel die ctime oft erst jetzt nach
            if self._pruefen() == heute:
                if fehler:
                    raise fehler
                break
        else:
            raise Problem(txt("Die Einstellungen ändern sich gerade laufend. Es wurde nichts ausgetauscht. Beende die betroffenen Programme und versuche es noch einmal."))
        # Ist alles angekommen, und stammt es von genau den Dateien, die in heute stehen? Den Inhalt selbst hat der Kopierer auf beiden Seiten nachgelesen
        summen = {}
        for p in self.pfade:
            da, summen[p] = d.verzeichnis(self.in_("sicher.neu", p)), {}
            gut = {x: [*w[:5], *w[7:]] for x, w in da.items()} == {x: [*w[:5], *w[7:]] for x, w in heute[p].items()}
            for x, w in da.items() if gut else ():
                if w[0] == "d":
                    nach = d.unter(self.in_("sicher.neu", p), x)
                    summen[p][x] = k.summen.get(nach)
                    gut = gut and summen[p][x] and k.inodes[nach] == heute[p][x][5]
            if not gut:
                raise Problem(txt("{0} ließ sich nicht vollständig kopieren. Es wurde nichts ausgetauscht.").format(self.jetzt(p)))
        # Bricht es ab hier ab, fehlt das Verzeichnis, und es wird alles neu kopiert. Aktiv ist ja noch alles
        with contextlib.suppress(FileNotFoundError):
            os.unlink(self.in_("sicher.json"))
        if os.path.lexists(self.in_("eingesetzt")) and os.path.lexists(self.in_("sicher")):
            # Nach dieser Kopie wurde schon getauscht, und danach hat vielleicht jemand das Original geändert. Dann gibt es den Zustand davor nur noch hier
            os.sync()
            d.umbenennen(self.in_("sicher"), self.in_("vorige", str(self._frei("vorige"))))
        d.loeschen(self.in_("sicher"))
        if os.path.lexists(self.in_("sicher.neu")):
            os.sync()
            d.umbenennen(self.in_("sicher.neu"), self.in_("sicher"))
        d.schreiben(self.in_("inhalt.json"), summen)
        d.schreiben(self.in_("kopie.json"), self._kopie())
        d.schreiben(self.in_("sicher.json"), heute)

    def sicher_pruefen(self):
        """Vor jeder Verwendung: Ist die geschützte Kopie noch genau so da, wie sie geschrieben wurde? Sonst sähe Verschwundenes so aus, als hätte es das
        nie gegeben. Die ctime darin kann kein Programm zurückstellen, bei mmap kommt sie aber verspätet. Die Prüfsummen bemerken auch, was am Kernel vorbei geschieht, etwa eine defekte Platte"""
        kopie, summen = self._verzeichnisse()
        if not self._summen_ganz(kopie, summen) or kopie != self._kopie() or any(self._summe(p, x) != w for p in summen for x, w in summen[p].items()):
            raise Problem(txt("Die geschützte Kopie in der Ablage ist beschädigt, unvollständig oder verändert. Restwell setzt sie deshalb nicht ein. Mit „Herausholen“ bekommst du, was noch da ist."))

    def _verzeichnisse(self):
        try:
            return d.lesen(self.in_("kopie.json")), d.lesen(self.in_("inhalt.json"))
        except ValueError:      # kein lesbares JSON mehr
            return None, None

    def _summen_ganz(self, kopie, summen):
        """Gibt es zu jeder Datei der geschützten Kopie eine Prüfsumme? Was keine hat, ließe sich nicht prüfen und gälte sonst stillschweigend als gut"""
        def ganz(v, wert):
            return isinstance(v, dict) and v.keys() == set(self.pfade) and all(isinstance(o, dict) and all(map(wert, o.values())) for o in v.values())
        return ganz(kopie, lambda w: isinstance(w, list) and len(w) > 7 and isinstance(w[0], str)) and ganz(summen, lambda w: isinstance(w, str) and w != "") \
            and all({x for x, w in kopie[p].items() if w[0] == "d"} == summen[p].keys() for p in kopie)

    def _summe(self, p, x):
        try:
            with d.darueber(d.unter(self.in_("sicher", p), x)) as (fd, n):
                return d.pruefsumme(fd, n)[0]
        except OSError:
            return ""

    def _kopie(self):
        return {p: d.verzeichnis(self.in_("sicher", p)) for p in self.pfade}

    def _behalten(self, merk, frist):
        """Was auf Wunsch heutig bleibt: der Zustand von jetzt, nicht der beim Vormerken. Was es nicht mehr gibt, verschwindet auch hier. Gibt zurück, was
        erneuert wurde: {Pfad: Kennung}. War das Ziel schon einmal aktiv, hat vielleicht noch ein Programm einen Ordner davon offen und legt gerade jetzt
        etwas darin an. Deshalb wird dort nichts gelöscht und nichts überschrieben: Das Alte kommt nach zusatz/, das Neue entsteht abseits und nur an einen freien Platz"""
        verz, soll, abseits = d.lesen(self.in_("sicher.json")), {}, "bleibt.neu"
        for k in self.behalten:
            if any(k != o and (k + "/").startswith(o + "/") for o in self.behalten):
                continue      # kommt mit dem Ordner darüber
            p = next((p for p in self.pfade if (k + "/").startswith(p + "/")), None)
            if p is None:
                raise Problem(txt("Der Plan zum Zurückdrehen ist unlesbar."))
            rel = k[len(p) + 1:]
            w = {x: w for x, w in verz[p].items() if not rel or (x + "/").startswith(rel + "/")}
            if merk["behalten"].get(k) != w:
                soll[k] = w
        if not soll:
            return {}
        d.loeschen(self.in_(abseits))      # höchstens von einem abgebrochenen Versuch, aktiv war davon nie etwas
        k_neu = d.Kopierer(frist)
        for k in soll:
            if soll[k]:
                k_neu.kopieren(self.in_("sicher", k), self.in_(abseits, k))
        erneuert = {k: d.kennung(self.in_(abseits, k)) for k in soll}
        for k in soll:
            zeiten = {}
            for o in _oberhalb(k):
                with contextlib.suppress(FileNotFoundError), d.darueber(self.in_("tausch", o)) as (fd, n):
                    s = os.stat(n, dir_fd=fd, follow_symlinks=False)
                    zeiten[o] = s.st_atime_ns, s.st_mtime_ns
            if not os.path.lexists(self.in_("eingesetzt")):
                d.loeschen(self.in_("tausch", k))
            elif d.kennung(self.in_("tausch", k)):
                d.umbenennen(self.in_("tausch", k), self.in_("zusatz", f"{self._frei()}/{k}"))
            if soll[k]:
                try:
                    d.umbenennen(self.in_(abseits, k), self.in_("tausch", k))
                except FileExistsError as x:
                    raise self._veraendert() from x
            for o, z in zeiten.items():
                with d.darueber(self.in_("tausch", o)) as (fd, n):
                    os.utime(n, ns=z, dir_fd=fd, follow_symlinks=False)
            merk["behalten"][k] = soll[k]
        d.loeschen(self.in_(abseits))
        os.sync()
        d.schreiben(self.in_("ziel.json"), merk)
        return erneuert

    @staticmethod
    def _veraendert():
        return Problem(txt("Was zurückgeholt wurde, hat sich in der Ablage verändert. Es wurde nichts ausgetauscht. Verwirf es und drehe noch einmal zurück."))

    def _frei(self, art="zusatz"):
        """Der nächste freie Platz in zusatz/ oder vorige/"""
        nr = 1
        while os.path.lexists(self.in_(art, str(nr))):
            nr += 1
        return nr

    # --- Austausch. b: {vor, ziel, fremd, zusatz}, je Pfad, was laut Protokoll wo liegt
    def lage(self, b, p):
        """Ist dieser Pfad schon getauscht? Die Seite in der Ablage entscheidet, denn an sie kommt kein anderes Programm"""
        vor, ziel, da = b["vor"][p], b["ziel"][p], d.kennung(self.in_("tausch", p))
        if p in b.get("zusatz", {}) or da and da == b.get("fremd", {}).get(p):
            return "vorher"
        if da == ziel:
            return "vorher"
        if da == vor:
            return "nachher"
        # Genau zwischen Nachsehen und Tauschen hat ein Programm das Original ersetzt. Dann liegt hier dessen neue Fassung
        if da and vor and (ziel is None or d.kennung(self.jetzt(p)) == ziel):
            return "nachher"
        raise Problem(txt("Bei {0} ist nicht mehr feststellbar, was wohin gehört.").format(self.jetzt(p)))

    def tauschen(self, b):
        verz = d.lesen(self.in_("sicher.json"))

        def unveraendert(p):
            alt = verz[p].get("", [""])
            if d.kennung(self.jetzt(p)) != b["vor"][p] or alt[0] == "o" and self._zeit(self.jetzt(p)) != alt[4]:
                raise Abweichung(txt("{0} hat sich während des Austauschs geändert.").format(self.jetzt(p)))
        offen = [p for p in self.pfade if b["vor"][p] != b["ziel"][p] and self.lage(b, p) != "nachher"]
        for p in offen:      # Erst alles ansehen. Stimmt etwas nicht, ist noch gar nichts angefasst
            unveraendert(p)
        for marke in "eingesetzt", "getauscht":
            if not os.path.lexists(self.in_(marke)):
                d.schreiben(self.in_(marke), 1)
        for p in offen:
            unveraendert(p)
            try:
                if b["vor"][p] and b["ziel"][p]:
                    d.umbenennen(self.jetzt(p), self.in_("tausch", p), d.TAUSCHEN)
                elif b["ziel"][p]:
                    d.umbenennen(self.in_("tausch", p), self.jetzt(p))
                else:
                    d.umbenennen(self.jetzt(p), self.in_("tausch", p))
            except OSError as x:      # In diesem Augenblick kam oder ging dort etwas
                if x.errno in (errno.EEXIST, errno.ENOENT):
                    raise Abweichung(txt("{0} hat sich während des Austauschs geändert.").format(self.jetzt(p))) from x
                raise
            if d.kennung(self.in_("tausch", p)) != b["vor"][p]:
                raise Abweichung(txt("{0} hat sich während des Austauschs geändert.").format(self.jetzt(p)))
        self._zeiten(b)

    def _zeit(self, pfad):
        with contextlib.suppress(FileNotFoundError), d.darueber(pfad) as (fd, n):
            return os.stat(n, dir_fd=fd, follow_symlinks=False).st_mtime_ns

    def _tausch_aendert_zeit(self):
        """XFS setzt beim Tauschen die Änderungszeit der beiden Ordner neu, andere nicht. Ein Versuch zeigt es. Er muss wie der echte Austausch zwischen zwei
        verschiedenen Ordnern stattfinden, denn innerhalb desselben ändert auch XFS nichts"""
        oben = self.in_("probe1"), self.in_("probe2")
        a, b = (os.path.join(x, "x") for x in oben)
        for x in oben:
            d.loeschen(x)
            os.makedirs(os.path.join(x, "x"))
            os.utime(os.path.join(x, "x"), (1, 1))
        d.umbenennen(a, b, d.TAUSCHEN)
        anders = self._zeit(a) != 10**9 or self._zeit(b) != 10**9
        for x in oben:
            d.loeschen(x)
        return anders

    def _zeiten(self, b):
        """Wo das Tauschen selbst die Zeit ändert, bekommen die obersten Ordner ihre alte zurück, auf beiden Seiten und auch dann, wenn der Rechner dazwischen
        ausging. Unmittelbar vorher stimmte sie noch, das prüft tauschen(). Dass zwei Zustände gleich sind, begründet das nie: vergleichen() sieht sich
        danach alles darin samt Rechten und Attributen an. Auf anderen Dateisystemen bleibt jede Abweichung stehen und fällt dort auf"""
        if not d.lesen(self.in_("zeiten.json")):
            return
        soll = {}
        for seite, name in (("vor", "sicher.json"), ("ziel", "aktiv.json")):
            verz = d.lesen(self.in_(name))
            for p in self.pfade:
                if b[seite][p] and verz[p][""][0] == "o":
                    soll[b[seite][p]] = verz[p][""][4]
        for p in self.pfade:
            for ort in self.jetzt(p), self.in_("tausch", p):
                if d.kennung(ort) in soll:
                    with contextlib.suppress(FileNotFoundError, NotADirectoryError):      # gerade verschwunden
                        fd = d.ordner_oeffnen(ort)
                        try:
                            s = os.fstat(fd)
                            if s.st_ino in soll and s.st_mtime_ns != soll[s.st_ino]:
                                os.utime(fd, ns=(s.st_atime_ns, soll[s.st_ino]))
                                os.fsync(fd)
                        finally:
                            os.close(fd)

    def vergleichen(self, b):
        """Stimmt das Original noch mit sicher/ überein? Gibt den ersten Pfad zurück, bei dem nicht, sonst leer"""
        verz, hier = d.lesen(self.in_("sicher.json")), self.hier()
        for p in self.pfade:
            heute = d.verzeichnis(self.in_("tausch", p), hier) if b["vor"][p] else {}
            if heute.keys() != verz[p].keys():
                return d.unter(p, min(heute.keys() ^ verz[p].keys()))
            for x in heute:
                if heute[x] != verz[p][x]:
                    with d.darueber(d.unter(self.in_("tausch", p), x)) as (a, n), d.darueber(d.unter(self.in_("sicher", p), x)) as (c, m):
                        if not d.gleich(a, n, c, m):
                            return d.unter(p, x)
        return ""

    # --- Rückabwicklung
    def ansehen(self, b):
        """Was bei schon getauschten Pfaden aktiv ist und nicht das Ziel: Das Protokoll muss es kennen, bevor es bewegt wird"""
        return {**b.get("fremd", {}), **{p: k for p in self.pfade if b["vor"][p] != b["ziel"][p] and self.lage(b, p) == "nachher" and (k := d.kennung(self.jetzt(p))) and k != b["ziel"][p]}}

    def zuruecktauschen(self, b):
        """Das Original kommt zurück, ohne jeden Vergleich. Gibt fremd wie ansehen() zurück, falls sich im letzten Augenblick noch etwas geändert hat"""
        fremd = dict(b.get("fremd", {}))
        for p in reversed(self.pfade):
            if b["vor"][p] == b["ziel"][p] or self.lage(b, p) == "vorher":
                continue
            for versuch in range(5):
                da = d.kennung(self.jetzt(p))
                try:
                    if b["vor"][p] is None:
                        if da:
                            d.umbenennen(self.jetzt(p), self.in_("tausch", p))
                    elif da:
                        d.umbenennen(self.jetzt(p), self.in_("tausch", p), d.TAUSCHEN)
                    else:
                        d.umbenennen(self.in_("tausch", p), self.jetzt(p))
                    break
                except OSError as x:      # In diesem Augenblick kam oder ging dort etwas
                    if x.errno not in (errno.EEXIST, errno.ENOENT) or versuch == 4:
                        raise
            da = d.kennung(self.in_("tausch", p))
            if da and da != b["ziel"][p]:
                fremd[p] = da
        if os.path.lexists(self.in_("getauscht")):
            self._zeiten(b)
        return fremd

    def aufheben_was(self, b):
        """{Pfad: Platz in zusatz/} für alles in tausch/, das nicht mehr genau das Ziel ist. Im Zweifel wird es aufgehoben"""
        if "zusatz" in b:
            return b["zusatz"]
        soll, aus, nr = d.lesen(self.in_("aktiv.json")), {}, self._frei()
        for p in self.pfade:
            try:
                gleich = d.verzeichnis(self.in_("tausch", p)) == soll[p]
            except (Problem, OSError):
                gleich = False
            if not gleich and d.kennung(self.in_("tausch", p)):
                aus[p] = f"zusatz/{nr}/{p}"
        return aus

    def aufheben(self, b):
        for p, wohin in b["zusatz"].items():
            if not os.path.lexists(os.path.join(self.ort, wohin)):
                d.umbenennen(self.in_("tausch", p), os.path.join(self.ort, wohin))
        with contextlib.suppress(FileNotFoundError):      # In tausch/ liegt jetzt sicher kein Original mehr
            os.unlink(self.in_("getauscht"))

    # --- danach
    def abschliessen(self, _=None):
        """Nach einem gelungenen Austausch: Kennzeichen von SELinux setzen und festhalten, was jetzt aktiv ist. Das ändert die ctime. Die neue gilt nur
        für das, was unmittelbar vorher samt ctime noch genau das Ziel war. Alles andere fällt später als geändert auf"""
        soll, schlecht, befehl = d.lesen(self.in_("aktiv.json")), False, shutil.which("restorecon", path="/usr/sbin:/sbin:/usr/bin")
        if befehl:
            da = [self.jetzt(p) for p in self.pfade if os.path.lexists(self.jetzt(p))]
            vorher = {}
            for p in self.pfade:
                with contextlib.suppress(Problem, OSError):
                    vorher[p] = d.verzeichnis(self.jetzt(p))
            if da:
                p = subprocess.run([befehl, "-R", *da], check=False, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
                if p.returncode and os.path.exists(SELINUX):
                    schlecht = True
                    print("restorecon:", p.stderr.strip()[-1000:], file=sys.stderr)      # fürs Protokoll
            for p in self.pfade:
                try:
                    ist = d.verzeichnis(self.jetzt(p))
                except (Problem, OSError):
                    continue
                for x, w in ist.items():
                    alt = soll[p].get(x)
                    if alt and d.kennzeichen(vorher.get(p, {}).get(x)) == d.kennzeichen(alt) and [*w[:6], *w[7:]] == [*alt[:6], *alt[7:]]:
                        soll[p][x] = w
            d.schreiben(self.in_("aktiv.json"), soll)
        return {"inhalt": soll, "hardlinks": d.lesen(self.in_("aussen.json"), []), "kennzeichen": schlecht}

    def _anders(self, p):
        """Dateien eines Originals, die nicht nachweislich in sicher/ liegen"""
        aus = []
        for x, s, ab, n in d.alles(self.in_("tausch", p)):
            if stat.S_ISDIR(s.st_mode) or stat.S_ISREG(s.st_mode) or stat.S_ISLNK(s.st_mode):
                try:
                    with d.darueber(d.unter(self.in_("sicher", p), x)) as (c, m):
                        gut = d.gleich(ab, n, c, m)
                except (OSError, Problem):
                    gut = False
                if not gut:      # auch ein Ordner: Seine Rechte und Attribute gibt es vielleicht nur hier
                    aus.append(d.unter(p, x))
        return aus

    def _ziel_anders(self, p):
        """Was am früheren Ziel, das wieder in tausch/ liegt, nicht nachweislich noch dasselbe ist wie beim Einsetzen"""
        soll = (d.lesen(self.in_("aktiv.json")) or {}).get(p, {})
        try:
            return [d.unter(p, x) for x, w in d.verzeichnis(self.in_("tausch", p)).items() if w != soll.get(x)]
        except (Problem, OSError):
            return [p]

    def einmalig(self, _=None):
        """[[Pfad, geändert | verworfen | entstanden | vorher]]: was es vielleicht nur noch in diesem Eintrag gibt, außer dem Zustand in sicher/ selbst.
        verworfen: Teil eines Ziels, das nicht übernommen wurde. Im Archiv kann es längst gelöscht sein. vorher: aus vorige/"""
        aus, original, aktiv = [], os.path.lexists(self.in_("getauscht")), os.path.lexists(self.in_("eingesetzt"))
        for p in self.pfade:
            spaeter = self._ziel_anders(p) if aktiv and not original else []
            aus += [[x, "geändert" if original else "verworfen"] for x in self._anders(p) if x not in spaeter] + [[x, "geändert"] for x in spaeter]
        for nr in sorted(os.listdir(self.in_("zusatz"))) if os.path.isdir(self.in_("zusatz")) else []:
            aus += [[x, "entstanden"] for x, s, _, _ in d.alles(self.in_("zusatz", nr)) if not stat.S_ISDIR(s.st_mode)]
        return aus + [[x, "vorher"] for _, x in self.vorige()]

    def vorige(self):
        """[(Nummer, Pfad)]: Dateien in vorige/, die nicht genau so auch in sicher/ liegen"""
        aus = []
        for nr in sorted(os.listdir(self.in_("vorige")), key=int) if os.path.isdir(self.in_("vorige")) else []:
            for x, s, ab, n in d.alles(self.in_("vorige", nr)):
                if stat.S_ISREG(s.st_mode) or stat.S_ISLNK(s.st_mode):
                    try:
                        with d.darueber(self.in_("sicher", x)) as (c, m):
                            gut = os.stat(m, dir_fd=c, follow_symlinks=False).st_ino == s.st_ino or d.gleich(ab, n, c, m)
                    except (OSError, Problem):
                        gut = False
                    if not gut:
                        aus.append((nr, x))
        return aus

    def groesse(self, _=None):
        gesehen, summe = set(), 0
        for art in "sicher", "tausch", "zusatz", "vorige":
            for _, s, _, _ in d.alles(self.in_(art)):
                if stat.S_ISREG(s.st_mode) and s.st_ino not in gesehen:
                    gesehen.add(s.st_ino)
                    summe += s.st_blocks * 512
        return summe


def _oberhalb(k):
    t = k.split("/")
    return ["/".join(t[:i]) for i in range(1, len(t))]


class Vorgang:
    """protokoll: {zustand, richtung, ergebnis, grund, teile: {Name: {vor, ziel, fremd, zusatz}}}. ruf(Teil, Aufgabe, Angabe) führt eine Methode von Teil
    aus, bei Bedarf in einem anderen Prozess. merken(protokoll) schreibt es dauerhaft"""
    def __init__(self, protokoll, ruf, merken, sekunden=None):
        self.p, self.ruf, self.merken, self.frist = protokoll, ruf, merken, time.monotonic() + sekunden if sekunden else None

    def setzen(self, **neu):
        self.p.update(neu)
        self.merken(self.p)

    def laufen(self):
        """Bis zu einem Ergebnis, vom Anfang oder von da, wo es unterbrochen wurde. Schreibt ein Programm dazwischen, gibt es genau einen zweiten
        Versuch ganz von vorn, solange das Ziel dabei unberührt blieb"""
        p = self._einmal()
        if p["zustand"] == FERTIG and p["ergebnis"] == ZURUECK and p.get("abweichung") and not p.get("zweiter") and not any(b["zusatz"] for b in p["teile"].values()):
            self.setzen(zustand=VORBEREITET, zweiter=True, abweichung=False, ergebnis="", teile={n: {} for n in p["teile"]})
            self._einmal()
        return p

    def _einmal(self):
        p = self.p
        if p["zustand"] == VORBEREITET:
            try:
                teile = {n: self.ruf(n, "vorbereiten", max(0.001, self.frist - time.monotonic()) if self.frist else None) for n in p["teile"]}
            except (Problem, OSError) as x:
                self.setzen(zustand=FERTIG, ergebnis=ABGELEHNT, grund=d.fehlertext(x))
                return p
            self.setzen(zustand=LAEUFT, richtung="vor", grund="", teile=teile)
        if p["zustand"] == LAEUFT and p["richtung"] == "vor":
            try:
                for n, b in p["teile"].items():
                    self.ruf(n, "tauschen", b)
                for n, b in p["teile"].items():
                    anders = self.ruf(n, "vergleichen", b)
                    if anders:
                        raise Abweichung(txt("{0} hat sich während des Austauschs geändert.").format(anders))
                self.setzen(zustand=FERTIG, ergebnis=GELUNGEN)
                return p
            except (Problem, OSError) as x:
                self.setzen(zustand=LAEUFT, richtung="zurueck", grund=d.fehlertext(x), abweichung=isinstance(x, Abweichung))
        if p["zustand"] == LAEUFT:
            self._zurueck()
        return p

    def _zurueck(self):
        p = self.p
        try:
            for schritt, wo in (("ansehen", "fremd"), ("zuruecktauschen", "fremd"), ("aufheben_was", "zusatz")):
                for n in reversed(list(p["teile"])):
                    p["teile"][n][wo] = self.ruf(n, schritt, p["teile"][n])
                    self.merken(p)
            for n, b in p["teile"].items():
                self.ruf(n, "aufheben", b)
            self.setzen(zustand=FERTIG, ergebnis=ZURUECK)
        except (Problem, OSError) as x:
            self.setzen(zustand=REPARATUR, reparatur=d.fehlertext(x))

    def reparieren(self):
        """Noch ein Versuch, alles wie vorher zu machen"""
        self.setzen(zustand=LAEUFT, richtung="zurueck", zweiter=True)
        return self.laufen()
