# PINS auf Ubuntu Server 24.04 oder 26.04 LTS (amd64)

Für den MeLE Quieter 3Q mit Intel N5105 das Standardabbild amd64 verwenden. Der Installer benötigt systemd, ein normales Benutzerkonto mit sudo-Rechten sowie Internet für Ubuntu-Pakete und den ASTAP-D20-Katalog. Er installiert Systemdienste, USB-Regeln und Netzwerkpakete. Profile und Aufnahmen vorher sichern. Für die Ersteinrichtung LAN und eine lokale Konsole bereithalten.

## Archiv auswählen

Mit `grep PRETTY_NAME /etc/os-release` die Version prüfen. Für 24.04.x das Archiv mit `ubuntu24.04-amd64.tar.gz` wählen, für 26.04.x entsprechend `ubuntu26.04-amd64.tar.gz`. Das passende Archiv und die zugehörige Datei `SHA256SUMS` aus derselben vertrauenswürdigen Quelle in einen leeren Ordner legen. Die Verfügbarkeit hängt vom jeweiligen Release ab. Ein Quellcodearchiv von GitHub enthält keine fertigen Pakete.

## Prüfen und installieren

Im Downloadordner als künftiger PINS-Benutzer in Bash ausführen. Bei einem Fehler abbrechen und die Version, die Prüfsumme und den Zielordner prüfen. Für einen erneuten Versuch einen neuen Ordner verwenden.

```bash
(
  set -e
  . /etc/os-release
  [[ "$ID" == ubuntu && ( "$VERSION_ID" == 24.04 || "$VERSION_ID" == 26.04 ) ]]
  [[ "$(dpkg --print-architecture)" == amd64 && "$EUID" != 0 ]]
  shopt -s nullglob
  archives=(pins-*-x64-ubuntu"$VERSION_ID"-amd64.tar.gz)
  [[ ${#archives[@]} == 1 ]]
  archive="${archives[0]}"
  grep -Fqx "$(sha256sum "$archive")" SHA256SUMS
  dest="${archive%.tar.gz}"
  [[ ! -e "$dest" ]]
  tar -xzf "$archive"
  cd "$dest"
  bash install.sh
)
```

Der Installer prüft zehn DEB-Pakete einschließlich OpenCV und LibXISF. Er startet PINS unter dem angemeldeten Konto. Weder ein Compiler noch das .NET-SDK sind für die Archivinstallation erforderlich. Auf Ubuntu 26.04 fehlt bei OpenCV 4.11 das FFmpeg-Video-Backend.

## Nach der Installation

Mit `systemctl is-active pins sysupdate-api` beide Dienste prüfen. Die Adresse zeigt `ip -br -4 addr`. Im lokalen Netz `http://<IP-des-MeLE>:5000/` öffnen. Nach einem Neustart erneut prüfen. Bei Fehlern hilft `sudo journalctl -b -u pins -u sysupdate-api -n 100 --no-pager`.

Vor dem Feldeinsatz die Simulatoren und anschließend Kamera, Montierung, Fokussierer und Netzwerk am MeLE testen. Bei Updates dasselbe Konto und ein Archiv für die installierte Ubuntu-Version verwenden.
