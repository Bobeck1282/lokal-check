# Lokal-Check

[English](README.md)

Zeigt, welche Integrationen in Home Assistant lokal arbeiten und welche einen
Internetdienst brauchen. Mit UniFi zeigt sie auch, welche Geräte ins Internet
dürfen und es nutzen. Sie liest nur und sendet nichts nach außen.

![Dashboard mit Scores, Geräten mit Außenkontakt, blockierten Versuchen und Cloud-Integrationen](https://raw.githubusercontent.com/Bobeck1282/lokal-check/main/docs/images/dashboard-de.png)

*Darstellung der [Dashboard-Vorlage](examples/de) mit erfundenen Geräten und Werten.*

Benötigt Home Assistant 2026.12 oder neuer.

## Installation

Über den Marketplace:

1. Im Marketplace über den Link `https://github.com/Bobeck1282/lokal-check`
   hinzufügen und installieren. In älteren HACS-Versionen geht das unter
   **Benutzerdefinierte Repositories**, Typ Integration.
2. Home Assistant neu starten, falls es dazu auffordert.
3. **Einstellungen → Geräte & Dienste → Integration hinzufügen → Lokal-Check**.

Von Hand: den Ordner `custom_components/lokal_check` nach
`/config/custom_components/` kopieren, neu starten, dann Schritt 3.

Kommt UniFi erst später dazu, lade Lokal-Check einmal neu.

## Sensoren

| Sensor | Bedeutung |
|---|---|
| Lokal-Score | Anteil lokaler Integrationen in Prozent |
| Geräte-Score | Anteil der Geräte, die lokal angebunden sind |
| Lokale Integrationen | Anzahl, Liste im Attribut `integrations` |
| Cloud-Integrationen | Anzahl, Liste im Attribut `integrations` |
| Zu prüfen | Nicht eindeutig, zählt in keinem Score mit |

Die Listen enthalten Name, Geräteanzahl und Begründung. Aktualisiert wird
stündlich und sobald sich eine Integration ändert.

## Netzwerk-Sensoren (nur mit UniFi)

Genutzt wird die Verbindung der eingerichteten UniFi-Integration. Alle Werte
gelten für 24 Stunden und werden alle 30 Minuten erneuert. Die Geräte stehen im
Attribut `devices`, bei blockierten Versuchen mit Anzahl, häufigsten Zielen und dem
Zeitpunkt des letzten Versuchs (`last_attempt`).

| Sensor | Bedeutung |
|---|---|
| Netzwerk-Score | Anteil der gezählten Geräte ohne Außenkontakt |
| Geräte mit Außenkontakt | Internet erlaubt und Verkehr vorhanden, auch sehr wenig |
| Gesperrte Geräte mit Versuchen | Firewall hat Verbindungen ins Internet blockiert |
| Gesperrte Geräte ohne Versuche | Unbekannt, solange keine vollständigen 24 Stunden vorliegen |
| Erlaubte Geräte ohne Verkehr | Dürften ins Internet, tun es aber nicht |
| Geräte mit unklarem Zugang | Firewall-Regel nicht auswertbar |
| Nicht gezählte Geräte | Gehen nicht in den Score ein |

Manche Gateways zeigen blockierte Verbindungen nur wenige Stunden. Lokal-Check
merkt sie sich deshalb selbst 24 Stunden, auch über einen Neustart. Nach der
Einrichtung oder einer Pause von mehr als 5 Stunden ist „Gesperrte Geräte ohne
Versuche“ einen Tag lang unbekannt.

Ob UniFi blockierte Verbindungen überhaupt protokolliert, hängt vom Gateway ab. Bei
UDM Pro, UCG Max, UCG Fiber und größeren Modellen ist das Protokoll der
Standard-Sperrregel [laut Ubiquiti](https://help.ui.com/hc/en-us/articles/32201256219799-Traffic-Flows-and-Traffic-Logging-in-UniFi-Network)
ab Werk aus. Schalte es dort ein, sonst können gesperrte Geräte fälschlich als „ohne
Versuche“ erscheinen.

Auch sehr wenig Verkehr zählt als Außenkontakt. Ein Gerät mit weniger als 0,01 MB in
24 Stunden fragt vielleicht nur die Uhrzeit ab (rund 150 Byte je Abfrage). Sicher
erkennen kann Lokal-Check das nicht.

Gezählt werden Geräte, die Home Assistant kennt oder die in einem eigenen VLAN
sind. Weitere Geräte nimmst du über **Konfigurieren** auf. Dort schließt du auch
Geräte aus, die nicht zum Smart Home gehören, zum Beispiel PCs, Handys oder ein
NAS. Sie stehen dann unter „Nicht gezählte Geräte“.

Bisher mit einem einzigen Gateway getestet, einem UniFi Cloud Gateway Ultra mit
zonenbasierter Firewall. Andere Gateways und die ältere Firewall ohne Zonen sind
ungetestet. Klappt die Abfrage nicht, laufen die übrigen Sensoren weiter.

### UniFi-Berechtigungen

Lokal-Check hat keinen eigenen Login. Es nutzt das Konto deiner UniFi-Integration
und liest nur. Getestet ist das bisher nur mit einem Administratorkonto. Ob ein
Konto mit reinen Leserechten (View Only) ausreicht, ist nicht bekannt. Schränkst du
das Konto ein, können Netzwerkwerte fehlen, und die UniFi-Integration selbst
[bietet weniger Funktionen](https://www.home-assistant.io/integrations/unifi).

## So wird bewertet

- Grundlage ist die `iot_class` im Manifest jeder Integration.
- Helfer und interne Funktionen (Template, Supervisor, Sonne ...) zählen nicht.
- Cloud-Funktionen von Home Assistant selbst, Google Cast, die Handy-App und
  KI-Anbindungen landen unter „Zu prüfen“.
- Deaktivierte und ignorierte Integrationen zählen nicht.
- Geräte, die nur der Router kennt (Handys, Konsolen ...), zählen nicht im
  Geräte-Score.

Falsche Einstufungen korrigierst du über **Konfigurieren** bei der Integration.

## Grenzen

- Der Lokal-Score bewertet nur die Integration. Ein lokal eingebundenes Gerät
  kann trotzdem seinen Hersteller kontaktieren. Das zeigen die Netzwerk-Sensoren.
- Ziele erlaubter Verbindungen zeigt Lokal-Check nicht, nur die Datenmenge. Das
  getestete Gateway liefert sie nicht, größere Modelle wie das UCG Fiber schon.
- Ob diese Datenmenge nur Internetverkehr enthält, ist nicht gesichert. Beim
  getesteten Gateway zählt lokaler Verkehr offenbar nicht mit. Falls doch, kann ein
  erlaubtes Gerät fälschlich als Gerät mit Außenkontakt erscheinen. Gesperrte
  Geräte betrifft das nicht.
- „Gesperrt“ lässt einzelne Ausnahmen wie Zeitserver zu (`allowed_exceptions`).
- Die UniFi-Abfragen sind teils inoffiziell und können nach einem Update ausfallen.
- Nur über YAML eingerichtete Integrationen werden nicht erfasst.
- Ein Gerät, das über zwei Integrationen eingebunden ist, zählt im Geräte-Score
  zweimal.

## Datenschutz

- Lokal-Check sendet nichts nach außen und ändert nichts in UniFi.
- Blockierte Versuche speichert es 24 Stunden in Home Assistant, mit MAC-Adresse
  und Ziel. Beim Entfernen der Integration werden sie gelöscht.
- Die Sensorlisten enthalten Gerätenamen und Zieladressen. Schwärze sie, bevor du
  Bildschirmfotos teilst.
- Die Diagnosedatei enthält nur Feldnamen und Anzahlen, keine Adressen, Namen
  oder Zugangsdaten.

## Dashboard und Benachrichtigung

Vorlagen liegen in [examples/de](examples/de): eine Dashboard-Ansicht, Listen
dazu und eine Automation, die neuen Außenkontakt aufs Handy meldet. Ein Tipp auf eine
Anzeige oder Kachel öffnet die passende Liste, zum Beispiel was nicht lokal ist.
Sensornamen, Handy und Pfad musst du anpassen.

Für viele Geräte gibt es im Forum eine
[Variante mit Suche, Sortierung und aufklappbaren Listen](https://community.simon42.com/t/integration-lokal-check-wie-lokal-ist-euer-smart-home-wirklich/99080/23).
Sie stammt aus der Community und braucht die Flex Table Card und die Expander Card.

Einfache Markdown-Karte:

```yaml
type: markdown
title: Braucht die Cloud
content: >
  {% for i in state_attr('sensor.lokal_check_cloud_integrationen',
  'integrations') or [] %}

  - **{{ i.name }}** ({{ i.devices }} Geräte): {{ i.reason }}

  {% endfor %}
```

## Fehler melden

Bitte als [Issue](https://github.com/Bobeck1282/lokal-check/issues), möglichst mit
der Diagnosedatei: **Einstellungen → Geräte & Dienste → Lokal-Check → ⋮ →
Diagnose herunterladen**.

## Tests

```
python -m unittest discover tests
```

Tests mit echtem Home Assistant (nur Linux und macOS):

```
pip install -r requirements_test.txt
pytest tests_ha
```

## Lizenz

[MIT](LICENSE). Kein offizielles Projekt von Home Assistant oder Ubiquiti.
