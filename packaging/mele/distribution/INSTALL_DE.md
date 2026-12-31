# PINS für Ubuntu Server 24.04 LTS (amd64)

Für einen MeLE Quieter 3Q mit systemd. Verwende ein normales Konto mit sudo-Rechten. Sichere vorhandene Profile, Bilder und Netzwerkeinstellungen. Die Installation richtet systemweite Dienste, USB-Regeln und Netzwerkpakete ein. Nutze für die Ersteinrichtung LAN und halte eine lokale Konsole bereit.

Lade das PINS-Archiv, SHA256SUMS und beide INSTALL-Dateien aus demselben GitHub-Release in ein leeres Verzeichnis. Öffne dort ein Terminal. Ubuntu-Pakete und der ASTAP-D20-Katalog werden über das Internet geladen.

```bash
sha256sum -c SHA256SUMS &&
tar -xzf pins-*-x64-ubuntu24.04-amd64.tar.gz &&
cd pins-*-x64-ubuntu24.04-amd64 &&
bash install.sh
```

Öffne nach erfolgreicher Prüfung im lokalen Netz `http://<IP-des-MeLE>:5000/`. Die Adresse zeigt `ip -br -4 addr`. Prüfe vor dem ersten Einsatz Kamera, Montierung und Fokussierer. Bei Fehlern hilft `journalctl -u pins.service -u sysupdate-api.service -n 100`.
