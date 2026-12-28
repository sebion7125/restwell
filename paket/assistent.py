#!/usr/bin/env python3
"""Einrichtungsassistent.
  assistent.py fragen               fragt im Terminal und gibt den Plan als JSON aus (läuft als du)
  assistent.py ausfuehren           führt einen Plan von stdin aus (root, über sicherung-verwalten)
  assistent.py rclone-pruefen NAME  prüft einen rclone-Zugang von stdin und gibt ihn bereinigt aus
Die Oberfläche baut denselben Plan mit ihrem eigenen Fenster. Ein Plan enthält, was gebraucht wird:
  {"passwort": TEXT, "quellen": [{"name", "pfad"}],
   "intern": {"art": "neu"|"setzen", "name", "wo", "quellen"},
   "extern": {"art": "neu"|"aufnehmen", "name", "wo", "quellen"},
   "rclone": {"name", "text"}, "einstellen": {...}}      einstellen: siehe einstellen.py"""
import getpass
import json
import os
import re
import subprocess
import sys

VERWALTEN = "/usr/local/sbin/sicherung-verwalten"
# Diese Arten sind nur Hüllen um andere Zugänge oder kein Speicher im Netz
KEIN_ZIEL = {"alias", "crypt", "union", "combine", "chunker", "cache", "compress", "hasher", "local", "memory", "archive"}
VERBOTEN = {"ssh", "bearer_token_command", "password_command", "server_command", "metadata_mapper"}       # würden Programme starten
PASST = {"ext4", "xfs", "btrfs", "ntfs", "exfat", "vfat"}


def raus(text):
    sys.exit("Abgebrochen: " + text)


# --- Zugänge von rclone -----------------------------------------------------------------------------
def rclone_pruefen(name, text):
    """Genau ein Abschnitt mit einfachen Zeilen "schlüssel = wert"."""
    if not re.fullmatch(r"[\w.][\w. -]*", name, re.A):
        raus("ungültiger Name des Zugangs")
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
            raus("Der rclone-Zugang sieht unerwartet aus")
        werte[k] = w.strip()
    if "type" not in werte:
        raus(f"Einen rclone-Zugang namens {name} gibt es nicht (oder rclone.conf ist mit einem Passwort verschlüsselt)")
    if werte["type"] in KEIN_ZIEL:
        raus(f"Ein Zugang der Art „{werte['type']}“ geht nicht direkt. Bitte den eigentlichen Zugang dahinter nehmen")
    if VERBOTEN & werte.keys():
        raus("Der rclone-Zugang startet eigene Programme, das ist hier nicht erlaubt")
    return f"[{name}]\n" + "".join(f"{k} = {w}\n" for k, w in werte.items())


# --- Plan ausführen (root) ----------------------------------------------------------------------------
def ausfuehren():
    try:
        plan = json.loads(sys.stdin.read(2_000_000))
        erlaubt = {"passwort", "quellen", "intern", "extern", "rclone", "einstellen"}
        if not isinstance(plan, dict) or not set(plan) <= erlaubt:
            raise ValueError
        schritte = []
        if plan.get("passwort"):
            if "\n" in plan["passwort"]:
                raise ValueError
            schritte.append(("restic-Passwort", ["passwort-setzen"], plan["passwort"] + "\n"))
        for q in plan.get("quellen") or []:
            schritte.append((f"Ordner {q['name']}", ["ordner-neu", q["name"], q["pfad"]], ""))
        for wo, befehle in (("intern", {"neu": "intern-neu", "setzen": "intern-setzen"}),
                            ("extern", {"neu": "platte-neu", "aufnehmen": "platte-aufnehmen"})):
            p = plan.get(wo)
            if p:
                schritte.append((f"{'Interne' if wo == 'intern' else 'Externe'} Platte {p['name']}",
                                 [befehle[p["art"]], p["name"], p["wo"], *p["quellen"]], ""))
        if plan.get("rclone"):
            schritte.append(("Zugang zur Cloud", ["rclone-speichern", plan["rclone"]["name"]], plan["rclone"]["text"]))
        if plan.get("einstellen"):
            schritte.append(("Einstellungen", ["einstellen"], json.dumps(plan["einstellen"])))
        if any(not isinstance(a, str) for _, b, _ in schritte for a in b):
            raise ValueError
    except (ValueError, KeyError, TypeError):
        raus("unlesbarer Plan")
    for was, befehl, eingabe in schritte:
        print(f"{was} ...", flush=True)
        p = subprocess.run([VERWALTEN, *befehl], input=eingabe, text=True, check=False)
        if p.returncode:
            sys.exit(f"{was}: Das hat nicht geklappt. Alles davor ist erledigt, der Rest noch nicht.")
    print("Alles eingerichtet.")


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
        return (f"das Dateisystem ({d['art']}) liegt ohne Partition direkt auf der Platte" if d["art"]
                else "keine Partition zu erkennen: leer, oder ganz mit VeraCrypt verschlüsselt")
    arten = sorted({t["art"] for t in d["teile"] if t["art"] and t["art"] not in PASST})
    namen = {"crypto_LUKS": "LUKS-Verschlüsselung"}
    if arten:
        return ", ".join(namen.get(a, a) for a in arten) + " wird nicht unterstützt, möglich sind ext4, xfs, btrfs, NTFS, exFAT und FAT32"
    return "keine Partition ist groß genug oder eindeutig zu erkennen"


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
    return f"{n / 1000**4:.1f} TB".replace(".", ",") if n >= 1000**4 else f"{n / 1000**3:.0f} GB"


# --- Fragen im Terminal ---------------------------------------------------------------------------------
def fragen():
    tty = open("/dev/tty", "r+b", buffering=0)      # noqa: SIM115  stdout gehört dem Plan

    def sagen(text=""):
        tty.write((text + "\n").encode())

    def frage(text, vorgabe=""):
        tty.write((text + (f" [{vorgabe}]" if vorgabe else "") + ": ").encode())
        z = b""
        while not z.endswith(b"\n"):
            b = tty.read(1)
            if not b:
                raus("keine Eingabe")
            z += b
        return z.decode("utf-8", "replace").strip() or vorgabe

    def ja(text, vorgabe="n"):
        return frage(text + " (j/n)", vorgabe).lower().startswith("j")

    def waehlen(text, liste):
        for i, z in enumerate(liste, 1):
            sagen(f"  {i}) {z}")
        while True:
            a = frage(text + " (Nummer, leer = zurück)")
            if not a:
                return None
            if a.isdigit() and 1 <= int(a) <= len(liste):
                return int(a) - 1

    def name(text, vorgabe, belegt):
        while True:
            n = frage(text, vorgabe)
            if re.fullmatch(r"[A-Za-z0-9]+", n) and n not in belegt:
                return n
            sagen("Bitte nur Buchstaben und Ziffern, und keinen Namen doppelt.")

    plan, namen = {}, ["home"]
    sagen("Restwell einrichten. Es wird nichts geändert, bevor du am Ende zustimmst.\n")
    sagen("1. Was sichern?\nDein Home-Ordner ist immer dabei, ebenso Systemeinstellungen und Paketlisten.")
    plan["quellen"] = []
    while ja("Noch einen Ordner außerhalb davon sichern?"):
        pfad = os.path.realpath(os.path.expanduser(frage("Ordner")))
        if not os.path.isdir(pfad):
            sagen("Den Ordner gibt es nicht.")
            continue
        n = name("Kurzer Name dafür", re.sub(r"[^A-Za-z0-9]", "", os.path.basename(pfad)) or "ordner",
                 [*namen, "h", "intern", "cloud", "container", "ausnahmen", "system", "bericht"])
        namen.append(n)
        plan["quellen"].append({"name": n, "pfad": pfad})

    sagen("\n2. Wohin? Du kannst mehreres kombinieren, eins genügt. Am sichersten sind zwei verschiedene.")
    serien = []

    def platte(intern):
        punkte = []
        for d in platten():
            if d["system"]:
                continue
            for t in d["teile"] if intern or d["pfad"].startswith("/dev/sd") else []:
                if t["partuuid"] and (t["art"] in PASST or not t["art"]) and not (intern and not t["art"]):
                    art = t["art"] or "kein Dateisystem zu erkennen, vielleicht VeraCrypt"
                    if intern and any(not o.startswith(("/run/media/", "/media/")) for o in t["orte"]):
                        continue
                    punkte.append((f"{d['name']}, Partition {menge(t['groesse'])} {t['name']} ({art}): so benutzen, wie sie ist",
                                   "setzen" if intern else "aufnehmen", t["partuuid"], d))
            if (intern or d["pfad"].startswith("/dev/sd")) and warum_nicht(d):
                sagen(f"{d['name']}, {menge(d['groesse'])}: lässt sich nicht so benutzen, wie sie ist ({warum_nicht(d)}).")
            if d["serie"] and not d["benutzt"] and d["serie"] not in serien and (intern or d["pfad"].startswith("/dev/sd")):
                punkte.append((f"{d['name']}, {menge(d['groesse'])}, Seriennummer {d['serie']}: ganz neu formatieren, LÖSCHT ALLES DARAUF",
                               "neu", d["serie"], d))
        if intern:
            for m in eigene_laufwerke():
                punkte.append((f"Laufwerk unter {m['target']}, {menge(m['avail'])} frei (auch VeraCrypt)", "setzen", m["target"], None))
            punkte.append(("auf der Systemplatte selbst (hilft gegen Versehen, nicht gegen einen Plattendefekt)", "setzen", "system", None))
        if not punkte:
            sagen("Keine passende Platte gefunden. Bitte anstecken und noch einmal versuchen.")
            return None
        w = waehlen("Welche?", [p[0] for p in punkte])
        if w is None:
            return None
        _, art, wo, d = punkte[w]
        if intern and art == "setzen" and d:
            sagen("Es wird nichts gelöscht. Liegen dort eigene Dateien, findest du sie danach unter /mnt, nur der Archivordner ist gesperrt.")
        if art == "neu":
            if d["leer"]:
                sagen("ACHTUNG: Auf dieser Platte ist kein Dateisystem zu erkennen. Sie kann leer sein,\n"
                      "genauso sieht aber eine mit VeraCrypt verschlüsselte Platte voller Daten aus!")
            if frage(f"ALLES auf {d['name']} wird unwiderruflich gelöscht. Zur Bestätigung die Seriennummer eintippen") != wo:
                sagen("Stimmt nicht überein, die Platte bleibt, wie sie ist.")
                return None
            serien.append(wo)
        belegt = [*namen, "h", "cloud", "bericht", (plan.get("intern") or {}).get("name", "intern")]
        n = "intern" if intern else name("Name für die Platte", "extern", belegt)
        return {"art": art, "name": n, "wo": wo, "quellen": list(namen)}

    conf, zeitplan, listen = {}, {}, {}
    while not (plan.get("extern") or plan.get("intern") or conf.get("CLOUD_ARCHIV")):
        if ja("Auf eine externe Platte sichern? Schützt auch bei Defekt und Trojanern, wenn sie danach ausgesteckt ist.", "j"):
            plan["extern"] = platte(False)
        if ja("Täglich auf eine interne Platte sichern? Damit kommst du an frühere Fassungen deiner Dateien und\n"
              "wirst jeden Tag vor Trojanern gewarnt. Ersetzt keine externe Sicherung."):
            plan["intern"] = platte(True)
        zugaenge = rclone_zugaenge()
        if zugaenge and ja("In die Cloud sichern? Gefunden: " + ", ".join(f"{n} ({a})" for n, a in zugaenge)):
            w = waehlen("Welcher Zugang?", [f"{n} ({a})" for n, a in zugaenge]) if len(zugaenge) > 1 else 0
            if w is not None:
                n = zugaenge[w][0]
                text = subprocess.run(["rclone", "config", "show", n], capture_output=True, text=True, check=False).stdout
                plan["rclone"] = {"name": n, "text": rclone_pruefen(n, text)}
                conf["CLOUD_ARCHIV"] = f"rclone:{n}:{frage('Ordner in der Cloud', 'restic-archiv')}"
                zeitplan["CLOUD"] = "ja"
                if ja("Das ganze Home hochladen? Sonst nur Dokumente und Bilder, später änderbar"):
                    listen["cloud.txt"] = os.path.expanduser("~") + "\n"
        elif not zugaenge:
            sagen("Cloud: Das geht später in der Oberfläche oder mit \"sicherung.sh rclone-neu\" (Google Drive).")
        if not (plan.get("extern") or plan.get("intern") or conf.get("CLOUD_ARCHIV")):
            sagen("Mindestens ein Ziel ist nötig.")

    akku = hat_akku()
    zeitplan["TAEGLICH"] = "ja"
    if akku:
        sagen("\nDein Gerät hat einen Akku: Es wird nicht zum Sichern geweckt. Verpasstes wird beim nächsten Start nachgeholt.")
        if conf.get("CLOUD_ARCHIV"):
            conf["CLOUD_AKKU"] = "ja" if ja("Auch im Akkubetrieb in die Cloud hochladen?") else "nein"
            conf["CLOUD_GETAKTET"] = "ja" if ja("Auch in getakteten Netzen, zum Beispiel über das Handy?") else "nein"
    else:
        zeitplan["WECKEN"] = "ja" if ja("\nNachts zum Sichern aus dem Standby aufwachen und danach wieder schlafen?") else "nein"
    if not os.path.exists("/etc/sicherung/passwort"):
        sagen("\n3. Passwort\nDamit werden alle Sicherungen verschlüsselt. OHNE dieses Passwort sind sie verloren, niemand kann\n"
              "es zurücksetzen. Schreib es auf und bewahre es außerhalb dieses Rechners auf.")
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import passwort as pw       # erst hier: ausfuehren() läuft als root und braucht es nicht
        fertig, a = False, ""
        if ja("Soll ich dir ein sicheres Passwort vorschlagen?", "j"):
            a = pw.vorschlag()
            sagen(f"\n    {a}\n\nSchreib es ab, mit den Punkten.")
            if pw.drucker_da() and ja("Zusätzlich ein Notfallblatt drucken? " + pw.DRUCK_HINWEIS):
                ziele = [f"{t} „{plan[k]['name']}“, Ordner restic-archiv" for k, t in (("extern", "Externe Platte"), ("intern", "Interne Platte")) if plan.get(k)]
                if conf.get("CLOUD_ARCHIV"):
                    ziele.append(f"Cloud: {conf['CLOUD_ARCHIV']}. Konto: ______________________________")
                sagen("An den Drucker geschickt." if pw.drucken(a, ziele) else "Das hat nicht geklappt, bitte abschreiben.")
            while not fertig:
                b = getpass.getpass("Zur Kontrolle vom Zettel abtippen (leer = doch ein eigenes): ")
                if not b:
                    break
                fertig = a == b
                if not fertig:
                    sagen("Das stimmt nicht überein. Bitte den Zettel mit dem Passwort oben vergleichen.")
        while not fertig:
            a = getpass.getpass("Passwort: ")
            fertig = bool(a) and a == getpass.getpass("Wiederholen: ")
            if not fertig:
                sagen("Leer oder nicht gleich, bitte noch einmal.")
        plan["passwort"] = a
    plan["einstellen"] = {"conf": conf, "zeitplan": zeitplan, "listen": listen}

    sagen("\nZusammenfassung")
    sagen("  Gesichert werden: " + ", ".join(namen))
    for k, t in (("extern", "Externe Platte"), ("intern", "Interne Platte")):
        if plan.get(k):
            sagen(f"  {t}: {plan[k]['name']}" + (" (wird jetzt formatiert)" if plan[k]["art"] == "neu" else ""))
    if conf.get("CLOUD_ARCHIV"):
        sagen("  Cloud: " + conf["CLOUD_ARCHIV"])
    if not ja("So einrichten?", "j"):
        raus("nichts geändert")
    json.dump({k: w for k, w in plan.items() if w}, sys.stdout, ensure_ascii=False)


if __name__ == "__main__":
    was = sys.argv[1] if len(sys.argv) > 1 else ""
    if was == "fragen":
        fragen()
    elif was == "ausfuehren" and os.getuid() == 0:
        ausfuehren()
    elif was == "rclone-pruefen" and len(sys.argv) == 3:
        sys.stdout.write(rclone_pruefen(sys.argv[2], sys.stdin.read(200_000)))
    else:
        raus(__doc__)
