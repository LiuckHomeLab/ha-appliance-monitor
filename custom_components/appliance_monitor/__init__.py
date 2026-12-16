"""Appliance Monitor: monitoraggio elettrodomestici senza potenza istantanea."""

from __future__ import annotations

import logging
import os

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv

from .climate_coordinator import ClimateCoordinator
from .const import (
    CONF_ENTRY_KIND,
    DOMAIN,
    ENTRY_KIND_CLIMATE,
    ENTRY_KIND_HOME,
    VERSION,
)
from .coordinator import ApplianceCoordinator
from .home_coordinator import HomeCoordinator

_LOGGER = logging.getLogger(__name__)

PLATFORMS = [Platform.SENSOR, Platform.BINARY_SENSOR, Platform.BUTTON]

CARD_URL = "/appliance_monitor/appliance-monitor-card.js"

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)


async def async_setup(hass: HomeAssistant, config: dict) -> bool:
    """Registra la card Lovelace inclusa nell'integrazione."""
    if "frontend" in hass.config.components and "http" in hass.config.components:
        try:
            from homeassistant.components.frontend import add_extra_js_url
            from homeassistant.components.http import StaticPathConfig

            frontend_dir = os.path.join(os.path.dirname(__file__), "frontend")
            await hass.http.async_register_static_paths(
                [StaticPathConfig("/appliance_monitor", frontend_dir, False)]
            )
            add_extra_js_url(hass, f"{CARD_URL}?v={VERSION}")
        except Exception:  # noqa: BLE001 - la card e' opzionale
            _LOGGER.exception("Registrazione card Appliance Monitor fallita")
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Configura un elettrodomestico da config entry."""
    cfg = {**entry.data, **entry.options}
    if cfg.get(CONF_ENTRY_KIND) == ENTRY_KIND_HOME:
        coordinator = HomeCoordinator(hass, entry)
    elif cfg.get(CONF_ENTRY_KIND) == ENTRY_KIND_CLIMATE:
        coordinator = ClimateCoordinator(hass, entry)
    else:
        coordinator = ApplianceCoordinator(hass, entry)
    await coordinator.async_start()
    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_async_update_listener))
    return True


async def _async_update_listener(hass: HomeAssistant, entry: ConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unload_ok:
        coordinator = hass.data[DOMAIN].pop(entry.entry_id)
        await coordinator.async_stop()
    return unload_ok
