"""Passen die Vorlagen zu den Sensornamen, und lassen sie sich darstellen?"""

from pathlib import Path
import re

from homeassistant.helpers import device_registry as dr, entity_registry as er
from homeassistant.helpers.entity import entity_sources
from homeassistant.helpers.template import Template
import pytest
from pytest_homeassistant.common import MockConfigEntry
import yaml

from .test_integration import PHONE, setup, unifi  # noqa: F401

EXAMPLES = Path(__file__).parent.parent / "examples"


def contents(node):
    """Alle Texte von Markdown-Karten."""
    if isinstance(node, list):
        for item in node:
            yield from contents(item)
    elif isinstance(node, dict):
        if node.get("type") == "markdown":
            yield node["content"]
        for item in node.values():
            yield from contents(item)


def paths(node):
    """Alle Ziele beim Antippen."""
    if isinstance(node, list):
        for item in node:
            yield from paths(item)
    elif isinstance(node, dict):
        if "navigation_path" in node:
            yield node["navigation_path"].rsplit("/", 1)[1]
        for item in node.values():
            yield from paths(item)


@pytest.mark.parametrize(
    ("language", "row"), [("en", "| **Total** | **1** | |"), ("de", "| **Gesamt** | **1** | |")]
)
@pytest.mark.parametrize("loaded", [True, False])
async def test_what_is_not_local(hass, language, row, loaded):
    """Jede Anzeige führt zu einer Liste, und die nennt Integration und Gerät."""
    hass.config.language = language
    MockConfigEntry(domain="wled").add_to_hass(hass)
    entry = MockConfigEntry(domain="tibber")
    entry.add_to_hass(hass)
    device = dr.async_get(hass).async_get_or_create(
        config_entry_id=entry.entry_id, identifiers={("tibber", "1")}, name="Meter|1"
    )
    entity = er.async_get(hass).async_get_or_create(
        "sensor", "tibber", "1", config_entry=entry, device_id=device.id
    )
    if loaded:
        entity_sources(hass)[entity.entity_id] = {"domain": "tibber"}
    await setup(hass)
    files = {
        "list" in file.name: yaml.safe_load(file.read_text("utf-8"))
        for file in (EXAMPLES / language).glob("dashboard-*.yaml")
    }
    views = {view["path"]: view for view in files[True]}
    assert set(paths(files[False])) == set(views)

    gauges = [c for c in files[False]["sections"][0]["cards"] if c["type"] == "gauge"]
    texts = [
        "\n".join(
            Template(c, hass).async_render(parse_result=False, strict=True)
            for c in contents(views[next(paths(gauge))])
        )
        for gauge in gauges
    ]
    assert len(texts) == 3
    assert re.search(r"\| Tibber \| [^|]+ \|\n\| \*\*1 [Ii]ntegration\*\* \| \|", texts[0])
    name = "Meter/1" if loaded else "–"
    assert f"| Tibber | 1 | {name} |\n{row}" in texts[1]
    assert "WLED" not in "".join(texts)


@pytest.mark.parametrize(
    ("language", "tiny", "note"),
    [
        ("en", "under 0.01 MB", "time queries"),
        ("de", "unter 0,01 MB", "Zeitabfragen"),
    ],
)
@pytest.mark.parametrize("counted", [True, False])
async def test_tiny_traffic(hass, unifi, language, tiny, note, counted):  # noqa: F811
    """Kleinste Mengen zählen als Kontakt und stehen nicht als 0 da."""
    hass.config.language = language
    unifi.phone_bytes = 304
    await setup(hass, net_include=[PHONE] if counted else [])
    texts = {
        file.name: "\n".join(
            Template(c, hass).async_render(parse_result=False)
            for c in contents(yaml.safe_load(file.read_text("utf-8")))
        )
        for file in (EXAMPLES / language).glob("dashboard-*.yaml")
    }
    for text in texts.values():
        # Die Zeile steht direkt über der Summe, der Hinweis erst nach der Tabelle.
        assert text.count(f"| Acme (…00:03) | Main | {tiny} |\n| **1 ") == 1
        assert bool(re.search(rf" MB\*\* \|\n\n[^|\n]*{note}", text)) is counted
        assert (note in text) is counted


@pytest.mark.parametrize(
    ("language", "word", "one"),
    [("en", "attempts", "1 device"), ("de", "Versuche", "1 Gerät")],
)
async def test_examples(hass, unifi, language, word, one):  # noqa: F811
    hass.config.language = language
    await setup(hass)
    files = sorted((EXAMPLES / language).glob("*.yaml"))
    assert len(files) == 3
    for file in files:
        text = file.read_text("utf-8")
        used = set(re.findall(r"sensor\.lokal_check_\w+", text))
        assert used
        assert {e for e in used if hass.states.get(e) is None} == set()
        assert word in text
        for content in contents(yaml.safe_load(text)):
            Template(content, hass).async_render(parse_result=False, strict=True)
    lists = next(f for f in files if "device-lists" in f.name or "geraetelisten" in f.name)
    view = next(f for f in files if "view" in f.name or "ansicht" in f.name)
    in_lists, in_view = (
        "\n".join(
            Template(c, hass).async_render(parse_result=False)
            for c in contents(yaml.safe_load(file.read_text("utf-8")))
        )
        for file in (lists, view)
    )
    assert re.search(r"\| Plug \| 3 \| [^|]*\d\d:\d\d \| 8\.8\.8\.8 \(US\) \|", in_lists)
    assert "| Plug | 3 | 8.8.8.8 (US) |" in in_view
    for text in (in_lists, in_view):
        # Die Summe muss direkt unter der letzten Zeile stehen, sonst bricht die Tabelle.
        assert f"| Acme (…00:03) | Main | 5.25 MB |\n| **{one}** | | **5.25 MB** |" in text
        assert re.search(rf"\(US\) \|\n\| \*\*{one}\*\* \| \*\*3\*\* \|", text)
