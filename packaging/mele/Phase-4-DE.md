# Phase 4 – PINS auf dem MeLE Quieter 3Q

Für den Celeron N5105 mit 8 GB RAM und Ubuntu Server 24.04 LTS (amd64).
Die Anleitung beginnt mit einem installierten Ubuntu. Für die Ersteinrichtung
LAN mit Internet, Monitor und Tastatur anschließen. Astrozubehör zunächst
abgezogen lassen. Ein Smartphone oder Notebook im selben Netz bereithalten.
Alle Tests unten sind auf dem MeLE noch offen.

## 1. Ubuntu vorbereiten – an der Konsole des MeLE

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

Erwartet werden Ubuntu 24.04.x, amd64 und ein Benutzer außer root. Für den
Quellbuild vorsorglich 30 GB freien Platz einplanen, zusätzlich Platz für Bilder.
Bei 8 GB RAM sind 2–4 GB Swap als Reserve sinnvoll. Bei wenig Speicher
mit `BUILD_JOBS=1` starten. Benutzer, LAN-IP und SSH-Fingerabdruck notieren. Nur im vertrauenswürdigen
lokalen Netz arbeiten. Keine Ports ins Internet weiterleiten.

## 2. Auf dem MeLE anmelden

Direkt an der Konsole mit Schritt 3 fortfahren oder von Windows aus in
PowerShell per SSH anmelden. Benutzer und IP-Adresse anpassen. Beim ersten
Verbindungsaufbau den SSH-Fingerabdruck mit dem aus Schritt 1 vergleichen.

```powershell
ssh alex@192.168.1.50
```

Alle weiteren Shell-Befehle laufen auf dem MeLE in Bash.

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
ls packaging/mele/{build.sh,pins-mele,mele.py}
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

```bash
systemctl is-active pins sysupdate-api NetworkManager
curl -fsS http://127.0.0.1:8000/health
timedatectl
ip -br -4 addr
cd "$HOME/pins-mele-src" && bash packaging/mele/check.sh
```

Dreimal „active“, im JSON „ok“ und erfolgreiche Offline-Checks erwarten.
Am Smartphone im LAN etwa `http://192.168.1.50:5000` mit der tatsächlichen
MeLE-IP öffnen. Touch-N-Stars muss die Geräteansicht laden. Vor dem Feldtest
Uhrzeit, Zeitzone und Standort im Profil kontrollieren. Die System-API ist
lesend. Für Änderungen die lokalen Befehle unten verwenden.

Jetzt ohne laufende Aufnahme `sudo reboot` ausführen. Die SSH-Verbindung
endet. Nach dem Start erneut anmelden, Dienstprüfung und Browseraufruf ohne
manuellen Dienststart wiederholen. Bei Problemen die aktuelle IP prüfen.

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

## 7. USB und echte Geräte einzeln testen

In einem zweiten SSH-Fenster `sudo journalctl -kf` mitlaufen lassen.
Jedes Gerät einzeln anschließen, die vom Hersteller vorgesehene Stromversorgung
benutzen und nach jedem Anschluss vergleichen.

```bash
lsusb
lsusb -t
ls -l /dev/serial/by-id/ 2>/dev/null
id
systemctl show pins -p User
```

Nicht jedes USB-Gerät erzeugt einen seriellen Port. Bei seriellen Geräten
nach Möglichkeit den stabilen by-id-Pfad wählen. Bei „Permission denied“
Gerätegruppe und Dienstkonto prüfen. Nur falls der Port der Gruppe dialout
gehört und der Dienst unter dem eigenen Konto läuft, mit
`sudo usermod -aG dialout "$USER"` ergänzen und neu starten. Keine globalen
Schreibrechte vergeben.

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
   angezeigte IPv4-Adresse des MeLE ohne Präfix mit Port 5000 aufrufen und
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
   WLAN-Verbindung verhindert den Start. Ein laufender Hotspot bleibt aktiv.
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
find /usr/share/astap/data -iname 'd20*.1476' | wc -l
grep -H . /sys/class/hwmon/hwmon*/name
watch -n 5 'free -h; df -h /home; grep -H . /sys/class/hwmon/hwmon*/temp*_input'
```

Die D20-Datenbank sollte genau 1.476 Kacheln enthalten. Bei coretemp sind die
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
Spannungsrückkehr hängt von der Firmware-Konfiguration des MeLE ab.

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
Betriebsbefehle für das MeLE-Profil.
