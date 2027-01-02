# P.I.N.S für x64-Mini-PCs auf Ubuntu Server 24.04 oder 26.04 LTS (amd64)

Verwende Ubuntu Server 24.04 oder 26.04 LTS (`amd64`) auf einem Mini-PC mit Intel- oder AMD-Prozessor und x86-64-v2-Unterstützung.

- **Mindestleistung** – Intel Celeron N5105 oder vergleichbar.
- **Empfohlen** – Intel N100 oder schneller bzw. ein vergleichbarer AMD-Prozessor.

Der Installer benötigt systemd, ein normales Benutzerkonto mit sudo-Rechten sowie Internet für Ubuntu-Pakete und den ASTAP-D20-Katalog. Er installiert Systemdienste, USB-Regeln und Netzwerkpakete. Profile und Aufnahmen vorher sichern. Für die Ersteinrichtung LAN und eine lokale Konsole bereithalten.

Diese Anleitung gilt für beide Ubuntu-Versionen. Führe die Schritte direkt auf dem Mini-PC in Bash aus. Für den öffentlichen Download brauchst du kein GitHub-Konto.

## 1. Ubuntu vorbereiten

```bash
grep PRETTY_NAME /etc/os-release
dpkg --print-architecture
whoami
sudo apt update
sudo apt install -y curl
```

Erwartet werden Ubuntu 24.04.x oder 26.04.x, `amd64` und ein Benutzername ungleich `root`. Verwende für Updates dasselbe Konto. Bei einem Fehler anhalten.

Für Beta 1 die INSTALL_DE.md aus den Release-Dateien verwenden. Die Vorlage im Repository verweist auf eine ältere Version ohne die neuen Browserfunktionen.

## 2. Archiv und Prüfsummen herunterladen

Der Block wählt das Archiv passend zur installierten Ubuntu-Version. Für eine andere [Veröffentlichung](https://github.com/Flashy-GER-Astro/pins/releases) passe `tag` an. Führe die Schritte 2 bis 4 im selben Terminal aus.

```bash
tag=v1.1.2-x64
. /etc/os-release
archive="pins-${tag#v}-ubuntu${VERSION_ID}-amd64.tar.gz"
url="https://github.com/Flashy-GER-Astro/pins/releases/download/$tag"
work=$(mktemp -d "$HOME/pins-install.XXXXXXXX")
(
  set -e
  [[ "$ID" == ubuntu && ( "$VERSION_ID" == 24.04 || "$VERSION_ID" == 26.04 ) ]]
  [[ "$(dpkg --print-architecture)" == amd64 && "$EUID" != 0 ]]
  cd "${work:?}"
  curl -fLO "$url/$archive"
  curl -fLO "$url/SHA256SUMS"
)
```

Falls du beide Dateien bereits hast, kannst du statt des Downloads in ihren Ordner wechseln und Folgendes ausführen.

```bash
work="$PWD"
. /etc/os-release
archive=$(find . -maxdepth 1 -name "pins-*-x64-ubuntu${VERSION_ID}-amd64.tar.gz" -printf '%f\n')
```

In diesem Ordner darf nur ein passendes Archiv liegen.

## 3. Prüfsumme kontrollieren

```bash
check_pins() (
  set -eo pipefail
  cd "${work:?}"
  grep -Fx -- "$(sha256sum "${archive:?}")" SHA256SUMS | sha256sum -c -
)
check_pins
```

Nur fortfahren, wenn der Archivname mit `OK` erscheint. Andernfalls beide Dateien erneut aus demselben Release herunterladen.

## 4. PINS installieren

```bash
(
  set -e
  check_pins
  cd "${work:?}"
  dest="${archive%.tar.gz}"
  [[ ! -e "$dest" ]]
  tar -xzf "$archive"
  cd "$dest"
  bash install.sh
)
```

Starte den Block als normaler Benutzer. Der Installer fordert bei Bedarf das sudo-Passwort an. Bei einem erneuten Versuch einen frischen Ordner verwenden.

Der Installer prüft zehn DEB-Pakete einschließlich OpenCV und LibXISF. Er startet PINS unter dem angemeldeten Konto. Weder ein Compiler noch das .NET-SDK sind für die Archivinstallation erforderlich. Auf Ubuntu 26.04 fehlt bei OpenCV 4.11 das FFmpeg-Video-Backend.

## 5. Dienste und Touch-N-Stars prüfen

```bash
systemctl is-active pins sysupdate-api
hostname -I
```

Beide Dienste müssen `active` melden. Öffne im lokalen Netz `http://<LAN-IP-des-Mini-PC>:5000/`, zum Beispiel `http://192.168.1.50:5000/`.

### Region, WLAN und Hotspot im Browser

Bei Neuinstallationen ist der Admin-Code-Schutz zunächst aus. Updates behalten die bisherige Einstellung bei. Wähle zu Beginn des Assistenten unter **Höhere Sicherheit**, ob Systemänderungen den Admin-Code erfordern. Unter **Einstellungen → System → Admin-Code-Schutz** kannst du die Wahl ändern. Beim Einschalten zeigt der Browser den Code einmal an. Zum Ausschalten brauchst du den aktuellen Code. Du kannst ihn lokal mit `sudo pins-mele admin-code` abrufen. Nach einem Update die Seite neu laden.

Bleib über LAN verbunden. Verwende ein isoliertes, vertrauenswürdiges Netz, da HTTP den Code und die WLAN-Kennwörter unverschlüsselt überträgt. Bei aktiviertem Schutz gilt die Browserfreigabe für dieses Gerät bis zu 15 Minuten oder bis zum Neuladen.

1. Unter **Regionale Einstellungen** Zeitzone, Sprache, Tastatur und WLAN-Land am Einsatzort auswählen und **Änderungen anwenden** wählen. Die lokale Tastaturbelegung gilt nach dem Neustart.
2. Unter **WLAN** bei Bedarf das WPA-Personal-Netz auswählen, Kennwort und automatische Verbindung festlegen und verbinden.
3. Unter **PINS Management** auf **Field hotspot** klicken. Ein einzelner von NetworkManager verwalteter WLAN-Adapter mit AP-Unterstützung genügt. Die WLAN-Suche kann ausgeschaltet bleiben. Beim ersten Mal das Kennwort für **PINS-MeLE** (8–63 Byte), optional Band und Kanal speichern. Danach startet der Hotspot. Die WLAN-Clientverbindung auf demselben Adapter endet, LAN bleibt verfügbar.
4. Über **Automatic fallback** zurückschalten. Der automatische Modus bleibt nach einem Neustart aktiv. Solange LAN verbunden ist, darf WLAN als getrennt erscheinen. Ohne LAN und WLAN startet der Fallback-Hotspot. Der manuelle Feldmodus gilt bis zum Neustart oder Moduswechsel.

### INDI-Geräte auswählen

Im Assistenten einen vorhandenen Treiber oder zum Testen den Simulator wählen.
Bei Bedarf nach dem Hersteller suchen und bei aktiviertem Schutz die Aktivierung
mit dem Admin-Code freigeben. Atik und Starlight Xpress schalten jeweils Kamera und Filterrad
gemeinsam frei. Auch Bee Focuser, Bresser EXOS-2 und Celestron AUX sind offline
enthalten. Danach den Treiber in der aktualisierten Liste auswählen.
Für Flat-Panels stehen die vorhandenen INDI-Treiber zur Verfügung.
Die Liste zeigt verfügbare Treiber an, auch wenn kein Gerät angeschlossen ist.

### ASTAP-Sternkataloge

Unter **Sternkarte** oder in den Plate-Solver-Einstellungen zeigt die Oberfläche die erkannten Kataloge an. D20 ist bei der Standardinstallation bereits vorhanden. Für eine Empfehlung Brennweite, Pixelgröße und Sensorabmessungen im Profil eintragen. Wenn ein Katalog fehlt oder unvollständig ist, den gewünschten Eintrag auswählen und bei aktiviertem Schutz die Installation mit dem Admin-Code freigeben. Der Mini-PC benötigt Internetzugang und den angezeigten freien Speicher. Die Installation läuft beim Wechsel zum nächsten Schritt weiter.

### Guiding und System

Der Assistent bevorzugt den internen Guider. Für Dithering einen entsprechenden Schritt oder Trigger in der Sequenz ergänzen. PHD2 ist optional und muss separat laufen. Unter **PINS → System** kannst du die Uhrzeit vom Browser übernehmen und im Expertenmodus den Swap-Speicher anpassen. Vor Neustart oder Ausschalten Aufnahmen beenden und die Montierung parken.

### PINS aktualisieren

Für Beta-Versionen **Pre-Release** wählen. Bei Quellinstallationen und älteren Paketen ohne gespeicherten Release-Tag zuerst einmal das passende aktuelle Archiv nach Schritt 2 bis 4 installieren.

Im Assistenten oder unter **PINS → Upgrade** den Kanal **Stable** oder
**Pre-Release** wählen. Die Oberfläche zeigt das zu Ubuntu passende Archiv.
Vor der Installation laufende Aufnahmen und Sequenzen beenden und das Update
bei aktiviertem Schutz mit dem Admin-Code freigeben. Der Installationsverlauf erscheint nach
der Wiederverbindung erneut. Für die Installation per SSH **Manuell** wählen.
Bei Fehlern zeigt `sudo journalctl -u pins-mele-update.service` das vollständige Protokoll.

## 6. Autostart testen

Wenn keine Aufnahme läuft, starte den Mini-PC neu. Die SSH-Verbindung wird getrennt.

```bash
sudo reboot
```

Melde dich erneut an und wiederhole Schritt 5. Bei Fehlern prüfe die Dienstprotokolle.

```bash
sudo journalctl -b -u pins -u sysupdate-api -n 100 --no-pager
```

Teste vor dem Feldeinsatz zuerst die Simulatoren, dann Kamera, Montierung, Fokussierer und Netzwerk.
