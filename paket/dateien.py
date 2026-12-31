"""Dateien sicher lesen, kopieren, tauschen und löschen, für das Zurückdrehen von Einstellungen.

Jeder Ordner wird einzeln geöffnet, ohne einer Verknüpfung zu folgen. Danach geschieht alles nur noch in diesem geöffneten Ordner. Auch wer
genau jetzt etwas austauscht, lenkt damit nichts um. Nichts daneben mit Pfaden bauen. Regeln: docs/zurueckdrehen.md, Abschnitte 5 bis 7
"""
import contextlib
import ctypes
import errno
import fcntl
import hashlib
import json
import os
import stat
import time

from sprache import txt

NICHT_ERSETZEN, TAUSCHEN = 1, 2      # renameat2
LIBC = ctypes.CDLL(None, use_errno=True)


class Problem(Exception):
    pass


class Kopierfehler(Problem):
    """Die Kopie gleicht dem Original nicht. Vielleicht wurde es währenddessen geändert"""


# --- Öffnen und prüfen --------------------------------------------------------------------------------
def ordner_oeffnen(pfad, anlegen=False):
    """Pfade beginnen mit / oder im Arbeitsverzeichnis, mit fd:N/ in einem schon geöffneten Ordner, den root diesem Prozess mitgegeben hat"""
    if pfad.startswith("fd:"):
        vorn, _, pfad = pfad.partition("/")
        fd = os.dup(int(vorn[3:]))
    else:
        fd = os.open("/" if pfad.startswith("/") else ".", os.O_PATH | os.O_DIRECTORY)      # O_PATH: Hindurchgehen genügt, lesen muss man /home nicht dürfen
    try:
        for teil in pfad.split("/"):
            if teil in ("", "."):
                continue
            if anlegen:
                with contextlib.suppress(FileExistsError):
                    os.mkdir(teil, 0o700, dir_fd=fd)
                    oben = os.open(".", os.O_RDONLY | os.O_DIRECTORY, dir_fd=fd)
                    try:
                        os.fsync(oben)
                    finally:
                        os.close(oben)
            neu = os.open(teil, os.O_PATH | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
            os.close(fd)
            fd = neu
        neu = os.open(".", os.O_RDONLY | os.O_DIRECTORY, dir_fd=fd)
        os.close(fd)
        return neu
    except OSError as x:
        os.close(fd)
        if x.errno in (errno.ELOOP, errno.ENOTDIR):
            raise Problem(txt("{0} ist eine Verknüpfung auf einen anderen Ordner. Das lässt sich so nicht zurückdrehen.").format(pfad)) from x
        raise


@contextlib.contextmanager
def darueber(pfad, anlegen=False):
    """(geöffneter Ordner, Name darin)"""
    fd = ordner_oeffnen(os.path.dirname(pfad), anlegen)
    try:
        yield fd, os.path.basename(pfad)
    finally:
        os.close(fd)


def unter(pfad, rel):
    return os.path.join(pfad, rel) if rel else pfad


def einhaengung(fd, name=""):
    """(Kennung der Einhängung, Gerät, gegen Änderung gesperrt). Das Gerät allein genügt nicht: Ein Ordner kann auch auf demselben Dateisystem an
    einer zweiten Stelle eingehängt sein, und Unterlaufwerke von Btrfs haben eigene Geräte, aber nicht immer eine eigene Einhängung"""
    puffer = ctypes.create_string_buffer(256)
    try:
        # 0x1900: AT_EMPTY_PATH, AT_SYMLINK_NOFOLLOW, AT_NO_AUTOMOUNT. 0x17ff: das Übliche und STATX_MNT_ID
        if LIBC.statx(fd, os.fsencode(name), 0x1900, 0x17ff, puffer):
            raise OSError(ctypes.get_errno(), os.strerror(ctypes.get_errno()), name)
    except AttributeError as x:
        raise Problem(txt("Dieses System ist dafür zu alt: Restwell kann eingehängte Ordner nicht sicher erkennen.")) from x

    def zahl(ab, n):
        return int.from_bytes(puffer.raw[ab:ab + n], "little")
    if not zahl(0, 4) & 0x1000:
        raise Problem(txt("Dieses System ist dafür zu alt: Restwell kann eingehängte Ordner nicht sicher erkennen."))
    return zahl(144, 8), (zahl(136, 4), zahl(140, 4)), bool(zahl(8, 8) & 0x30)


def kennung(pfad):
    """Welche Datei oder welcher Ordner hier wirklich liegt: die Inode. None = nichts. Ohne das Gerät, denn dessen Nummer kann nach einem Neustart
    eine andere sein. Dass alles auf demselben Dateisystem liegt, prüft einhaengung()"""
    try:
        with darueber(pfad) as (fd, n):
            return os.stat(n, dir_fd=fd, follow_symlinks=False).st_ino
    except FileNotFoundError:
        return None


def xattrs(fd):
    """Zusätzliche Zugriffsrechte (ACLs) und eigene Attribute. SELinux setzt seine selbst"""
    try:
        return {n: os.getxattr(fd, n) for n in sorted(os.listxattr(fd)) if n.startswith(("user.", "system.posix_acl_"))}
    except OSError as x:
        if x.errno in (errno.ENOTSUP, errno.ENOSYS):
            return {}
        raise


# --- Verzeichnis --------------------------------------------------------------------------------------
def ohne_sonderrechte(s, voll):
    """setuid und setgid darf der Dienst beim Start nicht setzen (RestrictSUIDSGID). Lieber gleich und verständlich ablehnen als erst nach dem Neustart"""
    if not stat.S_ISLNK(s.st_mode) and s.st_mode & (stat.S_ISUID | stat.S_ISGID):
        raise Problem(txt("{0} hat ein Sonderrecht (setuid oder setgid), das Restwell beim Neustart nicht wiederherstellen darf. Restwell dreht deshalb nichts zurück. "
                          "Brauchst du es nicht, entferne es im Terminal mit: chmod u-s,g-s '{0}'. Hat es nur die alte Fassung aus der Sicherung, wähle dieses Programm ab.").format(voll))


def alles(pfad, streng=None):
    """Der Pfad selbst und alles darunter: (Pfad darunter, stat, geöffneter Ordner, Name darin). Was sich nicht lesen lässt, beendet alles mit
    einer Meldung, denn übersprungen fiele es niemandem auf. streng: Einhängung wie von einhaengung(), in der alles liegen muss"""
    try:
        with darueber(pfad) as (fd, n):
            yield from _alles(fd, n, "", pfad, streng)
    except FileNotFoundError:
        return


def _alles(ab, n, rel, oben, streng):
    voll, fd = unter(oben, rel), -1
    try:
        s = os.stat(n, dir_fd=ab, follow_symlinks=False)
        if stat.S_ISDIR(s.st_mode):
            fd = os.open(n, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=ab)
            s = os.fstat(fd)
        if streng:
            wo = einhaengung(fd) if fd >= 0 else einhaengung(ab, n)
            if wo[:2] != streng[:2]:
                raise Problem(txt("{0} ist ein eingehängtes Laufwerk oder ein Ordner von einer anderen Stelle. Restwell lässt so etwas unberührt und dreht deshalb nichts zurück. Hänge es aus und versuche es noch einmal.").format(voll))
            if wo[2]:
                raise Problem(txt("{0} ist gegen Änderungen gesperrt. Entsperren kannst du es im Terminal mit: sudo chattr -i -a '{0}'").format(voll))
            if os.geteuid() and s.st_uid != os.geteuid():
                raise Problem(txt("{0} gehört nicht dir, sondern einem anderen Benutzer, oft nach einem Befehl mit sudo. Ändern kannst du das im Terminal mit: sudo chown -h $USER '{0}'").format(voll))
        namen = sorted(os.listdir(fd)) if fd >= 0 else []
    except FileNotFoundError:
        if fd >= 0:
            os.close(fd)
        return
    except PermissionError as x:
        if fd >= 0:
            os.close(fd)
        raise Problem(txt("{0} lässt sich nicht lesen. Prüfe die Zugriffsrechte und versuche es noch einmal.").format(voll)) from x
    except BaseException:
        if fd >= 0:
            os.close(fd)
        raise
    try:
        yield rel, s, ab, n
        for k in namen:
            yield from _alles(fd, k, unter(rel, k) if rel else k, oben, streng)
    finally:
        if fd >= 0:
            os.close(fd)


def summe(fd, zeit=lambda: None):
    """Prüfsumme des ganzen Inhalts einer geöffneten Datei. zeit(): wird zwischendurch gerufen und darf abbrechen"""
    h, ab = hashlib.sha256(), 0
    while teil := os.pread(fd, 1 << 20, ab):
        h.update(teil)
        ab += len(teil)
        zeit()
    return h.hexdigest()


def pruefsumme(ab, n):
    fd = os.open(n, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=ab)
    try:
        return summe(fd), {k: w.hex() for k, w in xattrs(fd).items()}
    finally:
        os.close(fd)


def verzeichnis(pfad, streng=None):
    """{Pfad darunter: Kennzeichen}, leer = gibt es nicht. Die ctime darin setzt der Kernel bei jeder Änderung, auch an Rechten und Attributen,
    und kein Programm kann sie zurückstellen. Nur beim obersten Eintrag ändert sie sich schon durch das Umbenennen. Dort steht stattdessen die
    Prüfsumme. Sockets und Pipes fehlen, die legen Programme beim Start selbst an"""
    aus, neueste = {}, 0
    for rel, s, ab, n in alles(pfad, streng):
        grund = [stat.S_IMODE(s.st_mode), s.st_uid, s.st_gid, s.st_mtime_ns, s.st_ino, s.st_ctime_ns if rel else 0]
        neueste = max(neueste, s.st_ctime_ns)
        if stat.S_ISDIR(s.st_mode):
            fd = os.open(n, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=ab)
            try:
                aus[rel] = ["o", *grund, {k: w.hex() for k, w in xattrs(fd).items()}]
            finally:
                os.close(fd)
        elif stat.S_ISLNK(s.st_mode):
            aus[rel] = ["v", *grund, os.readlink(n, dir_fd=ab)]
        elif stat.S_ISREG(s.st_mode):
            try:
                aus[rel] = ["d", *grund, s.st_size, *([] if rel else pruefsumme(ab, n))]
            except PermissionError as x:
                raise Problem(txt("{0} lässt sich nicht lesen. Prüfe die Zugriffsrechte und versuche es noch einmal.").format(pfad)) from x
    # Die Uhr des Kernels zählt in Schritten von wenigen Millisekunden. Ist der vorbei, sieht jede spätere Änderung sicher anders aus
    if 0 <= time.time_ns() - neueste < 20_000_000:
        time.sleep(0.02)
    return aus


def kennzeichen(w):
    """Zeiten und Inode eines Ordners ändern sich mit jedem Inhalt, und der steht selbst da"""
    return [*w[:4], *w[7:]] if w and w[0] == "o" else w


def gleich(a, n, b, m):
    """Vollständiger Vergleich zweier Einträge in geöffneten Ordnern, bei Ordnern ohne das darunter"""
    s, t = os.stat(n, dir_fd=a, follow_symlinks=False), os.stat(m, dir_fd=b, follow_symlinks=False)
    if (s.st_mode, s.st_uid, s.st_gid) != (t.st_mode, t.st_uid, t.st_gid) or s.st_mtime_ns != t.st_mtime_ns:
        return False
    if stat.S_ISLNK(s.st_mode):
        return os.readlink(n, dir_fd=a) == os.readlink(m, dir_fd=b)
    x = y = -1
    try:
        x, y = os.open(n, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=a), os.open(m, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=b)
        if xattrs(x) != xattrs(y):
            return False
        if stat.S_ISREG(s.st_mode):
            with open(x, "rb", closefd=False) as f, open(y, "rb", closefd=False) as g:
                while (teil := f.read(1 << 20)) == g.read(1 << 20):
                    if not teil:
                        break
                else:
                    return False
        jetzt = os.fstat(x)
        return (jetzt.st_ctime_ns, jetzt.st_size) == (s.st_ctime_ns, s.st_size)      # währenddessen geändert = nicht nachgewiesen
    except OSError:
        return False
    finally:
        for fd in x, y:
            if fd >= 0:
                os.close(fd)


# --- Kopieren -----------------------------------------------------------------------------------------
class Kopierer:
    """Unabhängige Kopien. Namen derselben Datei bleiben unter sich verbunden, nach außen ist nichts verbunden. frist: time.monotonic(), ab wann
    abgebrochen wird. schon: {Quelle: (fertige Kopie von früher, ihre Prüfsumme)}, wird ohne neues Lesen übernommen. streng: Einhängung wie von
    einhaengung(), aus der alles kommen muss, sonst die des Ordners über der Quelle. Geprüft wird jede Datei nach dem Öffnen. Danach kann ihr niemand mehr
    etwas anderes unterschieben. egal: Lässt sich eine Gruppe nicht übernehmen, geht es trotzdem weiter.
    summen: {Kopie: Prüfsumme}, inodes: {Kopie: Inode der Quelle, die wirklich gelesen wurde}"""
    def __init__(self, frist=None, schon=None, streng=None, egal=False):
        self.frist, self.schon, self.namen, self.streng, self.egal = frist, schon or {}, {}, streng, egal
        self.summen, self.inodes = {}, {}

    def kopieren(self, von, nach):
        with darueber(von) as (a, n), darueber(nach, anlegen=True) as (b, m):
            self.hier = (self.streng or einhaengung(a))[:2]
            self._einer(a, n, b, m, von, nach)

    def _gruppe(self, s, setzen, von):
        """root setzt Besitzer und Gruppe, der Benutzer nur eine Gruppe, zu der er gehört"""
        try:
            setzen(s.st_uid if os.geteuid() == 0 else -1, s.st_gid)
        except PermissionError as x:
            if not self.egal:
                raise Problem(txt("{0} gehört zu einer Gruppe, in der du nicht bist. Restwell könnte das nicht genau so wiederherstellen und dreht deshalb nichts zurück. Ändern kannst du das im Terminal mit: sudo chgrp -h $(id -g) '{0}'").format(von)) from x

    def _zeit(self):
        if self.frist and time.monotonic() > self.frist:
            raise Problem(txt("Das Kopieren dauert zu lange. Es wurde nichts ausgetauscht."))

    def _einer(self, a, n, b, m, von, nach):
        self._zeit()
        s = os.stat(n, dir_fd=a, follow_symlinks=False)
        if stat.S_ISLNK(s.st_mode):
            os.symlink(os.readlink(n, dir_fd=a), m, dir_fd=b)
            if os.geteuid() == 0 or os.stat(m, dir_fd=b, follow_symlinks=False).st_gid != s.st_gid:
                self._gruppe(s, lambda u, g: os.chown(m, u, g, dir_fd=b, follow_symlinks=False), von)
            os.utime(m, ns=(s.st_atime_ns, s.st_mtime_ns), dir_fd=b, follow_symlinks=False)
            return
        ordner = stat.S_ISDIR(s.st_mode)
        if not ordner and not stat.S_ISREG(s.st_mode):
            return
        if not self.egal:
            ohne_sonderrechte(s, von)
        if not ordner:
            fertig = self.namen.get((s.st_dev, s.st_ino))
            fertig, wert = (fertig, self.summen[fertig]) if fertig else self.schon.get(von, ("", ""))
            if fertig:
                with darueber(fertig) as (c, k):
                    os.link(k, m, src_dir_fd=c, dst_dir_fd=b, follow_symlinks=False)
                self.namen[s.st_dev, s.st_ino], self.summen[nach], self.inodes[nach] = nach, wert, s.st_ino
                return
        q, z = os.open(n, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | (os.O_DIRECTORY if ordner else 0), dir_fd=a), -1
        try:
            s = os.fstat(q)      # ab hier zählt, was wirklich geöffnet ist
            if einhaengung(q)[:2] != self.hier:
                raise Problem(txt("{0} ist ein eingehängtes Laufwerk oder ein Ordner von einer anderen Stelle. Restwell lässt so etwas unberührt und dreht deshalb nichts zurück. Hänge es aus und versuche es noch einmal.").format(von))
            if ordner:
                os.mkdir(m, 0o700, dir_fd=b)
                z = os.open(m, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=b)
                for k in sorted(os.listdir(q)):
                    with contextlib.suppress(FileNotFoundError):      # gerade verschwunden, das fällt beim Vergleich danach auf
                        self._einer(q, k, z, k, unter(von, k), unter(nach, k))
            elif stat.S_ISREG(s.st_mode):
                z = os.open(m, os.O_RDWR | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=b)
                self._inhalt(q, z, s.st_size)
                wert = summe(q, self._zeit)      # Beide Seiten noch einmal ganz lesen: Dass das Schreiben keinen Fehler meldete, genügt nicht
                if wert != summe(z, self._zeit):
                    raise Kopierfehler(txt("{0} ließ sich nicht richtig kopieren. Es wurde nichts ausgetauscht.").format(von))
                self.namen[s.st_dev, s.st_ino], self.summen[nach], self.inodes[nach] = nach, wert, s.st_ino
            else:
                return
            if os.geteuid() == 0 or os.fstat(z).st_gid != s.st_gid:      # Rechte und Zeiten erst, wenn der Inhalt drin ist
                self._gruppe(s, lambda u, g: os.fchown(z, u, g), von)
            alt = xattrs(z)      # ein Ordner kann Rechte an neue Dateien vererben
            wie = xattrs(q)
            for k in alt.keys() - wie.keys():
                os.removexattr(z, k)
            for k, w in wie.items():
                if alt.get(k) != w:
                    os.setxattr(z, k, w)
            os.fchmod(z, stat.S_IMODE(s.st_mode))
            os.utime(z, ns=(s.st_atime_ns, s.st_mtime_ns))
        finally:
            os.close(q)
            if z >= 0:
                os.close(z)

    def _inhalt(self, q, z, groesse):
        try:
            fcntl.ioctl(z, 0x40049409, q)      # ohne zusätzlichen Platz, wo das Dateisystem es kann (FICLONE)
            return
        except OSError:
            pass
        ab = 0
        while True:      # Lücken bleiben Lücken
            try:
                ab = os.lseek(q, ab, os.SEEK_DATA)
            except OSError as x:
                if x.errno == errno.ENXIO:
                    break
                raise
            bis = os.lseek(q, ab, os.SEEK_HOLE)
            os.lseek(q, ab, os.SEEK_SET)
            os.lseek(z, ab, os.SEEK_SET)
            while ab < bis and (teil := os.read(q, min(1 << 20, bis - ab))):
                self._zeit()
                sicht = memoryview(teil)
                while sicht:
                    sicht = sicht[os.write(z, sicht):]
                ab += len(teil)
            if ab < bis:
                break      # während des Lesens gekürzt
        os.ftruncate(z, max(groesse, ab))


# --- Umbenennen, tauschen, löschen, schreiben ----------------------------------------------------------
def umbenennen(von, nach, wie=NICHT_ERSETZEN):
    """In einem Schritt, der ganz oder gar nicht geschieht und danach auf der Platte steht. NICHT_ERSETZEN: Überschreibt nie etwas, auch nichts, das
    erst in diesem Augenblick entsteht. TAUSCHEN: beide Seiten wechseln den Platz. Kann das Dateisystem das nicht, geht es gar nicht"""
    a = b = -1
    try:
        a, b = ordner_oeffnen(os.path.dirname(von)), ordner_oeffnen(os.path.dirname(nach), anlegen=True)
        try:
            nr = ctypes.get_errno() if LIBC.renameat2(a, os.fsencode(os.path.basename(von)), b, os.fsencode(os.path.basename(nach)), wie) else 0
        except AttributeError:
            nr = errno.ENOSYS
        if nr in (errno.ENOSYS, errno.EINVAL):
            raise Problem(txt("Auf diesem Dateisystem lassen sich Einstellungen nicht sicher austauschen."))
        if nr:
            raise OSError(nr, os.strerror(nr), von)
        os.fsync(b)
        os.fsync(a)
    finally:
        for fd in a, b:
            if fd >= 0:
                os.close(fd)


def loeschen(pfad):
    with contextlib.suppress(FileNotFoundError), darueber(pfad) as (fd, n):
        loeschen_in(fd, n, einhaengung(fd))


def loeschen_in(ab, n, streng):
    """n im geöffneten Ordner ab mit allem darunter. Verknüpfungen selbst, nie ihr Ziel, und nie in etwas Eingehängtes hinein"""
    if not stat.S_ISDIR(os.stat(n, dir_fd=ab, follow_symlinks=False).st_mode):
        os.unlink(n, dir_fd=ab)
        return
    fd = os.open(n, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=ab)
    try:
        if einhaengung(fd)[:2] != streng[:2]:
            raise Problem(txt("In {0} ist etwas eingehängt. Restwell löscht darin nichts.").format(n))
        with contextlib.suppress(OSError):
            os.fchmod(fd, 0o700)      # aus einem schreibgeschützten Ordner ließe sich nichts löschen
        for k in os.listdir(fd):
            loeschen_in(fd, k, streng)
    finally:
        os.close(fd)
    os.rmdir(n, dir_fd=ab)


def schreiben(pfad, daten):
    """Ganz oder gar nicht, und wirklich auf der Platte"""
    with darueber(pfad) as (ab, n):
        fd = os.open(n + ".neu", os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o600, dir_fd=ab)
        with os.fdopen(fd, "w", encoding="utf-8", errors="surrogateescape") as f:
            json.dump(daten, f)
            f.flush()
            os.fsync(f.fileno())
        os.replace(n + ".neu", n, src_dir_fd=ab, dst_dir_fd=ab)
        os.fsync(ab)


def fehlertext(x):
    """Ein Fehler des Systems in verständlichen Worten"""
    if isinstance(x, OSError) and not isinstance(x, Problem):
        if x.errno in (errno.ENOSPC, errno.EDQUOT):
            return txt("Auf der Platte ist kein Platz mehr frei.")
        if x.errno in (errno.EIO, errno.EROFS):
            return txt("Die Platte ließ sich nicht richtig lesen oder beschreiben. Vielleicht ist sie defekt. Sichere deine Daten und lass sie prüfen.")
        return txt("Das System meldet einen Fehler: {0}").format(x)
    return str(x)


def lesen(pfad, vorgabe=None):
    try:
        with open(pfad, encoding="utf-8", errors="surrogateescape") as f:
            return json.load(f)
    except FileNotFoundError:
        return vorgabe
