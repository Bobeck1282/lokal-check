"""Passen die Vorlagen zu den Sensornamen, und lassen sie sich darstellen?"""

from pathlib import Path
import re

from homeassistant.helpers.template import Template
import pytest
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


@pytest.mark.parametrize(
    ("language", "tiny"), [("en", "under 0.01 MB"), ("de", "unter 0,01 MB")]
)
@pytest.mark.parametrize("counted", [True, False])
async def test_tiny_traffic(hass, unifi, language, tiny, counted):  # noqa: F811
    """Kleinste Mengen stehen in den Listen, nicht beim Außenkontakt."""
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
    lists = next(t for name, t in texts.items() if "list" in name)
    view = next(t for name, t in texts.items() if "list" not in name)
    assert lists.count(f"| Acme (…00:03) | Main | {tiny} |") == 1
    assert "Acme" not in view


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
