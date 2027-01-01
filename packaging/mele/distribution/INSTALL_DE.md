# PINS auf Ubuntu Server 24.04 oder 26.04 LTS (amd64)

Für den MeLE Quieter 3Q mit Intel N5105 das Standardabbild amd64 verwenden. Der Installer benötigt systemd, ein normales Benutzerkonto mit sudo-Rechten sowie Internet für Ubuntu-Pakete und den ASTAP-D20-Katalog. Er installiert Systemdienste, USB-Regeln und Netzwerkpakete. Profile und Aufnahmen vorher sichern. Für die Ersteinrichtung LAN und eine lokale Konsole bereithalten.

Diese Anleitung gilt für beide Ubuntu-Versionen. Führe die Schritte direkt auf dem MeLE in Bash aus. Für den öffentlichen Download brauchst du kein GitHub-Konto.

## 1. Ubuntu vorbereiten

```bash
grep PRETTY_NAME /etc/os-release
dpkg --print-architecture
whoami
sudo apt update
sudo apt install -y curl
```

Erwartet werden Ubuntu 24.04.x oder 26.04.x, `amd64` und ein Benutzername ungleich `root`. Verwende für Updates dasselbe Konto. Bei einem Fehler anhalten.

## 2. Archiv und Prüfsummen herunterladen

Der Block wählt das Archiv passend zur installierten Ubuntu-Version. Für eine andere [Veröffentlichung](https://github.com/Flashy-GER-Astro/pins/releases) passe `tag` an. Führe die Schritte 2 bis 4 im selben Terminal aus.

```bash
tag=v1.1.0-x64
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

Beide Dienste müssen `active` melden. Öffne im lokalen Netz `http://<LAN-IP-des-MeLE>:5000/`, zum Beispiel `http://192.168.1.50:5000/`.

### Regionale Einstellungen im Assistenten

Ab `pins-mele-system` 1.0.7 in Schritt 4 alle vier Werte auswählen. Das WLAN-Land muss dem Einsatzort entsprechen. Über LAN verbunden bleiben und per SSH oder an der Konsole ausführen:

```bash
sudo pins-mele region-setup
```

Innerhalb von drei Minuten **Änderungen anwenden** wählen und ggf. die WLAN-Warnung bestätigen. Die angezeigten Werte im Terminal prüfen und innerhalb von 90 Sekunden mit `ja` bestätigen. Für jeden weiteren Versuch den Befehl neu starten. Die Tastaturbelegung gilt nach dem Neustart für die lokale Konsole.

### WLAN und Hotspot ab pins-mele-system 1.0.8

Über LAN verbunden bleiben. Mit `nmcli device status` prüfen, ob NetworkManager den WLAN-Adapter verwaltet. Die Weboberfläche sendet Kennwörter über HTTP im Klartext. Nur in einem vertrauenswürdigen, isolierten Netz verwenden. Alternativ per SSH mit `sudo pins-mele wifi "Mein-WLAN"` verbinden.

1. In Schritt 5 nach Netzen suchen. Das WPA-Personal-Netz auswählen, Kennwort und automatische Verbindung festlegen.
2. Vor dem Verbinden per SSH `sudo pins-mele wifi-setup` ausführen. Innerhalb von drei Minuten in der Oberfläche verbinden. Aktion, Adapter und Netz im Terminal prüfen und innerhalb von 15 Sekunden mit `ja` bestätigen.
3. Im Netzwerkbereich für **PINS-MeLE** zunächst ein eigenes Kennwort (8–63 Byte), optional Frequenzband und Kanal speichern. Danach den Hotspot einschalten. **Für jede Aktion Schritt 2 mit neuer Freigabe wiederholen.** Der Wechsel trennt die WLAN-Verbindung am selben Adapter.
4. Der manuelle Hotspot gilt für die laufende Sitzung. Der Modus **Auto** aktiviert den dauerhaften Hotspot-Fallback, wenn weder LAN noch WLAN verbunden ist. Mit `sudo pins-mele fallback-off` den Timer deaktivieren.

Bei fehlenden Netzen den Adapter und `nmcli device wifi list` prüfen. Die Weboberfläche kann auf zwischengespeicherte Ergebnisse zurückgreifen.

## 6. Autostart testen

Wenn keine Aufnahme läuft, starte den MeLE neu. Die SSH-Verbindung wird getrennt.

```bash
sudo reboot
```

Melde dich erneut an und wiederhole Schritt 5. Bei Fehlern prüfe die Dienstprotokolle.

```bash
sudo journalctl -b -u pins -u sysupdate-api -n 100 --no-pager
```

Teste vor dem Feldeinsatz zuerst die Simulatoren, dann Kamera, Montierung, Fokussierer und Netzwerk.
