# Feldtest – P.I.N.S auf x64-Mini-PCs

[English guide](fieldtest.md)

Verwende Ubuntu Server 24.04 oder 26.04 LTS (`amd64`) auf einem Mini-PC mit Intel- oder AMD-Prozessor und x86-64-v2-Unterstützung.

- **Mindestleistung** – Intel Celeron N5105 oder vergleichbar.
- **Empfohlen** – Intel N100 oder schneller bzw. ein vergleichbarer AMD-Prozessor.

Die Anleitung beginnt mit einem installierten Ubuntu. Für die Ersteinrichtung
LAN mit Internet, Monitor und Tastatur anschließen. Astrozubehör zunächst
abgezogen lassen. Ein Smartphone oder Notebook im selben Netz bereithalten.
Alle Tests unten sind auf dem Mini-PC noch offen.

**Installation aus einem Archiv** ist nach Schritt 2 möglich, wenn ein passendes
PINS-Archiv für deine Ubuntu-Version vorliegt. Folge der
[Archiv-Anleitung](distribution/INSTALL_DE.md) und fahre mit Schritt 5 fort.
Ohne passendes Archiv führen die Schritte 3 und 4 durch den Quellbuild.

## 1. Ubuntu vorbereiten – an der Konsole des Mini-PCs

Ein normales Benutzerkonto mit sudo-Rechten verwenden, das später auch die
Aufnahmen besitzen soll. Vorher vorhandene Profile, Bilder und Netzwerkdateien
extern sichern. Der Installer installiert systemweit Pakete und Dienste.
Ein frisches System ohne Pi-Daemon ist am einfachsten.

```bash
grep PRETTY_NAME /etc/os-release
dpkg --print-architecture
whoami
free -h
swapon --show
df -h / /home /tmp
sudo apt update
sudo apt install git git-lfs openssh-server curl tmux usbutils pciutils
sudo systemctl enable --now ssh
ip -br -4 addr
sudo ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub
```

Erwartet werden Ubuntu 24.04 oder 26.04.x, amd64 und ein Benutzer außer root. Für den
Quellbuild vorsorglich 30 GB freien Platz einplanen, zusätzlich Platz für Bilder.
Bei 8 GB RAM sind 2–4 GB Swap als Reserve sinnvoll. Bei wenig Speicher
mit `BUILD_JOBS=1` starten. Benutzer, LAN-IP und SSH-Fingerabdruck notieren. Nur im vertrauenswürdigen
lokalen Netz arbeiten. Keine Ports ins Internet weiterleiten.

## 2. Auf dem Mini-PC anmelden

Direkt an der Konsole mit Schritt 3 fortfahren oder von Windows aus in
PowerShell per SSH anmelden. Benutzer und IP-Adresse anpassen. Beim ersten
Verbindungsaufbau den SSH-Fingerabdruck mit dem aus Schritt 1 vergleichen.

```powershell
ssh username@IP-Adresse
```

Alle weiteren Shell-Befehle laufen auf dem Mini-PC in Bash.

## 3. PINS von GitHub klonen

Für die Erstinstallation den Branch [develop von Flashy-GER-Astro/pins](https://github.com/Flashy-GER-Astro/pins/tree/develop)
verwenden. Git LFS lädt die großen Dateien beim Klonen. Das öffentliche
Repository lässt sich ohne GitHub-Anmeldung lesen.

Ein eigenes, neues Verzeichnis verwenden. Der Build ersetzt externe SDK-
und Plugin-Verzeichnisse im Arbeitsbaum. Falls `~/pins-mele-src` schon
existiert, einen anderen freien Namen wählen und auch in Schritt 4 anpassen.

```bash
git lfs install &&
git clone --branch develop https://github.com/Flashy-GER-Astro/pins.git "$HOME/pins-mele-src" &&
cd "$HOME/pins-mele-src" &&
git lfs fsck &&
git remote get-url origin &&
git status -sb &&
git rev-parse HEAD &&
bash -n build-and-install-pins-x64.sh &&
ls packaging/mele/{build.sh,drivers.sh,pins-mele,mele.py}
```

Nur fortfahren, wenn alle Befehle erfolgreich waren. Erwartet werden
`Git LFS fsck OK`, die oben angegebene GitHub-Adresse und
`## develop...origin/develop` ohne lokale Änderungen. Die Commit-ID im
Testprotokoll notieren. Bei einem LFS-Fehler im geklonten Verzeichnis
`git lfs pull` und danach `git lfs fsck` ausführen.

## 4. Bauen und installieren

```bash
cd "$HOME/pins-mele-src" && tmux new -s pins
```

In der neuen tmux-Sitzung ausführen. Das Skript als normaler Benutzer starten.
Es fragt bei Bedarf über sudo nach dem Passwort. Das Profil verwendet zwei
parallele Build-Jobs und richtet unter anderem INDI, ASTAP und D20 ein.

```bash
cd "$HOME/pins-mele-src" || exit
set -o pipefail
PINS_PROFILE=mele AUTO_CLONE_PINS_REPO=false bash build-and-install-pins-x64.sh 2>&1 | tee "$HOME/pins-build.log"
echo "Build-Status $?"
```

Für die Installation ohne erneuten D20-Download kann vor dem Build
`export MELE_D20_DEB="$HOME/d20_star_database.deb"` gesetzt werden. Den Pfad
anpassen. Der Installer prüft denselben SHA256-Wert wie beim Download.
Bei bereits vollständigem Katalog überspringt er diesen Schritt.

Das Skript aktualisiert die sudo-Anmeldung während des Builds minütlich.
Mit `MELE_SUDO_KEEPALIVE=false` lässt sich das abschalten. Dann bei späteren
Passwortabfragen wieder zur Sitzung wechseln. Für den optionalen Download
der Offline-Himmelskarten `MELE_OFFLINE_SKY_MAP=true` vor `PINS_PROFILE=mele`
setzen. Das ersetzt den vorhandenen Karten-Cache. ASTAP und D20 sind unabhängig
davon. `REUSE_SUCCESSFUL_BUILD=false` erzwingt einen neuen Paketbau.

Nur bei Status 0 fortfahren. Bei SSH-Abbruch erneut anmelden und mit
`tmux attach -t pins` zurückkehren. Keinen zweiten Build parallel starten.
Bei Fehlern zuerst `tail -n 100 ~/pins-build.log` lesen. Bei bestätigtem
Speichermangel den Build mit zusätzlichem `BUILD_JOBS=1` vor
`PINS_PROFILE=mele` wiederholen. Die Logdatei vorher sichern.

## 5. Dienste, Uhrzeit und Neustart prüfen

Für die Prüfungen in Schritt 5 und 7 zuerst in den entpackten Archivordner wechseln. Beim Quellbuild stattdessen `cd ~/pins-mele-src` ausführen. Nach einem Neustart erneut in diesen Ordner wechseln.

```bash
systemctl is-active pins sysupdate-api NetworkManager
curl -fsS http://127.0.0.1:8000/health
timedatectl
ip -br -4 addr
if [[ -f packaging/mele/check.sh ]]; then bash packaging/mele/check.sh; fi
bash packaging/mele/check-installed.sh
```

Dreimal „active“, im JSON „ok“ und eine erfolgreiche Prüfung mit
`check-installed.sh` erwarten. Nur der Quellbaum enthält zusätzlich
`check.sh` und `check-build.sh`. Optional prüft `bash packaging/mele/check-build.sh`
lokal die Build-Helfer (`mele_source_hash` und `sudo`-Refresh-Schleife) ohne
Netzwerk, Paketinstallation oder `sudo`-Ticket.
Am Smartphone im LAN etwa `http://192.168.1.50:5000` mit der tatsächlichen
Mini-PC-IP öffnen. Touch-N-Stars muss die Geräteansicht laden. Vor dem Feldtest
Uhrzeit, Zeitzone und Standort im Profil kontrollieren. Ab `pins-mele-system`
1.0.9 im Assistenten über LAN die Region ändern und bei aktiviertem Schutz mit dem Admin-Code
im Browser freigeben. Bei ausgeschalteter WLAN-Suche **Field hotspot**
wählen, Kennwort speichern und die Verbindung zu PINS-MeLE mit einem
zweiten Gerät prüfen. Über LAN auf **Automatic fallback** zurückschalten.
Die LAN-Seite muss erreichbar bleiben, auch wenn WLAN getrennt ist.
Nach dem Neustart `iw reg get`, `timedatectl`, `locale` und die lokale
Tastatur prüfen. Die Tastatur des SSH-Clients bleibt unverändert.

Ab `pins-mele-system` 1.0.13 unter **PINS → System** den manuellen Zeitabgleich
freigeben und danach Uhrzeit, Zeitzone und NTP-Status mit `timedatectl` prüfen.
Im Expertenmodus 2 GiB PINS-Swap aktivieren und mit `swapon --show` kontrollieren.

Ohne laufende Aufnahme die Ausrüstung sichern, in Touch-N-Stars **Neustart**
wählen und bei aktiviertem Schutz mit dem Admin-Code freigeben. Die SSH-Verbindung endet.
Nach dem Start Dienstprüfung und Browseraufruf ohne manuellen Dienststart
wiederholen. Prüfen, ob der PINS-Swap weiterhin aktiv ist, und ihn wieder
deaktivieren. Vor dem Feldeinsatz **Herunterfahren** auf dieselbe Weise
testen. An der Konsole stehen weiterhin `sudo reboot` und `sudo poweroff` bereit.

```bash
systemctl show pins sysupdate-api -p ActiveState -p NRestarts
sudo journalctl -b -u pins -u sysupdate-api -n 100 --no-pager
sudo ss -ltnp | grep -E ':(5000|4782|1888|8000)\b'
```

Bei lokal funktionierenden Diensten und fehlendem Zugriff vom Smartphone
Gastnetz, Client-Isolation und Firewall prüfen. Die Firewall nicht pauschal
deaktivieren.

## 6. Referenzaufnahme mit Simulatoren

1. In Touch-N-Stars ein eigenes Testprofil anlegen. Ein lokales, für das
   Installationskonto beschreibbares Aufnahmeverzeichnis und FITS auswählen.
   Beispielverzeichnis vorher mit `mkdir -p "$HOME/PINS-Test"` anlegen und
   mit `realpath "$HOME/PINS-Test"` den vollständigen Pfad anzeigen.
2. In der INDI-Geräteverwaltung CCD Simulator und Telescope Simulator starten
   und verbinden. Bei Bedarf Fokus- und Filterradsimulator ergänzen. Keinen
   zweiten indiserver neben PINS starten.
3. Eine gespeicherte Einzelaufnahme mit 2 s und eine Serie mit 5 × 5 s ohne
   Guiding oder Dithering ausführen. Vorschau, Dateizahl und Zeitstempel prüfen.
4. Eine 30-s-Aufnahme abbrechen. Direkt danach erneut 2 s aufnehmen. Die
   Kamera muss wieder bereit sein und das neue Bild speichern.

```bash
find "$HOME/PINS-Test" -type f -iname '*.fit*' -printf '%TY-%Tm-%Td %TH:%TM %s %p\n'
```

Vor dem Abbruchtest sechs unterschiedliche, lesbare Bilder erwarten.
Bei Fehlern hier zunächst die Software prüfen. Danach Simulatoren trennen
und für echte Geräte ein separates Profil verwenden.

### Guiding und Dithering mit dem Simulator

1. Im Testprofil unter **Ausrüstung → Guider** den **internen Guider**
   auswählen. In den Guider-Einstellungen **Simulator** als Quelle wählen.
   Damit werden Guidekamera und Montierung simuliert. Den Guider neu
   verbinden, damit die Quelle übernommen wird.
2. Auf der Seite **Guiding** die Nachführung starten. Prüfen, ob die
   Kalibrierung endet, der Zustand **Guiding** erreicht wird und
   Korrekturschritte erscheinen.
3. Im Dither-Schritt des Assistenten die gewünschte Verschiebung in Pixeln
   der Aufnahmekamera eingeben und das Ergebnis übernehmen. Prüfen, ob
   Leitrohrbrennweite, Pixelgröße und Binning der Guidekamera sowie der
   Abbildungsmaßstab der Aufnahmekamera zur Testkonfiguration passen.
   Den Schritt erneut öffnen und den gespeicherten Wert kontrollieren.
4. Auf der Seite **Guiding** einen Dither auslösen. Prüfen, ob sich die
   Nachführung danach stabilisiert und die Korrekturen wieder einsetzen.
   Vor dem Profilwechsel das Guiding stoppen und den Simulator trennen.

PHD2 ist optional. Bei Bedarf PHD2 separat in einer grafischen Sitzung
starten und dort den Server aktivieren. In Touch-N-Stars unter **Ausrüstung
→ Guider** PHD2 auswählen und Host und Port einstellen. Die
[Mini-PC-Anleitung](README.md#guiding-and-dithering) beschreibt die Einrichtung.

## 7. USB und echte Geräte einzeln testen

Das Profil installiert INDI Core 2.1.9 mit Simulatoren und unter anderem
LX200- und Celestron-Treibern. Das zusätzliche Paket `pins-mele-indi` enthält
ausgewählte Treiber aus indi-3rdparty 2.1.9 (`asi`, `playerone`, `svbony`,
`astroasis`, `qhy`, `gphoto`, `eqmod` sowie `toupbase` nur für ToupCam) und
legt 13 native Kamera-SDKs unter `/usr/lib/pins-indi` ab (`libasi`,
`libplayerone`, `libsvbony`, `libtoupcam`, `libastroasis`, `libqhy`,
`libatik`, `libaltaircam`, `libmallincam`, `libnncam`, `libogmacam`,
`libomegonprocam`, `libsvbonycam`). `pins.service` setzt dazu
`LD_LIBRARY_PATH` auf `/usr/local/lib:/usr/lib/pins-indi` beim Quellbuild und
auf `/opt/pins-native/lib:/usr/lib/pins-indi` beim Archiv. `SVBonyPInvoke` lädt
`libusb-1.0.so.0` vorab global vor, damit `libSVBCameraSDK.so` seine
`libusb`-Symbole auflöst. Im Geräteprofil jeweils nur einen Zugriffsweg pro
Gerät verbinden. Ein vorhandenes SDK garantiert keine Unterstützung jedes
Modells.

| Gerätefamilie | INDI-Treiber (Beispiele) | Nativer SDK-Pfad im x64-Bundle |
| --- | --- | --- |
| ZWO ASI | `indi_asi_ccd`, `indi_asi_wheel`, `indi_asi_focuser` | ASI |
| ToupTek | `indi_toupcam_ccd`, `indi_toupcam_wheel` | ToupTek |
| QHY | `indi_qhy_ccd`, `indi_qhy_focuser` | INDI empfohlen (`libqhyccd.so` auch über `/usr/lib/pins-indi`) |
| Player One | `indi_playerone_ccd`, `indi_playerone_wheel` | INDI empfohlen (`libPlayerOneCamera.so` / `libPlayerOnePW.so` auch über `/usr/lib/pins-indi`) |
| SVBONY | `indi_svbony_ccd` | INDI empfohlen (`libSVBCameraSDK.so` auch über `/usr/lib/pins-indi`) |
| DSLR | `indi_gphoto_ccd`, z. B. auch `indi_canon_ccd` | Systembibliothek gPhoto2 |
| Sky-Watcher | `indi_eqmod_telescope`, `indi_azgti_telescope` | INDI verwenden |
| Astroasis | `indi_oasis_focuser`, `indi_oasis_filter_wheel` | Oasis |
| Atik / ToupTek-OEMs | Keine zusätzlichen Treiber in `pins-mele-indi` | Native SDKs über `/usr/lib/pins-indi` (ggf. eigene udev-Regeln nötig) |
| Nitecrawler, Wanderer | Keine zusätzlichen Treiber dafür in diesem Paket | Nitecrawler, Wanderer |

Die INDI-Treiber benötigen die passende Core-Paketversion. Keine gleichnamigen
Treiber aus anderen Paketquellen darüberinstallieren. Für QHY fehlt im
verwendeten SDK `QHY492.img`. Die automatische Firmware-Regel für 1618:c492
ist daher ausgelassen. Bei ToupTek mit gemeinsam genutzten Cypress-IDs prüft
die Regel auch die Hersteller- oder Produktkennung. OEM-Modelle können eine
eigene Regel benötigen.

Vor dem Anschließen die Treiber und nativen SDK-Ladepfade unter dem
`LD_LIBRARY_PATH` von `pins.service`, die udev-Regeln, `fxload` und den
laufenden Dienst prüfen.

```bash
bash packaging/mele/check-drivers.sh
systemctl show pins -p User -p SupplementaryGroups
grep '^Groups:' "/proc/$(systemctl show pins -p MainPID --value)/status"
getent group dialout plugdev
```

Der Dienst erhält dialout und plugdev über systemd. Die Gruppen der
SSH-Sitzung bleiben unverändert. Die numerischen IDs aus getent müssen in
der Groups-Zeile stehen. Nach der Installation USB-Geräte neu anschließen.
Ein zweites SSH-Fenster mit `sudo journalctl -kf` öffnen. Jedes Gerät einzeln
anschließen, die vom Hersteller vorgesehene Stromversorgung verwenden und
nach jedem Anschluss vergleichen.

```bash
lsusb
lsusb -t
ls -l /dev/serial/by-id/ 2>/dev/null
```

Bei seriellen Geräten den stabilen by-id-Pfad bevorzugen. Bei USB-Fehlern
Bus- und Gerätenummer aus lsusb einsetzen, z. B. `ls -l /dev/bus/usb/001/004`.
Bei einem Zugriffsfehler Hersteller-ID, Produkt-ID, Gerätegruppe und die
Dienstgruppen notieren. Keine globalen Schreibrechte vergeben. Erst der
Verbindungs- und Aufnahmetest bestätigt die Funktion am Gerät.

| Gerät, falls vorhanden | Test im passenden INDI-Treiber | Bestanden, wenn |
| --- | --- | --- |
| Hauptkamera | Deckel aufsetzen, 10 × 2 s in voller Auflösung speichern | 10 lesbare Dateien, kein USB-Reset |
| Filterrad | Zwei belegte Positionen wählen und zurückfahren | Anzeige und reale Position stimmen überein |
| Fokussierer | Ausgangswert notieren, mit Abstand zu Endanschlägen kleine Bewegung und Rückkehr | Position stimmt, kein Anschlag |
| Guidekamera | Livebilder während der Hauptkameraserie abrufen | Beide Kameras liefern Bilder |
| Montierung | Erst nur verbinden, Zeit, Standort, Parkzustand und Koordinaten prüfen | Angaben plausibel und Verbindung stabil |

Bewegungstests der Montierung erst draußen bei freier Sicht und freiem
Kabelweg unter Aufsicht durchführen. Parkposition und Stopptaste vorher
prüfen. Kleine manuelle Bewegung auslösen, stoppen und anschließend parken.
Bei falscher Richtung, Kabelzug oder unplausibler Position sofort abbrechen.
Kein automatisches GoTo vor erfolgreicher Prüfung.

## 8. WLAN und Feldbetrieb

LAN für den ersten Test eingesteckt lassen. An der lokalen Konsole arbeiten.
Den Beispielnamen wlp2s0 durch den von nmcli gemeldeten WLAN-Namen ersetzen.

```bash
nmcli device status
iw dev
nmcli -g WIFI-PROPERTIES.AP device show wlp2s0
sudo pins-mele wifi "Mein-WLAN" wlp2s0
ip -br -4 addr
```

Bei „unmanaged“ zuerst mit `networkctl status wlp2s0` die Zuständigkeit
prüfen. Der Installer lässt Netplan unverändert. Eine bestehende
networkd-Konfiguration nur für den WLAN-Adapter an NetworkManager übergeben,
an der Konsole mit `sudo netplan try` testen und LAN beibehalten. Bei
fehlendem Adapter `lspci -nnk` und `sudo journalctl -k -b | grep -i firmware`
prüfen. Ohne AP-Unterstützung den Hotspot-Test überspringen und dokumentieren.

1. Touch-N-Stars über die WLAN-IP öffnen. LAN kurz abziehen, Seite neu laden
   und eine Simulatoraufnahme auslösen. LAN wieder anschließen.
2. An der Konsole den Hotspot starten. Das trennt die WLAN-Clientverbindung.

```bash
sudo pins-mele hotspot wlp2s0
sudo nmcli -s -g 802-11-wireless-security.psk connection show PINS-MeLE
ip -4 addr show dev wlp2s0
```

3. Smartphone mit **PINS-MeLE** verbinden. Passwort privat halten. Auch ohne
   Internet verbunden bleiben. Das Smartphone muss eine IP erhalten. Die
   angezeigte IPv4-Adresse des Mini-PCs ohne Präfix mit Port 5000 aufrufen und
   eine Aufnahme testen.
4. Für den automatischen Test den manuellen Hotspot beenden und den Timer
   aktivieren.

```bash
sudo pins-mele hotspot-off
sudo pins-mele fallback-on wlp2s0
systemctl list-timers pins-mele-fallback.timer
```

5. Mit LAN darf kein Hotspot starten. Danach ohne LAN und außerhalb bekannter
   WLANs neu starten. Nach etwa 90 Sekunden beginnt die Prüfung, danach
   minütlich. Nach zwei bis drei Minuten erneut am Smartphone testen.
   Eine IPv4-Standardroute oder eine aktive bzw. gerade aufgebaute LAN- oder
   WLAN-Verbindung verhindert den Start. Auch ein direktes LAN-Kabel zum
   Notebook ohne Gateway verhindert den Start, wenn der nicht von NetworkManager
   verwaltete Anschluss einen aktiven Link und eine IPv4-Adresse hat.
   Ein laufender Hotspot bleibt aktiv.
6. Zum Rückbau LAN anschließen, `sudo pins-mele fallback-off` und bei aktivem
   Hotspot `sudo pins-mele hotspot-off` ausführen. Bei Bedarf wieder mit dem
   Heim-WLAN verbinden. Für späteren Feldbetrieb den Timer erneut aktivieren.

## 9. Optionaler Zugriff auf die Bilder von Windows

Für das Beispielverzeichnis aus Schritt 6 im vertrauenswürdigen LAN ausführen.

```bash
sudo pins-mele samba-on "$HOME/PINS-Test"
```

Im Windows-Explorer etwa `\\192.168.1.50\PINS-Images` öffnen. Ubuntu-Benutzer
und das eingerichtete Samba-Passwort verwenden. Ein FITS kopieren und öffnen.
Ein neues leeres Testverzeichnis anzulegen muss scheitern. Die Freigabe mit
`sudo pins-mele samba-off` wieder entfernen, wenn sie nicht benötigt wird.

## 10. ASTAP und Belastungstest

```bash
ls -l /usr/bin/astap_cli
find /usr/share/astap/data -maxdepth 1 -name 'd20_*.1476' -xtype f | wc -l
grep -H . /sys/class/hwmon/hwmon*/name
watch -n 5 'free -h; df -h /home; grep -H . /sys/class/hwmon/hwmon*/temp*_input'
```

Die D20-Datenbank sollte genau 1.476 Kacheln enthalten. Fehlt bei Intel ein
Paketwert, dient der heißeste lesbare Kern als Ersatz. Bei AMD bevorzugt PINS
Tdie vor Tctl. Tctl ist ein Steuerwert und kann von der tatsächlichen
Temperatur abweichen. Bei coretemp sind die
Temperaturen in Tausendstel Grad Celsius angegeben. Den passenden hwmon-Pfad
über den Namen zuordnen. Mit Strg+C die Anzeige beenden.

1. Im Profil ASTAP mit /usr/bin/astap_cli wählen. Brennweite, Pixelgröße
   und Binning prüfen. Ein scharfes, sternreiches FITS mit bekannter Position
   ohne Synchronisation oder Bewegung lösen. Die ermittelte Bildmitte mit
   dem bekannten Feld vergleichen. Dunkelbilder sind dafür ungeeignet.
2. Mit dem später genutzten USB-Hub, Speicher und Netzteil mindestens eine
   Stunde testen. Als Vorschlag 120 × 30 s ohne Dithering mit abgedeckter
   Hauptkamera und paralleler Guidekamera aufnehmen. Zuvor den Bedarf aus
   der gemessenen Dateigröße mal 120 plus Reserve abschätzen.
3. Temperaturverlauf, freien Speicher und Erreichbarkeit protokollieren.
   Bei wiederholten USB-Ausfällen, thermischen Warnungen oder knappem
   Speicher abbrechen. Nach Ende Dateizahl, erste und letzte Datei prüfen.

```bash
sudo journalctl -k -b | grep -Ei 'usb.*(reset|disconnect)|throttl|thermal|out of memory|oom-kill'
systemctl show pins sysupdate-api -p ActiveState -p NRestarts
```

Zeitstempel mit dem Testzeitraum abgleichen. Gewolltes Abziehen beim Aufbau
getrennt bewerten. Abschließend Montierung parken, gekühlte Kamera nach
Herstellervorgabe aufwärmen, Geräte trennen und mit `sudo poweroff` sauber
herunterfahren. Erst nach vollständigem Ausschalten die Versorgung trennen.
Wieder einschalten und Schritt 5 wiederholen. Automatisches Einschalten bei
Spannungsrückkehr hängt von der Firmware-Konfiguration des Mini-PCs ab.

## Abnahmeprotokoll

Datum, Git-HEAD, Ubuntu-Version, Kernel (`uname -r`), Gerätenamen, Treiber,
USB-Hub, Netzteil und Speicherort notieren. Für jeden Punkt OK, Fehler oder
nicht getestet eintragen. Keine Passwörter oder API-Tokens in Logs weitergeben.

| Prüfung | Ergebnis | Messwert oder Fehler mit Uhrzeit |
| --- | --- | --- |
| Build, Dienste, Neustart und Kaltstart | offen | |
| Simulator, Abbruch und Wiederaufnahme | offen | |
| Hauptkamera und Guidekamera gleichzeitig | offen | |
| Filterrad, Fokus und Montierung | offen | |
| WLAN, manueller Hotspot und Fallback | offen | |
| Samba nur lesend | offen | |
| ASTAP mit bekanntem Sternfeld | offen | |
| Dauertest | offen | Bilder, Temperaturbereich, USB-Resets, Neustarts |

Erst nach erfolgreichem Test der tatsächlich benötigten Komponenten zum
Feldeinsatz übergehen. Die [Kurzreferenz](README.md) enthält weitere
Betriebsbefehle für das Mini-PC-Profil.
