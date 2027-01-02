# Lokal-Check

[Deutsch](README.de.md)

Shows which Home Assistant integrations work locally and which need an internet
service. With UniFi it also shows which devices may reach the internet and which
ones do. It only reads and sends nothing to the outside.

"Lokal" is German for "local". The integration is available in English and German.

![Dashboard with scores, devices with outside contact, blocked attempts and cloud integrations](https://raw.githubusercontent.com/Bobeck1282/lokal-check/main/docs/images/dashboard-en.png)

*Illustration of the [dashboard template](examples/en) with made-up devices and values.*

Requires Home Assistant 2026.12 or newer.

## Installation

Through the Marketplace:

1. Add `https://github.com/Bobeck1282/lokal-check` from its link in the
   Marketplace and install it. In older HACS versions, use
   **Custom repositories**, type Integration.
2. Restart Home Assistant if it asks you to.
3. **Settings → Devices & services → Add integration → Lokal-Check**.

By hand: copy the folder `custom_components/lokal_check` to
`/config/custom_components/`, restart, then continue with step 3.

If you add UniFi later, reload Lokal-Check once.

## Sensors

| Sensor | Meaning |
|---|---|
| Local score | Share of local integrations in percent |
| Device score | Share of devices that are connected locally |
| Local integrations | Number, list in the `integrations` attribute |
| Cloud integrations | Number, list in the `integrations` attribute |
| To check | Not clear, does not count in any score |

The lists contain the name, the number of devices and the reason. They update
every hour and whenever an integration changes.

## Network sensors (UniFi only)

These use the connection of your existing UniFi integration. All values cover
24 hours and update every 30 minutes. The devices are in the `devices` attribute.
For blocked attempts it includes the count, the top destinations and the time of the
last attempt (`last_attempt`).

| Sensor | Meaning |
|---|---|
| Network score | Share of counted devices without outside contact |
| Devices with outside contact | Internet allowed and traffic seen, even very little |
| Blocked devices with attempts | The firewall blocked connections to the internet |
| Blocked devices without attempts | Unknown until a full 24 hours have been observed |
| Allowed devices without traffic | May use the internet but do not |
| Devices with unclear access | A firewall rule could not be evaluated |
| Devices not counted | Not part of the score |

Some gateways show blocked connections for a few hours only. Lokal-Check
therefore remembers them for 24 hours itself, even across a restart. After setup,
or after a gap of more than 5 hours, "Blocked devices without attempts" is
unknown for one day.

Whether UniFi logs blocked connections at all depends on the gateway. On UDM Pro, UCG
Max, UCG Fiber and larger models, logging of the default block policy is
[off by default according to Ubiquiti](https://help.ui.com/hc/en-us/articles/32201256219799-Traffic-Flows-and-Traffic-Logging-in-UniFi-Network).
Turn it on there, otherwise blocked devices may wrongly show up as "without attempts".

Even very little traffic counts as outside contact. A device with less than 0.01 MB in
24 hours may only be asking for the time (about 150 bytes per query). Lokal-Check
cannot tell for sure.

Devices count if Home Assistant knows them or if they are in a separate VLAN. Add
more devices through **Configure**. You can also exclude devices there that are not
part of your smart home, such as computers, phones or a NAS. They are then listed
under "Devices not counted".

So far this has been tested with a single gateway, a UniFi Cloud Gateway Ultra
with the zone-based firewall. Other gateways and the older firewall without zones
are untested. If the query fails, the other sensors keep working.

### UniFi permissions

Lokal-Check has no login of its own. It uses the account of your UniFi
integration and only reads. So far this has been tested with an administrator
account only. Whether a view-only account is enough is not known. If you restrict
the account, network values may be missing, and the UniFi integration itself
[offers fewer functions](https://www.home-assistant.io/integrations/unifi).

## How the rating works

- It is based on the `iot_class` in each integration's manifest.
- Helpers and internal features (template, Supervisor, sun ...) do not count.
- Cloud features of Home Assistant itself, Google Cast, the mobile app and AI
  connections are listed under "To check".
- Disabled and ignored integrations do not count.
- Devices that only the router knows (phones, consoles ...) do not count in the
  device score.

You can correct wrong ratings through **Configure** on the integration.

## Limits

- The local score only rates the integration. A device that is connected locally
  can still contact its manufacturer. The network sensors show that.
- Lokal-Check does not show destinations of allowed connections, only the amount of
  data. The tested gateway does not provide them, larger models such as the UCG Fiber
  do.
- It is not certain that this amount only covers internet traffic. On the tested
  gateway, local traffic does not seem to count. If it does, an allowed device may
  wrongly show up as having outside contact. Blocked devices are not affected.
- "Blocked" still allows single exceptions such as time servers
  (`allowed_exceptions`).
- Some of the UniFi queries are unofficial and may stop working after an update.
- Integrations that are set up only through YAML are not covered.
- A device connected through two integrations counts twice in the device score.

## Privacy

- Lokal-Check sends nothing to the outside and changes nothing in UniFi.
- It stores blocked attempts in Home Assistant for 24 hours, with MAC address and
  destination. Removing the integration deletes them.
- The sensor lists contain device names and destination addresses. Redact them
  before you share screenshots.
- The diagnostics file only contains field names and counts, no addresses, names
  or credentials.

## Dashboard and notification

Templates are in [examples/en](examples/en): a dashboard view, matching
lists, and an automation that reports new outside contact to your phone. Tap a gauge
or tile to open its list, for example to see what is not local. You need to change
the sensor names, phone and path.

For many devices, the forum has a
[variant with search, sorting and expandable lists](https://community.simon42.com/t/integration-lokal-check-wie-lokal-ist-euer-smart-home-wirklich/99080/23)
(in German). It comes from the community and needs the Flex Table Card and the
Expander Card.

Simple Markdown card:

```yaml
type: markdown
title: Needs the cloud
content: >
  {% for i in state_attr('sensor.lokal_check_cloud_integrations',
  'integrations') or [] %}

  - **{{ i.name }}** ({{ i.devices }} devices): {{ i.reason }}

  {% endfor %}
```

## Reporting problems

Please open an [issue](https://github.com/Bobeck1282/lokal-check/issues), ideally
with the diagnostics file: **Settings → Devices & services → Lokal-Check → ⋮ →
Download diagnostics**.

## Tests

```
python -m unittest discover tests
```

Tests with a real Home Assistant (Linux and macOS only):

```
pip install -r requirements_test.txt
pytest tests_ha
```

## License

[MIT](LICENSE). Not an official project of Home Assistant or Ubiquiti.
