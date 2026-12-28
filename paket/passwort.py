#!/usr/bin/python3 -I
"""Passwort vorschlagen und Notfallblatt drucken. Benutzen die Oberfläche und der Assistent im Terminal.
Das Passwort bleibt im Arbeitsspeicher: keine Befehlszeile, eine Datei nur bei „In Datei drucken“. Druckdienst und Netzwerkdrucker
können aber eine Kopie des Blatts behalten."""
import datetime
import html
import os
import platform
import secrets
import shutil
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
from sprache import txt  # noqa: E402

# Kurze Wörter ohne Umlaute, ohne y und z: Damit klappt das Eintippen auch, wenn im Notfall eine andere
# Tastaturbelegung eingestellt ist. Der Punkt als Trenner liegt auf deutschen und englischen Tastaturen gleich.
WOERTER = ("""
abdruck abend abfahrt abflug abgas abgrund abhang abitur ablauf abrede abreise absage abschied absicht absprung abstand
abstieg abteil abwehr abwurf achse acker adel ader adler adresse affe agent ahnung ahorn akku akte aktion alarm album algen
allee alltag alpen altar altbau alter ameise ampel amsel anbau anblick andrang anfang angebot angel angler angst anker anlage
anlass anmut annahme anruf ansage anschub ansicht anstieg antenne antrag antrieb antwort anwalt apfel apparat april arbeit
archiv arena armband armee aroma arten artikel asche asphalt atem atlas atom auflauf auftrag auge august aula ausbau ausflug
ausgang auskunft ausland auster auto bach backe backofen badesee bagger bahn bahnhof bahre balance balken balkon ball ballon
banane band bande bank banner barde baron barren bart basar basis bass batterie bauch bauer baum beamter becher becken bedarf
beere beet beginn beifall bein beispiel beitrag beleg benehmen berater berg bericht beruf besen besteck besuch beton betrag
betrieb bett beule beute beutel biber biene bier bild birke birne bissen blasen blatt blech blei blick block blume bluse blut
boden bogen bohne bohrer boje bonbon boot bord botanik bote brand braten brauch braue brause braut breite bremse brett brief
brille brise brocken brot bruch bruder brunnen brust buch buche bucht buckel bude bulle bummel bund bunker burg busch butter
cello chance chef chemie chor clown club comic computer creme dach dachboden dachs dackel dame damm dampf dank darm datei
datum dauer daumen decke deckel degen deich dekor delfin denkmal depot diamant dichter dieb diele dienst diktat dill ding
diplom direktor distel docht doktor dolch donner dorf dorn dose dotter drache draht drama drang dreck dreieck drossel druck
drucker dschungel duell duft dunst durst dusche ebbe ebene eber echo ecke edelstein efeu ehre eibe eiche eichel eidechse
eifer eigelb eile eimer einfall eingang einhorn einkauf einlage einrad eintopf eisbahn eisen elch elefant element elster
eltern emblem ende energie enge engel enkel ente entwurf epoche erbe erbse erdbeere erde erfolg ergebnis erker erle ernte
esel espe essen essig etage etikett eule europa examen export fabel fabrik fach fackel faden fahne fahrer fahrrad fahrt falke
fall falle falter familie fang farbe farn fasan faser fass faust februar feder fehler feier feige feile feld fell fels
fenster ferien ferkel ferne ferse fest feuer fichte fieber figur film filter finger fink firma fisch flagge flamme flasche
flaute fleck flegel fleisch flieder fliege flocke floh flora flosse flotte fluch flucht flug flur fluss flut fohlen folge
folie form forscher forst foto fracht frage frau freude freund frieden frist frisur frosch frost frucht fuchs fuhre fund funk
funke furche furt futter gabe gabel gans garage garbe garn garten gasse gast gattung gaumen gebet gebirge geburt gecko
gedicht geduld gefahr gefieder gefolge gegend geige geist geld gelee gelenk gemse general genuss geologe gericht gerste
geruch gesang gesicht gestein gestell gesuch getreide gewand gewebe gewicht gewinn gewitter gibbon giebel gift gigant ginster
gipfel gips giraffe gitarre gitter glas glatteis glaube gleis glied glocke glut gnade gnom gold golf gondel gong gorilla
graben grad graf gramm granit gras grat griff grill grille grotte grube gruft grund gruppe gulasch gummi gunst gurgel gurke
gurt haar hafen hafer haft hagel hahn haken halle halm hals halt hammel hammer hamster hand handel handtuch hang harfe harke
hase haube hauch haufen haupt haus haut hebel hecht hecke heer heft heide heim heimat held helm hemd henne herbst herd hering
herr hilfe himmel hinweis hirsch hirse hirte hobel hochhaus hocker hoffnung holunder honig hopfen horde horn hose hotel
hufeisen hummel hummer humor hund hunger hupe idee idol igel iltis imker import impuls indigo ingwer inhalt insekt insel iris
irrtum jacht jacke jagd jaguar jahr januar jubel jugend juli juni juwel kabel kabine kachel kaffee kahn kaiser kajak kakao
kaktus kalb kalender kalk kamel kamera kamerad kamille kamin kamm kammer kampf kanal kanne kante kapelle kapitel kappe
karaffe karotte karpfen karre karte karton kaserne kasse kastanie kasten katalog kater kauf kegel kehle keil keim keks kelle
keller kellner kenner kerbe kern kessel kette keule kiefer kiel kies kimono kind kinn kino kiosk kippe kirche kirsche kissen
kiste kiwi klage klang klappe klasse klee kleid kleister klemme klima klinge klinik klippe klub knall knauf knecht kneipe
knick knie knochen knolle knopf knospe knoten koala kobold koch kodex koffer kohl kohle koje kolibri komet komma kommode
kompass konto kopf kopie koralle korb kork korn kosmos kost kraft kragen kralle kram kran kraut krebs kreide kreis kresse
krieger krimi krippe krokus krone krug krume kruste kuchen kuckuck kugel kuli kulisse kultur kummer kunde kunst kupfer kuppel
kurbel kurier kurve kuss kutsche kutter labor lachs lack laden lager lagune laib laie lama lampe land landung larve lasso
last laster laterne latte laub laube lauch lauf laune laus laut lava lawine leber leder leere leguan lehm lehne lehrer leim
leine leinen leiste leiter lektion lenker lerche licht liebe lied liege lift liga lilie limette limonade linde lineal linie
linse lippe liste liter loch locke loden lohn lokal lorbeer lotse lotto luchs luft luke lunge lupe lurch lust macht made
magen magnet maibaum mais makel makler makrele maler mandel mango mann mantel mappe marder margerite marine marke markt
marmelade marmor marsch maske masse mast material matrose matsch matte mauer maul maulwurf maus meer meise meister melodie
melone menge mensch menthol merkmal messe messer metall meter meute miene miete milbe milch minister minute mispel mistel
mittag mitte mixer mode modell mofa mohn molch mole molke moment monat mond monitor montag moor moos moped moral morgen motiv
motor motte mulde mund muschel museum musik muskel muster mutter nabel nachbar nacht nacken nadel nagel naht name napf narbe
narr nashorn natter natur nebel neffe neid nelke nerv nest neubau neuland nickel niere nilpferd niveau nixe norden norm note
november nudel nugat null nummer nuss nutria oase oberteil objekt oboe obst ochse ofen oktave oktober olive onkel oper opfer
optik orange orchester orden ordner organ orgel orient orkan osten ostern otter paar pacht packung paddel paket palast palme
panne panorama panther papagei papier pappel paprika parade park parkett partei pass passage passat paste pastor pate patent
patrone pauke pause pavian pech pedal pelikan pelle pension perle person pfad pfahl pfand pfanne pfarrer pfau pfeffer pfeife
pfeil pferd pfirsich pflaume pflicht pflock pflug pforte pfosten pfote pfropf pfund pilger pille pilot pinguin pinie pinsel
pirat pirol piste plakat plan planet planke plastik platane platte pokal politik polster pomade portal porto post posten
pracht pranke praxis preis presse probe produkt profi projekt propeller prosa protest prunk psalm pudel puder puls pult
pulver puma pumpe punkt puppe purpur pute quader qualle qualm quark quarte quelle quitte quote rabatt rabe rache radar radio
rahm rahmen rakete rampe rand rang ranke raps rasen raspel rast rasur rathaus ratte raub rauch raum raupe rausch realist rebe
rebell rechen rede referat regal regel regen regent regie region reich reif reifen reihe reiher reim reis reise reiter rekord
rektor remis rennen rente rest retter rettich revier rhabarber richter riegel riemen riese riff rille rind rinde ring rinne
rippe risiko riss ritter robbe rock rodel roggen rohr rolle roller roman rose rosine ross rost rotor route rubin ruder ruhe
ruhm ruine rumpf runde rute saal saat sache sack saft sage sahne saite salami salat salbe salbei saldo salon sand sandale
sardelle satellit sattel sauna schaf schal schale schall schar scharnier schatten schauer schaufel schaum scheibe schein
schelle schenkel scherbe schere scheune schicht schiene schiff schild schilf schimmel schinken schirm schlaf schlag schlamm
schlange schlauch schleier schleife schlitten schloss schlot schlucht schluss schmied schmuck schnabel schnee schnitt schnur
scholle schopf schote schrank schraube schreck schrei schrift schritt schrott schub schuh schuld schule schulter schuppe
schuss schuster schutt schwalbe schwamm schwan schwarm schweif schwelle schwert schwung seele segel segen sehne seide seife
seil seite sekt sektor sekunde sellerie semester semmel senf sense serie sessel siedler sieg signal silber silo sims sinn
sirene sirup sitte skala skat skelett skorpion socke sockel sofa sohle sohn sommer sonate sonde sonne sorge sorte spalte
spange spargel sparren spaten specht speck speer speiche speise sperling sperre spiegel spiel spinat spinne spirale spore
sport sprache sprecher spross sprudel sprung spule spur staat stab stachel stadion stadt stahl stall stamm stand stange
stapel star station statue staub staude steg stein stelle stempel steppe stern steuer stich stiefel stiel stier stift stil
stille stimme stirn stock stoff stollen stopp storch strafe strahl strand strauch strecke streich streifen streit strich
strick stroh strom strophe strudel strumpf stube student studio stufe stuhl stunde sturm suche summe sumpf suppe tabak
tabelle tablett tadel tafel taille takt taktik talent taler tandem tang tanne tante tapete tarif tasche tasse taste tatort
taube taucher tausch taxi team technik teer teich teig teil telefon teller tempel tempo tennis teppich termin terrasse test
text theater thema theorie thron tier tiger tinte tipp tisch titel toast tochter toilette tomate tonne topf torf torte tour
tower trab tracht trage traktor trank traube trauer traum treffen treppe tresen tresor treue tribut trichter trick trieb
trikot trio tritt triumph trommel trompete tropen tropfen trost trubel truhe trumpf trupp truthahn tube tuch tugend tulpe
tumult tunnel turban turm turnier tusche ufer ulme umbau umfang umgang umhang umlauf umriss umschlag umsicht umweg umwelt
unfug union unke unruhe unsinn unterhalt urkunde urlaub ursache urteil urwald vakuum vampir vanille vase vater veilchen
ventil verband verbot verein verlag verlauf verlust vernunft vers versand verstand versuch vertrag vetter video vieh viertel
villa viola vogel volk volt vorbild vordach vorfall vorgang vorhang vorort vorrat vorschlag vorsicht vorteil vortrag vulkan
waage wabe wache wachs wachtel wade waffel wagen wahl wald walnuss walross wand wange wanne wappen ware warte wasser watt
watte webstuhl wecker wehr weide weiler wein weisheit weite welle welpe welt wende werbung werk werkstatt wert wespe weste
westen wette wetter wicht widder wiege wiese wiesel wild wille wimper wind winkel winter wipfel wirbel wirt wissen witterung
woche woge wohnung wolf wolke wolle wonne wort wrack wucht wunder wunsch wurf wurm wurst
""").split()
ANZAHL = 6      # 1637 Wörter: knapp 11 Bit je Wort, zusammen 64
DRUCK_HINWEIS = txt("Am besten an einem Drucker mit Kabel drucken. Netzwerkdrucker und der Druckdienst können eine Kopie behalten.")


def vorschlag():
    return ".".join(secrets.choice(WOERTER) for _ in range(ANZAHL))


def _inhalt(ziele):
    """Alles außer dem Passwort: [(Überschrift, [Zeilen])]. ziele: wo die Archive liegen, in Worten"""
    return [
        (txt("Wo die Sicherungen liegen"), list(ziele) or [txt("noch nicht eingetragen: ______________________________")]),
        (txt("Was ist das?"), [txt("Dieses Passwort öffnet die verschlüsselten Sicherungen. Ohne es sind sie verloren, niemand kann es zurücksetzen."),
                          txt("Bitte außerhalb des Rechners aufbewahren, nicht zusammen mit der Sicherungsplatte.")]),
        (txt("Dateien zurückholen, auch ohne dieses Programm"), [
            txt("1. Auf einem Linux-Rechner das freie Programm restic installieren, zum Beispiel:  sudo apt install restic"),
            txt("2. Platte anstecken. Der Ordner restic-archiv darauf ist die Sicherung."),
            txt("3. Stände anzeigen:  sudo restic -r /PFAD/restic-archiv snapshots"),
            txt("4. Zurückholen:  sudo restic -r /PFAD/restic-archiv restore latest --tag home --target /tmp/zurueck"),
            txt("    Steht beim neuesten Stand \"unvollstaendig\", statt latest die Kennung des vorigen nehmen und --tag home weglassen."),
            txt("Aus der Cloud: zusätzlich rclone installieren und dort anmelden, dann -r rclone:google:restic-archiv und --tag cloud."),
            txt("    Steht dort bei einem Stand \"unbestaetigt\", ist er nur vollständig, wenn es dazu einen Eintrag vollstaendig-KENNUNG gibt."),
            txt("Den ganzen Rechner: wiederherstellen.sh, liegt auf der externen Platte neben dem Archiv.")])]


def _kopf():
    return txt("Rechner: {0}    Datum: {1:%d.%m.%Y}").format(platform.node(), datetime.date.today())


def blatt_html(passwort, ziele):
    e = html.escape
    teile = "".join(f"<h3>{e(t)}</h3><p>" + "<br>".join(e(z) for z in zeilen) + "</p>" for t, zeilen in _inhalt(ziele))
    return (txt("<h1>Notfallblatt Restwell (Datensicherung)</h1><p>{0}</p><h3>Passwort der Sicherungen</h3><p "
                "style='font-family:monospace; font-size:18pt'><b>{1}</b></p><p>Genau so eintippen, mit den "
                "Punkten und allen Zeichen.</p>{2}").format(e(_kopf()), e(passwort), teile))


def blatt_text(passwort, ziele):
    z = ["NOTFALLBLATT DATENSICHERUNG", _kopf(), "", txt("Passwort der Sicherungen:"), "", "    " + passwort, "",
         txt("Genau so eintippen, mit den Punkten und allen Zeichen."), ""]
    for t, zeilen in _inhalt(ziele):
        z += [t, *("  " + x for x in zeilen), ""]
    return "\n".join(z)


def drucker_da():
    """Gibt es im Terminal einen Standarddrucker?"""
    if not shutil.which("lp") or not shutil.which("lpstat"):
        return False
    p = subprocess.run(["lpstat", "-d"], capture_output=True, text=True, check=False, env={"LC_ALL": "C", "PATH": "/usr/bin:/bin"})
    return p.returncode == 0 and ":" in p.stdout


def drucken(passwort, ziele):
    """Aus dem Terminal, über stdin"""
    p = subprocess.run(["lp", "-t", txt("Notfallblatt"), "-o", "cpi=13"], input=blatt_text(passwort, ziele), text=True, check=False, capture_output=True)
    return p.returncode == 0


def main():
    """Ohne Angaben: Vorschlag. "blatt ZIEL...": Notfallblatt mit dem Passwort von stdin drucken"""
    if sys.argv[1:2] != ["blatt"]:
        print(vorschlag())
        return 0
    passwort = sys.stdin.readline().rstrip("\n")
    if not passwort:
        return 1
    if not drucker_da():
        print(txt("Kein Standarddrucker eingerichtet. Hier zum Abschreiben:\n\n") + blatt_text(passwort, sys.argv[2:]))
        return 0
    if drucken(passwort, sys.argv[2:]):
        print(txt("Notfallblatt an den Drucker geschickt. ") + DRUCK_HINWEIS)
        return 0
    print(txt("Drucken hat nicht geklappt."), file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
