"""Config flow per Appliance Monitor: un elettrodomestico per entry."""

from __future__ import annotations

from typing import Any

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.core import callback
from homeassistant.data_entry_flow import FlowResult
from homeassistant.helpers import selector

from .const import (
    APPLIANCE_TYPES,
    CONF_ANOMALY_DURATION_TOLERANCE_PCT,
    CONF_ANOMALY_ENERGY_TOLERANCE_PCT,
    CONF_ANOMALY_MIN_SAMPLES,
    CONF_ANOMALY_NOTIFY,
    CONF_LEARNING_ENABLED,
    CONF_PROGRAM_ENTITY,
    DEFAULT_ANOMALY_DURATION_TOLERANCE_PCT,
    DEFAULT_ANOMALY_ENERGY_TOLERANCE_PCT,
    DEFAULT_ANOMALY_MIN_SAMPLES,
    CONF_CONTROL_ENTITIES,
    CONF_ENERGY_PRICE_EUR_KWH,
    CONF_LOAD_LOG_SIZE,
    CONF_MAINTENANCE_REMINDER_NOTIFY,
    CONF_OFFLINE_ALARM_ENABLED,
    CONF_OFFLINE_DEFAULT_DELAY_MINUTES,
    CONF_OFFLINE_DELAY_MINUTES,
    CONF_OFFLINE_ENTITIES,
    DEFAULT_LOAD_LOG_SIZE,
    MAX_MAINTENANCE_TASKS,
    maintenance_task_keys,
    CONF_DOOR_ENTITY,
    CONF_TEMPERATURE_ENTITY,
    CONF_TEMP_ALARM_C,
    CONF_TEMP_ALARM_DELAY,
    CONF_DOOR_ALARM_DELAY,
    CONF_NOTIFY_COLD_ALARM,
    CONF_SALT_LEVEL_ENTITY,
    CONF_SALT_ALARM_PCT,
    CONF_PUMP_LONG_RUN_MINUTES,
    CONF_PUMP_MAX_STARTS_HOUR,
    CONF_NOTIFY_UTILITY_ALARM,
    CONF_ENERGY_ENTITY,
    CONF_FINISH_DELAY,
    CONF_FINISH_ENTITY,
    CONF_MAINTENANCE_ALARM_VALUES,
    CONF_MAINTENANCE_ENTITIES,
    CONF_MAINTENANCE_THRESHOLD,
    CONF_MIN_CYCLE,
    CONF_NAME,
    CONF_NOTIFY_ENABLED,
    CONF_NOTIFY_FINISH,
    CONF_NOTIFY_SERVICE,
    CONF_NOTIFY_START,
    CONF_PRODUCT_ALARM_VALUES,
    CONF_PRODUCT_ENTITIES,
    CONF_PRODUCT_REMINDER,
    CONF_POWER_END,
    CONF_POWER_ENTITY,
    CONF_IMAGE_URL,
    CONF_CLIMATE_ENTITY,
    CONF_ENTRY_KIND,
    CONF_HOME_POWER_ENTITY,
    CONF_INFO_ENTITIES,
    CONF_LOAD_PAUSABLE,
    CONF_LOAD_PRIORITY,
    CONF_MAX_POWER_W,
    CONF_OVER_MINUTES,
    CONF_THRESHOLD_PCT,
    CONF_TYPICAL_POWER_W,
    CONF_UNDER_MINUTES,
    CONF_PAUSE_ENTITY,
    CONF_POWER_START,
    CONF_PROGRESS_ENTITY,
    CONF_REMOTE_CONTROL_ENTITY,
    CONF_RUNNING_ENTITY,
    CONF_RUNNING_VALUES,
    CONF_START_ENTITY,
    CONF_STATE_ENTITY,
    CONF_STOP_ENTITY,
    CONF_TYPE,
    CONTROL_DOMAINS,
    INFO_DOMAINS,
    DEFAULT_DOOR_ALARM_DELAY_MINUTES,
    DEFAULT_SALT_ALARM_PCT,
    DEFAULT_PUMP_LONG_RUN_MINUTES,
    DEFAULT_PUMP_MAX_STARTS_HOUR,
    DEFAULT_FINISH_DELAY_MINUTES,
    DEFAULT_MAINTENANCE_THRESHOLD,
    DEFAULT_MIN_CYCLE_MINUTES,
    DEFAULT_POWER_END_W,
    DEFAULT_LOAD_PRIORITY,
    DEFAULT_MAX_POWER_W,
    DEFAULT_OVER_MINUTES,
    DEFAULT_POWER_START_W,
    DEFAULT_TEMP_ALARM_C,
    DEFAULT_TEMP_ALARM_DELAY_MINUTES,
    DEFAULT_THRESHOLD_PCT,
    DEFAULT_UNDER_MINUTES,
    DEFAULT_CLIMATE_PRIORITY,
    DEFAULT_CLIMATE_TYPICAL_POWER_W,
    MAX_CLIMATE_LOADS,
    climate_slot_keys,
    DOMAIN,
    ENTRY_KIND_APPLIANCE,
    ENTRY_KIND_CLIMATE,
    ENTRY_KIND_HOME,
)
from .options import build_options

# Campi opzionali dei due form: se svuotati nelle opzioni devono
# cancellare il valore originale in entry.data (vedi options.py).
APPLIANCE_OPTIONAL_KEYS = (
    CONF_RUNNING_ENTITY,
    CONF_STATE_ENTITY,
    CONF_ENERGY_ENTITY,
    CONF_FINISH_ENTITY,
    CONF_PROGRESS_ENTITY,
    CONF_IMAGE_URL,
    CONF_DOOR_ENTITY,
    CONF_TEMPERATURE_ENTITY,
    CONF_SALT_LEVEL_ENTITY,
    CONF_POWER_ENTITY,
    CONF_RUNNING_VALUES,
    CONF_START_ENTITY,
    CONF_PAUSE_ENTITY,
    CONF_STOP_ENTITY,
    CONF_CONTROL_ENTITIES,
    CONF_REMOTE_CONTROL_ENTITY,
    CONF_INFO_ENTITIES,
    CONF_NOTIFY_SERVICE,
    CONF_PRODUCT_ENTITIES,
    CONF_PRODUCT_ALARM_VALUES,
    CONF_MAINTENANCE_ENTITIES,
    CONF_MAINTENANCE_ALARM_VALUES,
    CONF_TYPICAL_POWER_W,
    # v0.5.0: svuotare ritardo/tariffa/compiti li cancella davvero
    # (ritardo e tariffa tornano al globale Casa/default).
    CONF_OFFLINE_DELAY_MINUTES,
    CONF_OFFLINE_ENTITIES,
    CONF_ENERGY_PRICE_EUR_KWH,
    CONF_PROGRAM_ENTITY,
    *(
        key
        for slot in range(1, MAX_MAINTENANCE_TASKS + 1)
        for key in maintenance_task_keys(slot).values()
    ),
)

CLIMATE_OPTIONAL_KEYS = (
    CONF_POWER_ENTITY,
)

HOME_OPTIONAL_KEYS = (
    CONF_HOME_POWER_ENTITY,
    CONF_NOTIFY_SERVICE,
    CONF_OFFLINE_DEFAULT_DELAY_MINUTES,
    CONF_ENERGY_PRICE_EUR_KWH,
    # Slot climatizzatori: svuotare entita'/sensore li rimuove davvero.
    *(
        key
        for index in range(1, MAX_CLIMATE_LOADS + 1)
        for key in (
            climate_slot_keys(index)["entity"],
            climate_slot_keys(index)["power_entity"],
        )
    ),
)


def _entity(
    domain: str | list[str] | None = None, multiple: bool = False
) -> selector.EntitySelector:
    config: dict[str, Any] = {}
    if domain:
        config["domain"] = domain
    if multiple:
        config["multiple"] = True
    return selector.EntitySelector(selector.EntitySelectorConfig(**config))


def _number(
    minimo: float, massimo: float, unita: str, step: float = 0.5
) -> selector.NumberSelector:
    return selector.NumberSelector(
        selector.NumberSelectorConfig(
            min=minimo,
            max=massimo,
            step=step,
            unit_of_measurement=unita,
            mode=selector.NumberSelectorMode.BOX,
        )
    )


def _optional(key: str, defaults: dict[str, Any]) -> vol.Optional:
    value = defaults.get(key)
    if value:
        return vol.Optional(key, description={"suggested_value": value})
    return vol.Optional(key)


def build_schema(defaults: dict[str, Any]) -> vol.Schema:
    """Schema condiviso tra config flow e options flow."""
    return vol.Schema(
        {
            vol.Required(
                CONF_NAME, default=defaults.get(CONF_NAME, "")
            ): selector.TextSelector(),
            vol.Required(
                CONF_TYPE, default=defaults.get(CONF_TYPE, "washer")
            ): selector.SelectSelector(
                selector.SelectSelectorConfig(
                    options=APPLIANCE_TYPES,
                    translation_key="appliance_type",
                    mode=selector.SelectSelectorMode.DROPDOWN,
                )
            ),
            # Sorgenti: tutte opzionali. Senza potenza istantanea bastano
            # il binary "in esecuzione" o lo stato testuale.
            _optional(CONF_RUNNING_ENTITY, defaults): _entity("binary_sensor"),
            _optional(CONF_STATE_ENTITY, defaults): _entity("sensor"),
            _optional(CONF_ENERGY_ENTITY, defaults): _entity("sensor"),
            _optional(CONF_FINISH_ENTITY, defaults): _entity("sensor"),
            # Programma attivo (v0.6.0, opzionale): distingue i profili
            # appresi durata/energia per programma; vuoto = un unico
            # profilo per elettrodomestico.
            _optional(CONF_PROGRAM_ENTITY, defaults): _entity(
                ["sensor", "select"]
            ),
            # Card: anello con percentuale e immagine elettrodomestico.
            _optional(CONF_PROGRESS_ENTITY, defaults): _entity("sensor"),
            _optional(CONF_IMAGE_URL, defaults): selector.TextSelector(),
            _optional(CONF_DOOR_ENTITY, defaults): _entity("binary_sensor"),
            _optional(CONF_TEMPERATURE_ENTITY, defaults): _entity("sensor"),
            vol.Required(
                CONF_TEMP_ALARM_C,
                default=defaults.get(CONF_TEMP_ALARM_C, DEFAULT_TEMP_ALARM_C),
            ): _number(-30, 30, "°C"),
            # Allarmi frigo/congelatore: notifica solo se la condizione
            # persiste oltre il ritardo (niente falsi allarmi da
            # apertura porta/sbrinamento). 0 = notifica immediata.
            vol.Required(
                CONF_TEMP_ALARM_DELAY,
                default=defaults.get(
                    CONF_TEMP_ALARM_DELAY, DEFAULT_TEMP_ALARM_DELAY_MINUTES
                ),
            ): _number(0, 1440, "min"),
            vol.Required(
                CONF_DOOR_ALARM_DELAY,
                default=defaults.get(
                    CONF_DOOR_ALARM_DELAY, DEFAULT_DOOR_ALARM_DELAY_MINUTES
                ),
            ): _number(0, 240, "min"),
            vol.Required(
                CONF_NOTIFY_COLD_ALARM,
                default=defaults.get(CONF_NOTIFY_COLD_ALARM, True),
            ): selector.BooleanSelector(),
            _optional(CONF_SALT_LEVEL_ENTITY, defaults): _entity("sensor"),
            vol.Required(
                CONF_SALT_ALARM_PCT,
                default=defaults.get(CONF_SALT_ALARM_PCT, DEFAULT_SALT_ALARM_PCT),
            ): _number(0, 100, "%"),
            vol.Required(
                CONF_PUMP_LONG_RUN_MINUTES,
                default=defaults.get(
                    CONF_PUMP_LONG_RUN_MINUTES, DEFAULT_PUMP_LONG_RUN_MINUTES
                ),
            ): _number(0, 1440, "min"),
            vol.Required(
                CONF_PUMP_MAX_STARTS_HOUR,
                default=defaults.get(
                    CONF_PUMP_MAX_STARTS_HOUR, DEFAULT_PUMP_MAX_STARTS_HOUR
                ),
            ): _number(0, 120, ""),
            vol.Required(
                CONF_NOTIFY_UTILITY_ALARM,
                default=defaults.get(CONF_NOTIFY_UTILITY_ALARM, True),
            ): selector.BooleanSelector(),
            _optional(CONF_POWER_ENTITY, defaults): _entity("sensor"),
            _optional(CONF_RUNNING_VALUES, defaults): selector.TextSelector(),
            # Comandi (opzionali): button o switch. La lista libera di
            # controllo/programmazione accetta select/switch/number/button
            # e gli helper input_*; la card li renderizza per dominio.
            _optional(CONF_START_ENTITY, defaults): _entity(["button", "switch"]),
            _optional(CONF_PAUSE_ENTITY, defaults): _entity(["button", "switch"]),
            _optional(CONF_STOP_ENTITY, defaults): _entity(["button", "switch"]),
            _optional(CONF_CONTROL_ENTITIES, defaults): _entity(
                CONTROL_DOMAINS, multiple=True
            ),
            # Abilitazione controllo: binary_sensor (Smart Control) o
            # switch (es. alimentazione lavastoviglie Home Connect):
            # on = comandi/programmazione visibili, altrimenti solo
            # monitoraggio (info/chip restano).
            _optional(CONF_REMOTE_CONTROL_ENTITY, defaults): _entity(
                ["binary_sensor", "switch"]
            ),
            # Entita' informative per la card: metriche (sensor/select/
            # number) e chip (binary_sensor/switch), sempre visibili
            # anche a riposo e con controllo remoto disattivo.
            _optional(CONF_INFO_ENTITIES, defaults): _entity(
                INFO_DOMAINS, multiple=True
            ),
            vol.Required(
                CONF_POWER_START,
                default=defaults.get(CONF_POWER_START, DEFAULT_POWER_START_W),
            ): _number(0, 5000, "W"),
            vol.Required(
                CONF_POWER_END,
                default=defaults.get(CONF_POWER_END, DEFAULT_POWER_END_W),
            ): _number(0, 5000, "W"),
            vol.Required(
                CONF_FINISH_DELAY,
                default=defaults.get(
                    CONF_FINISH_DELAY, DEFAULT_FINISH_DELAY_MINUTES
                ),
            ): _number(0, 120, "min"),
            vol.Required(
                CONF_MIN_CYCLE,
                default=defaults.get(CONF_MIN_CYCLE, DEFAULT_MIN_CYCLE_MINUTES),
            ): _number(0, 120, "min"),
            # Notifiche: avvio e fine ciclo separati (notify_enabled e' il
            # vecchio nome del toggle fine ciclo, tenuto per compatibilita').
            vol.Required(
                CONF_NOTIFY_START,
                default=defaults.get(CONF_NOTIFY_START, False),
            ): selector.BooleanSelector(),
            vol.Required(
                CONF_NOTIFY_FINISH,
                default=defaults.get(
                    CONF_NOTIFY_FINISH,
                    defaults.get(CONF_NOTIFY_ENABLED, False),
                ),
            ): selector.BooleanSelector(),
            _optional(CONF_NOTIFY_SERVICE, defaults): selector.TextSelector(),
            # Mancanza prodotti: lista libera (detersivo, ammorbidente,
            # sale, brillantante...). binary_sensor on = allarme; sensor
            # testuale/numerico secondo i valori di allarme.
            _optional(CONF_PRODUCT_ENTITIES, defaults): _entity(
                ["binary_sensor", "sensor"], multiple=True
            ),
            _optional(
                CONF_PRODUCT_ALARM_VALUES, defaults
            ): selector.TextSelector(),
            vol.Required(
                CONF_PRODUCT_REMINDER,
                default=defaults.get(CONF_PRODUCT_REMINDER, False),
            ): selector.BooleanSelector(),
            # Manutenzione/machine care: lista libera separata dai prodotti
            # (testi ed eventi distinti). Countdown numerico in allarme
            # quando scende alla soglia o sotto.
            _optional(CONF_MAINTENANCE_ENTITIES, defaults): _entity(
                ["binary_sensor", "sensor"], multiple=True
            ),
            vol.Required(
                CONF_MAINTENANCE_THRESHOLD,
                default=defaults.get(
                    CONF_MAINTENANCE_THRESHOLD, DEFAULT_MAINTENANCE_THRESHOLD
                ),
            ): _number(0, 100, "cicli"),
            _optional(
                CONF_MAINTENANCE_ALARM_VALUES, defaults
            ): selector.TextSelector(),
            # Gestione carichi: pausabile automaticamente sopra soglia
            # (richiede pause_entity/start_entity e la voce Casa).
            # Priorita' 1 = piu' importante (si pausa per ultimo).
            vol.Required(
                CONF_LOAD_PAUSABLE,
                default=defaults.get(CONF_LOAD_PAUSABLE, False),
            ): selector.BooleanSelector(),
            vol.Required(
                CONF_LOAD_PRIORITY,
                default=defaults.get(CONF_LOAD_PRIORITY, DEFAULT_LOAD_PRIORITY),
            ): _number(1, 999, ""),
            # Potenza tipica: alla pausa la gestione carichi se la segna
            # e riprende solo se potenza attuale + tipica < soglia.
            # Vuota = stima dal calo di potenza casa dopo la pausa.
            _optional(CONF_TYPICAL_POWER_W, defaults): _number(0, 10000, "W"),
            # Allarme sensore offline (v0.5.0): opt-in, critico per
            # pompa risalita/salvamotore, frigo, freezer. Ritardo
            # vuoto = globale voce Casa, altrimenti 15 min. Entita'
            # vuote = sorgenti principali configurate.
            vol.Required(
                CONF_OFFLINE_ALARM_ENABLED,
                default=defaults.get(CONF_OFFLINE_ALARM_ENABLED, False),
            ): selector.BooleanSelector(),
            _optional(CONF_OFFLINE_DELAY_MINUTES, defaults): _number(
                0, 1440, "min"
            ),
            _optional(CONF_OFFLINE_ENTITIES, defaults): _entity(
                ["sensor", "binary_sensor", "switch", "climate"],
                multiple=True,
            ),
            # Costo ciclo: tariffa locale, vuota = globale Casa,
            # vuote entrambe = costo ignoto (omesso).
            _optional(CONF_ENERGY_PRICE_EUR_KWH, defaults): _number(
                0, 10, "€/kWh", step=0.001
            ),
            # Manutenzioni a intervallo (brillantante, filtri, sale,
            # pulizia...): nome + giorni, pulsante "segna fatta".
            **{
                key: field
                for slot in range(1, MAX_MAINTENANCE_TASKS + 1)
                for key, field in (
                    (
                        _optional(
                            maintenance_task_keys(slot)["name"], defaults
                        ),
                        selector.TextSelector(),
                    ),
                    (
                        _optional(
                            maintenance_task_keys(slot)["interval_days"],
                            defaults,
                        ),
                        _number(1, 3650, "giorni", step=1),
                    ),
                    (
                        _optional(
                            maintenance_task_keys(slot)["interval_cycles"],
                            defaults,
                        ),
                        _number(1, 100000, "cicli", step=1),
                    ),
                )
            },
            vol.Required(
                CONF_MAINTENANCE_REMINDER_NOTIFY,
                default=defaults.get(
                    CONF_MAINTENANCE_REMINDER_NOTIFY, True
                ),
            ): selector.BooleanSelector(),
            # Apprendimento cicli (v0.6.0): durata/energia abituali
            # per programma, anomalie fuori banda, previsione fine
            # senza ETA nativa. Notifica anomalia usa il servizio
            # notify sopra (vuoto di default = solo eventi/sensori).
            vol.Required(
                CONF_LEARNING_ENABLED,
                default=defaults.get(CONF_LEARNING_ENABLED, True),
            ): selector.BooleanSelector(),
            vol.Required(
                CONF_ANOMALY_NOTIFY,
                default=defaults.get(CONF_ANOMALY_NOTIFY, True),
            ): selector.BooleanSelector(),
            vol.Required(
                CONF_ANOMALY_MIN_SAMPLES,
                default=defaults.get(
                    CONF_ANOMALY_MIN_SAMPLES,
                    DEFAULT_ANOMALY_MIN_SAMPLES,
                ),
            ): _number(1, 100, "cicli", step=1),
            vol.Required(
                CONF_ANOMALY_DURATION_TOLERANCE_PCT,
                default=defaults.get(
                    CONF_ANOMALY_DURATION_TOLERANCE_PCT,
                    DEFAULT_ANOMALY_DURATION_TOLERANCE_PCT,
                ),
            ): _number(0, 500, "%"),
            vol.Required(
                CONF_ANOMALY_ENERGY_TOLERANCE_PCT,
                default=defaults.get(
                    CONF_ANOMALY_ENERGY_TOLERANCE_PCT,
                    DEFAULT_ANOMALY_ENERGY_TOLERANCE_PCT,
                ),
            ): _number(0, 500, "%"),
        }
    )


def build_home_schema(defaults: dict[str, Any]) -> vol.Schema:
    """Schema voce Casa: gestione carichi."""
    schema: dict[Any, Any] = {
            vol.Required(
                CONF_NAME, default=defaults.get(CONF_NAME, "Casa")
            ): selector.TextSelector(),
            _optional(CONF_HOME_POWER_ENTITY, defaults): _entity("sensor"),
            vol.Required(
                CONF_MAX_POWER_W,
                default=defaults.get(CONF_MAX_POWER_W, DEFAULT_MAX_POWER_W),
            ): _number(500, 30000, "W"),
            vol.Required(
                CONF_THRESHOLD_PCT,
                default=defaults.get(CONF_THRESHOLD_PCT, DEFAULT_THRESHOLD_PCT),
            ): _number(10, 100, "%"),
            vol.Required(
                CONF_OVER_MINUTES,
                default=defaults.get(CONF_OVER_MINUTES, DEFAULT_OVER_MINUTES),
            ): _number(0, 120, "min"),
            vol.Required(
                CONF_UNDER_MINUTES,
                default=defaults.get(CONF_UNDER_MINUTES, DEFAULT_UNDER_MINUTES),
            ): _number(0, 120, "min"),
            _optional(CONF_NOTIFY_SERVICE, defaults): selector.TextSelector(),
            # v0.5.0: ritardo offline e tariffa globali (l'elettro-
            # domestico puo' sovrascriverli; vuoti = default/ignoto)
            # e dimensione storico decisioni gestione carichi.
            _optional(
                CONF_OFFLINE_DEFAULT_DELAY_MINUTES, defaults
            ): _number(0, 1440, "min"),
            _optional(CONF_ENERGY_PRICE_EUR_KWH, defaults): _number(
                0, 10, "€/kWh", step=0.001
            ),
            vol.Required(
                CONF_LOAD_LOG_SIZE,
                default=defaults.get(
                    CONF_LOAD_LOG_SIZE, DEFAULT_LOAD_LOG_SIZE
                ),
            ): _number(10, 500, "", step=10),
    }
    # Dal v0.4.23 i climatizzatori sono entry proprie, non slot Casa:
    # gli eventuali slot legacy vengono importati al setup e qui non
    # compaiono piu' (salvare le opzioni li azzera, vedi
    # HOME_OPTIONAL_KEYS).
    return vol.Schema(schema)


def build_climate_schema(defaults: dict[str, Any]) -> vol.Schema:
    """Schema climatizzatore: dispositivo proprio, carico gestito."""
    return vol.Schema(
        {
            vol.Required(
                CONF_NAME, default=defaults.get(CONF_NAME, "")
            ): selector.TextSelector(),
            vol.Required(
                CONF_CLIMATE_ENTITY,
                default=defaults.get(CONF_CLIMATE_ENTITY, ""),
            ): _entity("climate"),
            vol.Required(
                CONF_LOAD_PAUSABLE,
                default=defaults.get(CONF_LOAD_PAUSABLE, True),
            ): selector.BooleanSelector(),
            vol.Required(
                CONF_LOAD_PRIORITY,
                default=defaults.get(
                    CONF_LOAD_PRIORITY, DEFAULT_CLIMATE_PRIORITY
                ),
            ): _number(1, 999, ""),
            vol.Required(
                CONF_TYPICAL_POWER_W,
                default=defaults.get(
                    CONF_TYPICAL_POWER_W, DEFAULT_CLIMATE_TYPICAL_POWER_W
                ),
            ): _number(0, 10000, "W"),
            _optional(CONF_POWER_ENTITY, defaults): _entity("sensor"),
        }
    )


def _clean(user_input: dict[str, Any]) -> dict[str, Any]:
    return {
        k: v
        for k, v in user_input.items()
        if v not in (None, "", [])
    }


class ApplianceMonitorConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Aggiunge un elettrodomestico; ripetibile per gli altri."""

    VERSION = 1

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        return self.async_show_menu(
            step_id="user", menu_options=["appliance", "climate", "home"]
        )

    async def async_step_appliance(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            data = _clean(user_input)
            if not any(
                data.get(key)
                for key in (
                    CONF_RUNNING_ENTITY,
                    CONF_STATE_ENTITY,
                    CONF_POWER_ENTITY,
                    # Frigo/congelatore: bastano temperatura/porta,
                    # anche senza presa smart.
                    CONF_TEMPERATURE_ENTITY,
                    CONF_DOOR_ENTITY,
                    CONF_SALT_LEVEL_ENTITY,
                )
            ):
                errors["base"] = "no_source"
            else:
                data[CONF_ENTRY_KIND] = ENTRY_KIND_APPLIANCE
                return self.async_create_entry(
                    title=data[CONF_NAME], data=data
                )
        return self.async_show_form(
            step_id="appliance",
            data_schema=build_schema(user_input or {}),
            errors=errors,
        )

    async def async_step_climate(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        if user_input is not None:
            data = _clean(user_input)
            entity_id = data.get(CONF_CLIMATE_ENTITY)
            if entity_id:
                await self.async_set_unique_id(f"climate:{entity_id}")
                self._abort_if_unique_id_configured()
            data[CONF_ENTRY_KIND] = ENTRY_KIND_CLIMATE
            return self.async_create_entry(title=data[CONF_NAME], data=data)
        return self.async_show_form(
            step_id="climate", data_schema=build_climate_schema({})
        )

    async def async_step_import(
        self, import_data: dict[str, Any]
    ) -> FlowResult:
        """Migrazione slot Casa v0.4.21 -> entry climatizzatore."""
        data = _clean(dict(import_data))
        entity_id = data.get(CONF_CLIMATE_ENTITY)
        if not entity_id:
            return self.async_abort(reason="climate_exists")
        await self.async_set_unique_id(f"climate:{entity_id}")
        self._abort_if_unique_id_configured()
        # Doppione anche senza unique_id (entry creata a mano prima).
        for entry in self._async_current_entries():
            cfg = {**entry.data, **entry.options}
            if (
                cfg.get(CONF_ENTRY_KIND) == ENTRY_KIND_CLIMATE
                and cfg.get(CONF_CLIMATE_ENTITY) == entity_id
            ):
                return self.async_abort(reason="climate_exists")
        data[CONF_ENTRY_KIND] = ENTRY_KIND_CLIMATE
        return self.async_create_entry(
            title=data.get(CONF_NAME) or entity_id, data=data
        )

    async def async_step_home(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        if user_input is not None:
            # Una sola voce Casa per istanza.
            for entry in self._async_current_entries():
                cfg = {**entry.data, **entry.options}
                if cfg.get(CONF_ENTRY_KIND) == ENTRY_KIND_HOME:
                    return self.async_abort(reason="home_exists")
            data = _clean(user_input)
            data[CONF_ENTRY_KIND] = ENTRY_KIND_HOME
            return self.async_create_entry(title=data[CONF_NAME], data=data)
        return self.async_show_form(
            step_id="home", data_schema=build_home_schema({})
        )

    @staticmethod
    @callback
    def async_get_options_flow(
        config_entry: config_entries.ConfigEntry,
    ) -> config_entries.OptionsFlow:
        return ApplianceMonitorOptionsFlow(config_entry)


class ApplianceMonitorOptionsFlow(config_entries.OptionsFlow):
    def __init__(self, config_entry: config_entries.ConfigEntry) -> None:
        self._entry = config_entry

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        if user_input is not None:
            merged = {**self._entry.data, **self._entry.options}
            kind = merged.get(CONF_ENTRY_KIND)
            optional_keys = (
                HOME_OPTIONAL_KEYS
                if kind == ENTRY_KIND_HOME
                else CLIMATE_OPTIONAL_KEYS
                if kind == ENTRY_KIND_CLIMATE
                else APPLIANCE_OPTIONAL_KEYS
            )
            return self.async_create_entry(
                title="", data=build_options(user_input, optional_keys, merged)
            )
        defaults = {**self._entry.data, **self._entry.options}
        kind = defaults.get(CONF_ENTRY_KIND)
        schema = (
            build_home_schema(defaults)
            if kind == ENTRY_KIND_HOME
            else build_climate_schema(defaults)
            if kind == ENTRY_KIND_CLIMATE
            else build_schema(defaults)
        )
        return self.async_show_form(step_id="init", data_schema=schema)
