"""Gemeinsame Vorbereitung für Tests mit echtem Home Assistant."""

import pytest


@pytest.fixture(autouse=True)
def _custom_integrations(enable_custom_integrations):
    """Eigene Integrationen zulassen."""
