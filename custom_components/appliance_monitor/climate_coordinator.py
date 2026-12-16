"""Coordinator climatizzatore: un dispositivo proprio per entry.

Dal v0.4.23 i climatizzatori non sono piu' slot nelle opzioni della
voce Casa ma config entry come gli elettrodomestici, con device ed
entita' propri. La gestione carichi (voce Casa) li raccoglie come
carichi: pausa = spegni salvando lo stato, ripresa = ripristina,
con protezione compressore e margine di ripresa invariati.
"""

from __future__ import annotations

from collections.abc import Callable

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.helpers.event import async_track_state_change_event

from .const import (
    CONF_CLIMATE_ENTITY,
    CONF_NAME,
    CONF_POWER_ENTITY,
    DOMAIN,
)
from .coordinator import slugify
from .load import is_climate_running, normalize_power_w


class ClimateCoordinator:
    """Stato di un singolo climatizzatore gestito."""

    is_home = False
    is_climate = True

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self.hass = hass
        self.entry = entry
        self.cfg = {**entry.data, **entry.options}
        self.name: str = self.cfg.get(CONF_NAME) or entry.title
        self.appliance_type = "climate"
        self.slug = slugify(self.name)
        self._listeners: list[Callable[[], None]] = []
        self._unsub: list[Callable[[], None]] = []

    @property
    def climate_entity(self) -> str | None:
        return self.cfg.get(CONF_CLIMATE_ENTITY) or None

    @property
    def power_entity(self) -> str | None:
        return self.cfg.get(CONF_POWER_ENTITY) or None

    @property
    def hvac_mode(self) -> str | None:
        entity_id = self.climate_entity
        state = self.hass.states.get(entity_id) if entity_id else None
        return state.state if state is not None else None

    @property
    def available(self) -> bool:
        return self.hvac_mode not in (None, "unavailable", "unknown")

    @property
    def running(self) -> bool:
        return self.available and is_climate_running(self.hvac_mode)

    @property
    def paused_by_load_manager(self) -> bool:
        """True se la voce Casa lo tiene in pausa automatica."""
        for coord in self.hass.data.get(DOMAIN, {}).values():
            if getattr(coord, "is_home", False):
                return self.entry.entry_id in coord.manager.paused
        return False

    @property
    def state_value(self) -> str:
        """off / running / paused (pausa da gestione carichi)."""
        if self.paused_by_load_manager:
            return "paused"
        return "running" if self.running else "off"

    @property
    def current_draw_w(self) -> float | None:
        entity_id = self.power_entity
        state = self.hass.states.get(entity_id) if entity_id else None
        if state is None:
            return None
        return normalize_power_w(
            state.state, state.attributes.get("unit_of_measurement")
        )

    async def async_start(self) -> None:
        watched = [
            entity_id
            for entity_id in (self.climate_entity, self.power_entity)
            if entity_id
        ]
        if watched:
            self._unsub.append(
                async_track_state_change_event(
                    self.hass, watched, self._handle_change
                )
            )

    async def async_stop(self) -> None:
        for unsub in self._unsub:
            unsub()
        self._unsub.clear()

    def async_add_listener(
        self, listener: Callable[[], None]
    ) -> Callable[[], None]:
        self._listeners.append(listener)

        def _remove() -> None:
            if listener in self._listeners:
                self._listeners.remove(listener)

        return _remove

    @callback
    def _handle_change(self, _event: Event) -> None:
        for listener in list(self._listeners):
            listener()
