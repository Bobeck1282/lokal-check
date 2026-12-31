"""Passen die Vorlagen zu den Sensornamen, und lassen sie sich darstellen?"""

from pathlib import Path
import re

from homeassistant.helpers.template import Template
import pytest
import yaml

from .test_integration import setup, unifi  # noqa: F401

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


@pytest.mark.parametrize(("language", "word"), [("en", "attempts"), ("de", "Versuche")])
async def test_examples(hass, unifi, language, word):  # noqa: F811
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
    rendered = [
        Template(c, hass).async_render(parse_result=False)
        for c in contents(yaml.safe_load(lists.read_text("utf-8")))
    ]
    assert any("| Plug | 3 | 8.8.8.8 (US) |" in text for text in rendered)
