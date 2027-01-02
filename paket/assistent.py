#!/usr/bin/env python3
"""Einrichtungsassistent.
  assistent.py fragen               fragt im Terminal und gibt den Plan als JSON aus (läuft als du)
  assistent.py sftp-fragen          fragt nur nach dem Zugang zu Storage Box oder eigenem Server
  assistent.py sftp-finger HOST PORT  zeigt den Fingerabdruck eines Servers
  assistent.py ausfuehren           führt einen Plan von stdin aus (root, über sicherung-verwalten)
  assistent.py rclone-pruefen NAME  prüft einen rclone-Zugang von stdin und gibt ihn bereinigt aus
Die Oberfläche baut denselben Plan mit ihrem eigenen Fenster. Ein Plan enthält, was gebraucht wird:
  {"passwort": TEXT, "quellen": [{"name", "pfad"}],
   "intern": {"art": "neu"|"setzen", "name", "wo", "quellen"},
   "extern": {"art": "neu"|"aufnehmen", "name", "wo", "quellen"},
   "rclone": {"name", "text"}, "sftp": {"host", "benutzer", "port", "finger", "passwort"}, "einstellen": {...}}      einstellen: siehe einstellen.py"""
import getpass
import json
import os
import re
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import benutzer as weitere_benutzer  # noqa: E402
from sprache import txt  # noqa: E402

VERWALTEN = "/usr/local/sbin/sicherung-verwalten"
# Diese Arten sind nur Hüllen um andere Zugänge oder kein Speicher im Netz
KEIN_ZIEL = {"alias", "crypt", "union", "combine", "chunker", "cache", "compress", "hasher", "local", "memory", "archive"}
VERBOTEN = {"ssh", "bearer_token_command", "password_command", "server_command", "metadata_mapper"}       # würden Programme starten
HETZNER = ".your-storagebox.de"
# Alle Storage Boxen melden sich mit demselben Schlüssel: docs.hetzner.com/storage/storage-box/general
HETZNER_FINGER = "SHA256:XqONwb1S0zuj5A1CDxpOSuD2hnAArV1A3wKY7Z3sdgM"
PASST = {"ext4", "xfs", "btrfs", "ntfs", "exfat", "vfat"}


def raus(text):
    sys.exit(txt("Abgebrochen: ") + text)


# --- Zugänge von rclone -----------------------------------------------------------------------------
def rclone_pruefen(name, text):
    """Genau ein Abschnitt mit einfachen Zeilen "schlüssel = wert"."""
    if not re.fullmatch(r"[\w.][\w. -]*", name, re.A):
        raus(txt("ungültiger Name des Zugangs"))
    werte, drin = {}, False
    for z in text.splitlines():
        z = z.strip()
        if not z or z[0] in "#;":
            continue
        if z.startswith("["):
            drin = z == f"[{name}]"
            continue
        k, trenner, w = z.partition("=")
        k = k.strip()
        if not drin:
            continue
        if not trenner or not re.fullmatch(r"[a-z0-9_]+", k):
            raus(txt("Der rclone-Zugang sieht unerwartet aus"))
        werte[k] = w.strip()
    if "type" not in werte:
        raus(txt("Einen rclone-Zugang namens {0} gibt es nicht (oder rclone.conf ist mit einem Passwort verschlüsselt)").format(name))
    if werte["type"] in KEIN_ZIEL:
        raus(txt("Ein Zugang der Art „{0}“ geht nicht direkt. Bitte den eigentlichen Zugang dahinter nehmen").format(werte['type']))
    if VERBOTEN & werte.keys():
        raus(txt("Der rclone-Zugang startet eigene Programme, das ist hier nicht erlaubt"))
    return f"[{name}]\n" + "".join(f"{k} = {w}\n" for k, w in werte.items())


# --- Zugänge über SFTP --------------------------------------------------------------------------------
def sftp_fehlt(host, benutzer):
    if not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9._-]*", benutzer):
        return txt("Bitte den Benutzer eingeben, bei Hetzner zum Beispiel u123456.")
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9.-]*", host):
        return txt("Bitte die Adresse des Servers eingeben.")
    return ""


def ist_hetzner(host):
    return host.lower().endswith(HETZNER)


def sftp_bekannt(host, finger):
    return ist_hetzner(host) and finger == HETZNER_FINGER


def sftp_finger(host, port):
    """Fingerabdruck des Servers. Braucht keine Rechte und meldet sich nirgends an."""
    if sftp_fehlt(host, "x") or not re.fullmatch(r"[0-9]{1,5}", port):
        raus(txt("Bitte die Adresse des Servers eingeben."))
    aus = subprocess.run(["ssh-keyscan", "-T", "15", "-p", port, "-t", "ed25519", host], capture_output=True, text=True, check=False).stdout
    zeile = next((z for z in aus.splitlines() if " ssh-ed25519 " in z and not z.startswith("#")), "")
    aus = subprocess.run(["ssh-keygen", "-lf", "-"], input=zeile + "\n", capture_output=True, text=True, check=False).stdout if zeile else ""
    m = re.search(r"SHA256:[A-Za-z0-9+/]{43}", aus)
    if not m:
        raus(txt("{0} antwortet nicht auf Port {1}").format(host, port) + ("\n" + txt(
            "In der Hetzner-Konsole müssen für die Storage Box SSH und die externe Erreichbarkeit eingeschaltet sein. "
            "Danach dauert es ein paar Minuten.") if ist_hetzner(host) else ""))
    return m[0]


# --- Plan ausführen (root) ----------------------------------------------------------------------------
def ausfuehren():
    try:
        plan = json.loads(sys.stdin.read(2_000_000))
        erlaubt = {"passwort", "quellen", "intern", "extern", "rclone", "sftp", "einstellen", "benutzer", "ohne_benutzer"}
        if not isinstance(plan, dict) or not set(plan) <= erlaubt:
            raise ValueError
        schritte = []
        if plan.get("passwort"):
            if "\n" in plan["passwort"]:
                raise ValueError
            schritte.append((txt("restic-Passwort"), ["passwort-setzen"], plan["passwort"] + "\n"))
        for q in plan.get("quellen") or []:
            schritte.append((txt("Ordner {0}").format(q['name']), ["ordner-neu", q["name"], q["pfad"]], ""))
        for wo, befehle in (("intern", {"neu": "intern-neu", "setzen": "intern-setzen"}),
                            ("extern", {"neu": "platte-neu", "aufnehmen": "platte-aufnehmen"})):
            p = plan.get(wo)
            if p:
                schritte.append((txt("{0} Platte {1}").format(txt('Interne') if wo == 'intern' else txt('Externe'), p['name']),
                                 [befehle[p["art"]], p["name"], p["wo"], *p["quellen"]], ""))
        if plan.get("rclone"):
            schritte.append((txt("Zugang zur Cloud"), ["rclone-speichern", plan["rclone"]["name"]], plan["rclone"]["text"]))
        if plan.get("sftp"):
            s = plan["sftp"]
            if "\n" in s["passwort"]:
                raise ValueError
            schritte.append((txt("Zugang zur Cloud"), ["sftp-einrichten", s["host"], s["benutzer"], s["port"], s["finger"]], s["passwort"] + "\n"))
        if plan.get("einstellen"):
            schritte.append((txt("Einstellungen"), ["einstellen"], json.dumps(plan["einstellen"])))
            if plan.get("sftp"):        # passt das Passwort zu einem Archiv, das dort schon liegt?
                schritte.append((txt("Probe der Verbindung"), ["abfrage", "cloud-test"], ""))
        # zuletzt, denn sie kommen auf jedes Ziel, auf dem auch das eigene Home liegt
        for b in plan.get("benutzer") or []:
            schritte.append((txt("Benutzer {0}").format(b), ["benutzer-neu", b], ""))
        for b in plan.get("ohne_benutzer") or []:
            schritte.append((txt("Benutzer {0}").format(b), ["benutzer-ohne", b], ""))
        if any(not isinstance(a, str) for _, b, _ in schritte for a in b):
            raise ValueError
    except (ValueError, KeyError, TypeError):
        raus(txt("unlesbarer Plan"))
    for was, befehl, eingabe in schritte:
        print(f"{was} ...", flush=True)
        p = subprocess.run([VERWALTEN, *befehl], input=eingabe, text=True, check=False)
        if p.returncode:
            sys.exit(txt("{0}: Das hat nicht geklappt. Alles davor ist erledigt, der Rest noch nicht.").format(was))
    print(txt("Alles eingerichtet."))


# --- Was es gibt (auch für die Oberfläche) -------------------------------------------------------------
def platten():
    """Alle Platten mit ihren Partitionen: [{pfad, name, groesse, serie, usb, system, leer, teile: [...]}]"""
    # Ohne NAME gäbe lsblk eine flache Liste aus, und jede Platte sähe leer und unbenutzt aus
    aus = subprocess.run(["lsblk", "-Jbo", "NAME,PATH,SIZE,TYPE,FSTYPE,LABEL,PARTUUID,MOUNTPOINTS,MODEL,SERIAL,TRAN,HOTPLUG"],
                         capture_output=True, text=True, check=False).stdout
    liste = []
    for d in json.loads(aus or '{"blockdevices": []}')["blockdevices"]:
        if d["type"] != "disk" or not d["size"] or re.match(r"/dev/(zram|loop|ram|nbd)", d["path"]):
            continue
        teile = []

        def orte(k):
            return [m for m in k.get("mountpoints") or [] if m] + [m for u in k.get("children") or [] for m in orte(u)]

        for t in d.get("children") or []:
            if t["type"] == "part":
                teile.append({"pfad": t["path"], "groesse": t["size"], "art": t["fstype"] or "", "name": t["label"] or "",
                              "partuuid": t["partuuid"] or "", "orte": orte(t)})
        alle = orte(d)
        liste.append({"pfad": d["path"], "name": (d["model"] or "").strip() or d["path"], "groesse": d["size"],
                      "serie": (d["serial"] or "").strip(), "usb": d["tran"] == "usb" or bool(d["hotplug"]),
                      "system": any(o in ("/", "/boot", "/boot/efi", "/var", "/home", "[SWAP]") for o in alle),
                      "benutzt": bool(alle), "leer": not d["fstype"] and not any(t["art"] for t in teile), "art": d["fstype"] or "", "teile": teile})
    return liste


def warum_nicht(d):
    """Warum sich keine Partition der Platte so benutzen lässt, wie sie ist ("" = geht oder ist leer)"""
    if any(t["partuuid"] and t["groesse"] >= 1e9 and (t["art"] in PASST or not t["art"]) for t in d["teile"]):
        return ""
    if d["art"] or not d["teile"]:
        return (txt("das Dateisystem ({0}) liegt ohne Partition direkt auf der Platte").format(d['art']) if d["art"]
                else txt("keine Partition zu erkennen: leer, oder ganz mit VeraCrypt verschlüsselt"))
    arten = sorted({t["art"] for t in d["teile"] if t["art"] and t["art"] not in PASST})
    namen = {"crypto_LUKS": txt("LUKS-Verschlüsselung")}
    if arten:
        return ", ".join(namen.get(a, a) for a in arten) + txt(" wird nicht unterstützt, möglich sind ext4, xfs, btrfs, NTFS, exFAT und FAT32")
    return txt("keine Partition ist groß genug oder eindeutig zu erkennen")


def eigene_laufwerke():
    """Eingehängte Laufwerke außer der Systemplatte, auf denen ein Archiv liegen könnte (auch VeraCrypt)"""
    aus = subprocess.run(["findmnt", "-Jbo", "TARGET,FSTYPE,SIZE,AVAIL,SOURCE", "--real", "--list"],
                         capture_output=True, text=True, check=False).stdout
    return [m for m in json.loads(aus or '{"filesystems": []}')["filesystems"]
            if m["fstype"] in ("ext4", "xfs", "btrfs", "exfat", "ntfs3", "fuseblk")
            and re.match(r"/(mnt|srv|data|daten|media/[^/]+$)", m["target"])]


def hat_akku():
    for p in os.listdir("/sys/class/power_supply") if os.path.isdir("/sys/class/power_supply") else []:
        ort = f"/sys/class/power_supply/{p}/"
        try:
            with open(ort + "type", encoding="ascii") as f:
                if f.read().strip() != "Battery":
                    continue
            if os.path.exists(ort + "scope"):
                with open(ort + "scope", encoding="ascii") as f:
                    if f.read().strip() == "Device":
                        continue
            return True
        except OSError:
            continue
    return False


def rclone_zugaenge():
    """[(Name, Art)] der Zugänge, die sich als Ziel eignen"""
    try:
        aus = subprocess.run(["rclone", "listremotes", "--long"], capture_output=True, text=True, check=False,
                             stdin=subprocess.DEVNULL, timeout=20).stdout
    except (OSError, subprocess.TimeoutExpired):
        return []
    zeilen = (re.fullmatch(r"(.+):\s+(\S+)", z.strip()) for z in aus.splitlines())
    return [(m[1], m[2]) for m in zeilen if m and m[2] not in KEIN_ZIEL]


def menge(n):
    return f"{n / 1000**4:.1f} TB".replace(".", txt(",")) if n >= 1000**4 else f"{n / 1000**3:.0f} GB"


# --- Fragen im Terminal ---------------------------------------------------------------------------------
def fragen(nur_sftp=False):
    tty = open("/dev/tty", "r+b", buffering=0)      # noqa: SIM115  stdout gehört dem Plan

    def sagen(text=""):
        tty.write((text + "\n").encode())

    def frage(text, vorgabe=""):
        tty.write((text + (f" [{vorgabe}]" if vorgabe else "") + ": ").encode())
        z = b""
        while not z.endswith(b"\n"):
            b = tty.read(1)
            if not b:
                raus(txt("keine Eingabe"))
            z += b
        return z.decode("utf-8", "replace").strip() or vorgabe

    def ja(text, vorgabe="n"):
        return frage(text + txt(" (j/n)"), txt("j") if vorgabe == "j" else txt("n")).lower().startswith(txt("j"))

    def waehlen(text, liste):
        for i, z in enumerate(liste, 1):
            sagen(f"  {i}) {z}")
        while True:
            a = frage(text + txt(" (Nummer, leer = zurück)"))
            if not a:
                return None
            if a.isdigit() and 1 <= int(a) <= len(liste):
                return int(a) - 1

    def name(text, vorgabe, belegt):
        while True:
            n = frage(text, vorgabe)
            if re.fullmatch(r"[A-Za-z0-9]+", n) and n not in belegt:
                return n
            sagen(txt("Bitte nur Buchstaben und Ziffern, und keinen Namen doppelt."))

    def sftp(hetzner):
        """Zugang erfragen und in den Plan legen. Geändert wird noch nichts."""
        benutzer = frage(txt("Benutzer, zum Beispiel u123456") if hetzner else txt("Benutzer"))
        host = frage(txt("Server"), benutzer + HETZNER if hetzner else "")
        port = frage(txt("Port"), "23" if hetzner else "22")
        if sftp_fehlt(host, benutzer):
            sagen(sftp_fehlt(host, benutzer))
            return
        try:
            finger = sftp_finger(host, port)
        except SystemExit as x:         # nicht erreichbar: zurück zur Auswahl statt alles Eingegebene zu verlieren
            sagen(str(x))
            return
        if sftp_bekannt(host, finger):
            sagen(txt("✅ Der Server ist eine echte Storage Box von Hetzner."))
        else:
            sagen(txt("Der Server meldet sich mit dem Fingerabdruck\n  {0}").format(finger))
            if ist_hetzner(host):
                sagen(txt("⚠️ Das ist NICHT der Fingerabdruck, den Hetzner veröffentlicht. Bitte nur weitermachen, wenn er in Hetzners Anleitung steht."))
            if not ja(txt("Stimmt er mit dem überein, den dein Anbieter nennt oder der auf dem Server angezeigt wird?")):
                return
        sagen(txt("Das Passwort des Anbieters wird einmal gebraucht, um den Schlüssel der Sicherung dort zu hinterlegen. Es wird nicht gespeichert."))
        wort = getpass.getpass(txt("Passwort des Anbieters (leer = Schlüssel ist schon hinterlegt): "))
        ordner = frage(txt("Ordner in der Cloud"), "restic-archiv")
        if not re.fullmatch(r"[\w./-]+", ordner, re.A):
            sagen(txt("Bitte einen einfachen Ordnernamen ohne Leerzeichen eingeben."))
            return
        plan["sftp"] = {"host": host, "benutzer": benutzer, "port": port, "finger": finger, "passwort": wort}
        conf["CLOUD_ARCHIV"], zeitplan["CLOUD"] = "sftp:storagebox:" + ordner, "ja"

    plan, namen = {}, ["home"]
    conf, zeitplan, listen = {}, {}, {}
    if nur_sftp:
        w = waehlen(txt("Wohin?"), [txt("Hetzner Storage Box"), txt("Eigener Server (SFTP)")])
        if w is not None:
            sftp(w == 0)
        if "sftp" not in plan:
            raus(txt("nichts geändert"))
        json.dump({**plan, "einstellen": {"conf": conf, "zeitplan": zeitplan}}, sys.stdout, ensure_ascii=False)
        return
    sagen(txt("Restwell einrichten. Es wird nichts geändert, bevor du am Ende zustimmst.\n"))
    sagen(txt("1. Was sichern?\nDein Home-Ordner ist immer dabei, ebenso Systemeinstellungen und Paketlisten."))
    plan["quellen"] = []
    import etappen       # erst hier: ausfuehren() läuft als root und braucht es nicht

    def ordner_dazu(pfad):
        n = name(txt("Kurzer Name dafür"), re.sub(r"[^A-Za-z0-9]", "", os.path.basename(pfad)) or "ordner",
                 [*namen, "h", "intern", "cloud", "container", "ausnahmen", "system", "bericht"])
        namen.append(n)
        plan["quellen"].append({"name": n, "pfad": pfad})
    for pfad in etappen.abgetrennt(os.path.realpath(os.path.expanduser("~"))):
        sagen(txt("{0} liegt in deinem Home, ist aber ein eigenes Laufwerk oder ein abgetrennter Bereich (Btrfs-Unterlaufwerk). Von selbst wird es nicht gesichert.").format(pfad))
        if ja(txt("Mitsichern?"), "j"):
            ordner_dazu(pfad)
    while ja(txt("Noch einen Ordner außerhalb davon sichern?")):
        pfad = os.path.realpath(os.path.expanduser(frage(txt("Ordner"))))
        if not os.path.isdir(pfad):
            sagen(txt("Den Ordner gibt es nicht."))
            continue
        ordner_dazu(pfad)

    for b in weitere_benutzer.liste():
        if b["lage"] == "offen":
            sagen(txt("Auf diesem Rechner gibt es auch {0}. Wer das restic-Passwort kennt, kann alle gesicherten Dateien lesen, auch die der anderen. "
                      "Sprich es am besten vorher ab.").format(b["voll"] or b["name"]))
            plan.setdefault("benutzer" if ja(txt("{0} mitsichern?").format(b["name"])) else "ohne_benutzer", []).append(b["name"])

    sagen(txt("\n2. Wohin? Du kannst mehreres kombinieren, eins genügt. Am sichersten sind zwei verschiedene."))
    serien = []

    def platte(intern):
        punkte = []
        for d in platten():
            if d["system"]:
                continue
            for t in d["teile"] if intern or d["pfad"].startswith("/dev/sd") else []:
                if t["partuuid"] and (t["art"] in PASST or not t["art"]) and not (intern and not t["art"]):
                    art = t["art"] or txt("kein Dateisystem zu erkennen, vielleicht VeraCrypt")
                    if intern and any(not o.startswith(("/run/media/", "/media/")) for o in t["orte"]):
                        continue
                    punkte.append((txt("{0}, Partition {1} {2} ({3}): so benutzen, wie sie ist").format(d['name'], menge(t['groesse']), t['name'], art),
                                   "setzen" if intern else "aufnehmen", t["partuuid"], d))
            if (intern or d["pfad"].startswith("/dev/sd")) and warum_nicht(d):
                sagen(txt("{0}, {1}: lässt sich nicht so benutzen, wie sie ist ({2}).").format(d['name'], menge(d['groesse']), warum_nicht(d)))
            if d["serie"] and not d["benutzt"] and d["serie"] not in serien and (intern or d["pfad"].startswith("/dev/sd")):
                punkte.append((txt("{0}, {1}, Seriennummer {2}: ganz neu formatieren, LÖSCHT ALLES DARAUF").format(d['name'], menge(d['groesse']), d['serie']),
                               "neu", d["serie"], d))
        if intern:
            for m in eigene_laufwerke():
                punkte.append((txt("Laufwerk unter {0}, {1} frei (auch VeraCrypt)").format(m['target'], menge(m['avail'])), "setzen", m["target"], None))
            punkte.append((txt("auf der Systemplatte selbst (hilft gegen Versehen, nicht gegen einen Plattendefekt)"), "setzen", "system", None))
        if not punkte:
            sagen(txt("Keine passende Platte gefunden. Bitte anstecken und noch einmal versuchen."))
            return None
        w = waehlen(txt("Welche?"), [p[0] for p in punkte])
        if w is None:
            return None
        _, art, wo, d = punkte[w]
        if intern and art == "setzen" and d:
            sagen(txt("Es wird nichts gelöscht. Liegen dort eigene Dateien, findest du sie danach unter /mnt, nur der Archivordner ist gesperrt."))
        if art == "neu":
            if d["leer"]:
                sagen(txt("ACHTUNG: Auf dieser Platte ist kein Dateisystem zu erkennen. Sie kann leer sein,\n"
                      "genauso sieht aber eine mit VeraCrypt verschlüsselte Platte voller Daten aus!"))
            if frage(txt("ALLES auf {0} wird unwiderruflich gelöscht. Zur Bestätigung die Seriennummer eintippen").format(d['name'])) != wo:
                sagen(txt("Stimmt nicht überein, die Platte bleibt, wie sie ist."))
                return None
            serien.append(wo)
        belegt = [*namen, "h", "cloud", "bericht", (plan.get("intern") or {}).get("name", "intern")]
        n = "intern" if intern else name(txt("Name für die Platte"), "extern", belegt)
        return {"art": art, "name": n, "wo": wo, "quellen": list(namen)}

    while not (plan.get("extern") or plan.get("intern") or conf.get("CLOUD_ARCHIV")):
        if ja(txt("Auf eine externe Platte sichern? Schützt auch bei Defekt und Trojanern, wenn sie danach ausgesteckt ist."), "j"):
            plan["extern"] = platte(False)
        if ja(txt("Täglich auf eine interne Platte sichern? Damit kommst du an frühere Fassungen deiner Dateien und\n"
              "wirst jeden Tag vor Trojanern gewarnt. Ersetzt keine externe Sicherung.")):
            plan["intern"] = platte(True)
        if ja(txt("In die Cloud sichern? Läuft von selbst und schützt auch bei Brand und Diebstahl.")):
            zugaenge = rclone_zugaenge()
            w = waehlen(txt("Wohin?"), [txt("Hetzner Storage Box"), txt("Eigener Server (SFTP)"), *(f"{n} ({a})" for n, a in zugaenge)])
            if w is not None and w < 2:
                sftp(w == 0)
            elif w is not None:
                n = zugaenge[w - 2][0]
                p = subprocess.run(["rclone", "config", "show", n], capture_output=True, text=True, check=False)
                plan["rclone"] = {"name": n, "text": rclone_pruefen(n, "" if p.returncode else p.stdout)}
                conf["CLOUD_ARCHIV"] = f"rclone:{n}:{frage(txt('Ordner in der Cloud'), 'restic-archiv')}"
                zeitplan["CLOUD"] = "ja"
            if conf.get("CLOUD_ARCHIV"):
                if ja(txt("Das ganze Home hochladen? Sonst nur Dokumente und Bilder, später änderbar")):
                    listen["cloud.txt"] = os.path.expanduser("~") + "\n"
            if not zugaenge:
                sagen(txt("Google Drive: Das geht später in der Oberfläche oder mit \"sicherung.sh rclone-neu\"."))
        if not (plan.get("extern") or plan.get("intern") or conf.get("CLOUD_ARCHIV")):
            sagen(txt("Mindestens ein Ziel ist nötig."))

    akku = hat_akku()
    zeitplan["TAEGLICH"] = "ja"
    if akku:
        sagen(txt("\nDein Gerät hat einen Akku: Es wird nicht zum Sichern geweckt. Verpasstes wird beim nächsten Start nachgeholt."))
        if conf.get("CLOUD_ARCHIV"):
            conf["CLOUD_AKKU"] = "ja" if ja(txt("Auch im Akkubetrieb in die Cloud hochladen?")) else "nein"
            conf["CLOUD_GETAKTET"] = "ja" if ja(txt("Auch in getakteten Netzen, zum Beispiel über das Handy?")) else "nein"
    else:
        zeitplan["WECKEN"] = "ja" if ja(txt("\nNachts zum Sichern aus dem Standby aufwachen und danach wieder schlafen?")) else "nein"
    if not os.path.exists("/etc/sicherung/passwort"):
        sagen(txt("\n3. Passwort\nDamit werden alle Sicherungen verschlüsselt. OHNE dieses Passwort sind sie verloren, niemand kann\n"
              "es zurücksetzen. Schreib es auf und bewahre es außerhalb dieses Rechners auf."))
        import passwort as pw       # erst hier: ausfuehren() läuft als root und braucht es nicht
        fertig, a = False, ""
        if ja(txt("Soll ich dir ein sicheres Passwort vorschlagen?"), "j"):
            a = pw.vorschlag()
            sagen(txt("\n    {0}\n\nSchreib es ab, mit den Punkten.").format(a))
            if pw.drucker_da() and ja(txt("Zusätzlich ein Notfallblatt drucken? ") + pw.DRUCK_HINWEIS):
                ziele = [txt("{0} „{1}“, Ordner restic-archiv").format(t, plan[k]['name']) for k, t in (("extern", txt("Externe Platte")), ("intern", txt("Interne Platte"))) if plan.get(k)]
                if conf.get("CLOUD_ARCHIV"):
                    s = plan.get("sftp")
                    ziele.append(txt("Cloud: {0}@{1}, Port {2}, Ordner {3}").format(s["benutzer"], s["host"], s["port"], conf["CLOUD_ARCHIV"].split(":", 2)[2]) if s else
                                 txt("Cloud: {0}. Konto: ______________________________").format(conf['CLOUD_ARCHIV']))
                sagen(txt("An den Drucker geschickt.") if pw.drucken(a, ziele) else txt("Das hat nicht geklappt, bitte abschreiben."))
            while not fertig:
                b = getpass.getpass(txt("Zur Kontrolle vom Zettel abtippen (leer = doch ein eigenes): "))
                if not b:
                    break
                fertig = a == b
                if not fertig:
                    sagen(txt("Das stimmt nicht überein. Bitte den Zettel mit dem Passwort oben vergleichen."))
        while not fertig:
            a = getpass.getpass(txt("Passwort: "))
            fertig = bool(a) and a == getpass.getpass(txt("Wiederholen: "))
            if not fertig:
                sagen(txt("Leer oder nicht gleich, bitte noch einmal."))
        plan["passwort"] = a
    plan["einstellen"] = {"conf": conf, "zeitplan": zeitplan, "listen": listen}

    sagen(txt("\nZusammenfassung"))
    sagen(txt("  Gesichert werden: ") + ", ".join(namen))
    for k, t in (("extern", txt("Externe Platte")), ("intern", txt("Interne Platte"))):
        if plan.get(k):
            sagen(f"  {t}: {plan[k]['name']}" + (txt(" (wird jetzt formatiert)") if plan[k]["art"] == "neu" else ""))
    if conf.get("CLOUD_ARCHIV"):
        sagen(txt("  Cloud: ") + (plan["sftp"]["host"] if plan.get("sftp") else conf["CLOUD_ARCHIV"]))
    if not ja(txt("So einrichten?"), "j"):
        raus(txt("nichts geändert"))
    json.dump({k: w for k, w in plan.items() if w}, sys.stdout, ensure_ascii=False)


if __name__ == "__main__":
    was = sys.argv[1] if len(sys.argv) > 1 else ""
    if was == "fragen":
        fragen()
    elif was == "sftp-fragen":
        fragen(nur_sftp=True)
    elif was == "sftp-finger" and len(sys.argv) == 4:
        print(sftp_finger(sys.argv[2], sys.argv[3]))
    elif was == "ausfuehren" and os.getuid() == 0:
        ausfuehren()
    elif was == "rclone-pruefen" and len(sys.argv) == 3:
        sys.stdout.write(rclone_pruefen(sys.argv[2], sys.stdin.read(200_000)))
    else:
        raus(__doc__)
