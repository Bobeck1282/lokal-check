# Lokal-Check: Notizen für die Weiterarbeit

Home-Assistant-Integration, die zeigt, wie lokal ein Smart Home läuft und welche
Geräte Kontakt nach außen haben. Stand: 0.2.2, läuft auf Home Assistant 2026.12.

## Aufbau

- `analyzer.py`, `network.py`, `shape.py`: reine Logik ohne Home-Assistant-Importe,
  deshalb einzeln testbar. Neue Regeln gehören hierher und bekommen einen Test.
- `coordinator.py`: bewertet die Integrationen (stündlich).
- `network_coordinator.py`: holt UniFi-Daten (alle 30 Minuten, erste Abfrage im
  Hintergrund). Fällt UniFi aus, müssen die übrigen Sensoren weiterlaufen.
- `diagnostics.py`: anonym, keine Adressen, Namen oder Zugangsdaten.

Tests: `python -m unittest discover tests`

## Entscheidungen

- UniFi wird nur gelesen. Genutzt wird die offene Verbindung der vorhandenen
  UniFi-Integration (`entry.runtime_data.api`), kein eigener Login.
- Verkehr eines gesperrten Geräts zählt nicht als Außenkontakt.
- Das getestete Gateway zeigt blockierte Verbindungen nur rund 6 Stunden. Deshalb
  merkt sich `FlowMemory` sie 24 Stunden, gespeichert im HA-Speicher.
- Fehlende Daten ergeben "unbekannt", nie 0.
- Nicht auswertbare Firewall-Regeln ergeben "unklar", es wird nicht geraten.
- Gezählt werden Geräte, die Home Assistant kennt, oder die in einem eigenen VLAN
  sind, dazu die Auswahl in den Optionen.
- Ziele erlaubter Verbindungen liefert das getestete Gateway nicht.

## Offen vor einer Veröffentlichung

- [ ] Lizenz wählen und als `LICENSE` ablegen
- [ ] GitHub-Repository, danach `documentation`, `issue_tracker` und `codeowners`
      im Manifest eintragen
- [ ] Aktuelle Anforderungen von Marketplace/HACS nachlesen und erfüllen
- [ ] README auf Englisch, mit Bildern ohne echte Gerätenamen
- [ ] Fest eingebaute deutsche Fehlertexte übersetzbar machen
- [ ] Mit anderen UniFi-Gateways, einfacher Firewall ohne Zonen und ganz ohne
      UniFi testen
- [ ] Automatische Tests mit echtem Home Assistant (Einrichtung, Optionen)
- [ ] Beispiele in `beispiele/` von festen Sensor- und Handynamen lösen
- [ ] Meldung erkennt Geräte am Namen, Umbenennen löst eine Meldung aus

## Regeln

- Nie echte MAC-Adressen, IP-Adressen, Gerätenamen oder Zugangsdaten einchecken.
