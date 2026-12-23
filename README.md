# Lokal-Check

Zeigt, welche Integrationen in Home Assistant lokal arbeiten und welche einen
Internetdienst brauchen. Mit UniFi zeigt sie auch, welche Geräte ins Internet
dürfen und es nutzen. Sie liest nur und sendet nichts nach außen.

Benötigt Home Assistant 2026.12 oder neuer.

## Installation

1. Den Ordner `custom_components/lokal_check` nach `/config/custom_components/`
   kopieren, zum Beispiel über die Samba-Freigabe `config`.
2. Home Assistant neu starten.
3. **Einstellungen → Geräte & Dienste → Integration hinzufügen → Lokal-Check**.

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
Attribut `devices`.

| Sensor | Bedeutung |
|---|---|
| Netzwerk-Score | Anteil der gezählten Geräte ohne Außenkontakt |
| Geräte mit Außenkontakt | Internet erlaubt und Verkehr vorhanden |
| Gesperrte Geräte mit Versuchen | Firewall hat Verbindungen ins Internet blockiert |
| Gesperrte Geräte ohne Versuche | Unbekannt, solange keine vollständigen 24 Stunden vorliegen |
| Erlaubte Geräte ohne Verkehr | Dürften ins Internet, tun es aber nicht |
| Geräte mit unklarem Zugang | Firewall-Regel nicht auswertbar |
| Nicht gezählte Geräte | Gehen nicht in den Score ein |

Manche Gateways zeigen blockierte Verbindungen nur wenige Stunden. Lokal-Check
merkt sie sich deshalb selbst 24 Stunden, auch über einen Neustart. Nach der
Einrichtung oder einer Pause von mehr als 5 Stunden ist „Gesperrte Geräte ohne
Versuche“ einen Tag lang unbekannt.

Gezählt werden Geräte, die Home Assistant kennt oder die in einem eigenen VLAN
sind. Weitere Geräte nimmst du über **Konfigurieren** auf.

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
- Ziele erlaubter Verbindungen liefert UniFi nicht, nur die Datenmenge.
- „Gesperrt“ lässt einzelne Ausnahmen wie Zeitserver zu (`allowed_exceptions`).
- Die UniFi-Abfragen sind teils inoffiziell und können nach einem Update ausfallen.
- Nur über YAML eingerichtete Integrationen werden nicht erfasst.
- Ein Gerät, das über zwei Integrationen eingebunden ist, zählt im Geräte-Score
  zweimal.

## Karte fürs Dashboard

Markdown-Karte. Den Namen des Sensors bei Bedarf anpassen:

```yaml
type: markdown
title: Braucht die Cloud
content: >
  {% for i in state_attr('sensor.buro_lokal_check_cloud_integrationen',
  'integrations') or [] %}

  - **{{ i.name }}** ({{ i.devices }} Geräte): {{ i.reason }}

  {% endfor %}
```

## Tests

```
python -m unittest discover tests
```
