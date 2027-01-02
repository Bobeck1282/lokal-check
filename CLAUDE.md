# Lokal-Check: Notizen für die Weiterarbeit

Home-Assistant-Integration, die zeigt, wie lokal ein Smart Home läuft und welche
Geräte Kontakt nach außen haben. Stand: 0.4.2, läuft auf Home Assistant 2026.12.

## Aufbau

- `analyzer.py`, `network.py`, `shape.py`: reine Logik ohne Home-Assistant-Importe,
  deshalb einzeln testbar. Neue Regeln gehören hierher und bekommen einen Test.
- `coordinator.py`: bewertet die Integrationen (stündlich).
- `network_coordinator.py`: holt UniFi-Daten (alle 30 Minuten, erste Abfrage im
  Hintergrund). Fällt UniFi aus, müssen die übrigen Sensoren weiterlaufen.
- `diagnostics.py`: anonym, keine Adressen, Namen oder Zugangsdaten.

Tests: `python -m unittest discover tests` (reine Logik) und `pytest tests_ha`
(mit echtem Home Assistant, Linux/macOS). GitHub führt beide bei jedem Hochladen
aus, dazu die Prüfungen des Marketplace und hassfest.

`README.md` (englisch) und `README.de.md` sowie `examples/en` und `examples/de`
immer gemeinsam ändern.

## Entscheidungen

- UniFi wird nur gelesen. Genutzt wird die offene Verbindung der vorhandenen
  UniFi-Integration (`entry.runtime_data.api`), kein eigener Login.
- Verkehr eines gesperrten Geräts zählt nicht als Außenkontakt.
- Das getestete Gateway zeigt blockierte Verbindungen nur rund 6 Stunden. Deshalb
  merkt sich `FlowMemory` sie 24 Stunden, gespeichert im HA-Speicher.
- Jeder Verkehr eines erlaubten Geräts ist Außenkontakt, auch eine Zeitabfrage. Die
  Grenze von 10 KB aus 0.4.1 wurde nach einem Einwand aus dem Forum zurückgenommen,
  weil sie Kontakt verdeckt. Kleine Mengen werden nur nicht auf 0 gerundet.
- Fehlende Daten ergeben "unbekannt", nie 0.
- Nicht auswertbare Firewall-Regeln ergeben "unklar", es wird nicht geraten.
- Gezählt werden Geräte, die Home Assistant kennt, oder die in einem eigenen VLAN
  sind, dazu die Auswahl in den Optionen.
- Ziele erlaubter Verbindungen liefert das getestete Gateway nicht.

## Veröffentlichung

- Version im Manifest erhöhen, dann ein GitHub-Release mit demselben Tag anlegen.
  Ein Tag allein reicht dem Marketplace nicht.
- Zuerst als Link anbieten. Aufnahme in den Katalog (`hacs/default`) erst nach
  Rückmeldungen anderer Nutzer.

## Offen

- [ ] Mit anderen UniFi-Gateways, einfacher Firewall ohne Zonen und mehreren
      UniFi-Einträgen testen
- [ ] UDM Pro, UCG Max, UCG Fiber und größere Modelle protokollieren laut Ubiquiti auch
      erlaubte Verbindungen. Klären, ob sich die Ziele abfragen lassen
- [ ] Bei diesen Gateways ist das Protokoll der Standard-Sperrregel ab Werk aus. Prüfen,
      ob sich das erkennen lässt, damit „ohne Versuche“ dann unbekannt bleibt
- [ ] Kommt UniFi nach der Einrichtung dazu, muss Lokal-Check neu geladen werden
- [ ] Meldung erkennt Geräte am Namen, Umbenennen löst eine Meldung aus
- [ ] Kommentare im Code sind deutsch

## Regeln

- Nie echte MAC-Adressen, IP-Adressen, Gerätenamen oder Zugangsdaten einchecken.
