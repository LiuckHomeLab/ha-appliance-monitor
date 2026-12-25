"""Controlli statici card: selettore Lovelace, editor, stub, versioni."""

import json
import re
from pathlib import Path

ROOT = Path(__file__).parents[1]
PKG = ROOT / "custom_components" / "appliance_monitor"
CARD = (PKG / "frontend" / "appliance-monitor-card.js").read_text()

CARD_TYPES = [
    "appliance-monitor-card",
    "appliance-climate-card",
    "appliance-home-card",
    "appliance-cover-card",
]


def test_every_card_in_picker_with_preview_editor_and_stub():
    for card in CARD_TYPES:
        assert f'customElements.define("{card}",' in CARD, card
        # Voce nel selettore con anteprima attiva.
        entry = re.search(
            rf'type:\s*"{re.escape(card)}",.*?preview:\s*true', CARD, re.S)
        assert entry, f"{card} assente dal selettore o senza preview"
        # Editor dedicato definito e restituito da getConfigElement.
        assert f'document.createElement("{card}-editor")' in CARD, card
        assert f'customElements.define("{card}-editor",' in CARD, card
    assert CARD.count("static getStubConfig") == len(CARD_TYPES)
    assert CARD.count("static getConfigElement") == len(CARD_TYPES)
    # La card basculante non deve riusare l'editor clima.
    cover = CARD.split("class ApplianceCoverCard ", 1)[1]
    assert 'createElement("appliance-cover-card-editor")' in cover
    assert 'includeDomains=["cover"]' in CARD


def test_stub_never_returns_empty_or_personal_entity():
    assert 'return {entity:entity||""}' not in CARD
    assert "cover.garage_door" not in CARD


def test_climate_card_uses_hvac_action_not_mode_for_activity():
    # Regression: Caleffi zone heat/Auto, 20.2 current vs 18 target,
    # hvac_action idle must render "In attesa", not orange heating.
    assert 'const action=attrs.hvac_action||null;' in CARD
    assert 'idle:"In attesa"' in CARD
    assert 'const illustrationMode=isActive?mode:"off";' in CARD
    assert '${isActive?"●":"○"} ${esc(statusLabel.toUpperCase())}' in CARD


def test_versions_aligned():
    manifest = json.loads((PKG / "manifest.json").read_text())
    const = (PKG / "const.py").read_text()
    assert f'VERSION = "{manifest["version"]}"' in const
    assert (ROOT / f"RELEASE-{manifest['version']}.md").exists()
