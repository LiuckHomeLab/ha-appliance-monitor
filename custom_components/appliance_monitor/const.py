"""Costanti per Appliance Monitor."""

DOMAIN = "appliance_monitor"
VERSION = "0.6.3"

CONF_TYPE = "appliance_type"
CONF_NAME = "name"
CONF_POWER_ENTITY = "power_entity"
CONF_ENERGY_ENTITY = "energy_entity"
CONF_RUNNING_ENTITY = "running_entity"
CONF_STATE_ENTITY = "state_entity"
CONF_FINISH_ENTITY = "finish_entity"
CONF_PROGRESS_ENTITY = "progress_entity"
CONF_IMAGE_URL = "image_url"
CONF_DOOR_ENTITY = "door_entity"
CONF_TEMPERATURE_ENTITY = "temperature_entity"
CONF_TEMP_ALARM_C = "temp_alarm_c"
CONF_TEMP_ALARM_DELAY = "temp_alarm_delay_minutes"
CONF_DOOR_ALARM_DELAY = "door_alarm_delay_minutes"
CONF_NOTIFY_COLD_ALARM = "notify_cold_alarm"
CONF_SALT_LEVEL_ENTITY = "salt_level_entity"
CONF_SALT_ALARM_PCT = "salt_alarm_pct"
CONF_PUMP_LONG_RUN_MINUTES = "pump_long_run_minutes"
CONF_PUMP_MAX_STARTS_HOUR = "pump_max_starts_hour"
CONF_NOTIFY_UTILITY_ALARM = "notify_utility_alarm"
CONF_RUNNING_VALUES = "running_values"
CONF_POWER_START = "power_start_w"
CONF_POWER_END = "power_end_w"
CONF_FINISH_DELAY = "finish_delay_minutes"
CONF_MIN_CYCLE = "min_cycle_minutes"
CONF_NOTIFY_ENABLED = "notify_enabled"  # legacy: equivale a notify_finish
CONF_NOTIFY_START = "notify_start"
CONF_NOTIFY_FINISH = "notify_finish"
CONF_NOTIFY_SERVICE = "notify_service"
CONF_PRODUCT_ENTITIES = "product_entities"
CONF_PRODUCT_ALARM_VALUES = "product_alarm_values"
CONF_PRODUCT_REMINDER = "product_reminder_24h"
CONF_MAINTENANCE_ENTITIES = "maintenance_entities"
CONF_MAINTENANCE_THRESHOLD = "maintenance_threshold"
CONF_MAINTENANCE_ALARM_VALUES = "maintenance_alarm_values"
CONF_START_ENTITY = "start_entity"
CONF_PAUSE_ENTITY = "pause_entity"
CONF_STOP_ENTITY = "stop_entity"
CONF_CONTROL_ENTITIES = "control_entities"
CONF_REMOTE_CONTROL_ENTITY = "remote_control_entity"
CONF_INFO_ENTITIES = "info_entities"
# v0.5.0: allarme sensore offline, manutenzioni a intervallo, costo ciclo.
CONF_OFFLINE_ALARM_ENABLED = "offline_alarm_enabled"
CONF_OFFLINE_DELAY_MINUTES = "offline_delay_minutes"
CONF_OFFLINE_ENTITIES = "offline_entities"
CONF_ENERGY_PRICE_EUR_KWH = "energy_price_eur_kwh"
CONF_MAINTENANCE_REMINDER_NOTIFY = "maintenance_reminder_notify"
# v0.6.0: apprendimento durata/energia per programma, anomalie,
# previsione fine senza ETA nativa. Programma opzionale: senza,
# un unico profilo per elettrodomestico.
CONF_PROGRAM_ENTITY = "program_entity"
CONF_LEARNING_ENABLED = "learning_enabled"
CONF_ANOMALY_NOTIFY = "anomaly_notify"
CONF_ANOMALY_MIN_SAMPLES = "anomaly_min_samples"
CONF_ANOMALY_DURATION_TOLERANCE_PCT = "anomaly_duration_tolerance_pct"
CONF_ANOMALY_ENERGY_TOLERANCE_PCT = "anomaly_energy_tolerance_pct"
DEFAULT_ANOMALY_MIN_SAMPLES = 5
DEFAULT_ANOMALY_DURATION_TOLERANCE_PCT = 30.0
DEFAULT_ANOMALY_ENERGY_TOLERANCE_PCT = 40.0
MAX_MAINTENANCE_TASKS = 4
# Default ritardo offline se ne' elettrodomestico ne' Casa lo impostano.
DEFAULT_OFFLINE_DELAY_MINUTES = 15.0


def maintenance_task_keys(slot: int) -> dict:
    """Chiavi config dello slot manutenzione (1-based)."""
    return {
        "name": f"maintenance_task_{slot}_name",
        "interval_days": f"maintenance_task_{slot}_interval_days",
        "interval_cycles": f"maintenance_task_{slot}_interval_cycles",
    }

# Domini accettati nella lista libera di entita' di controllo/programmazione.
# Domini accettati nella lista libera di entita' informative per la card:
# sensor/select/number diventano metriche, binary_sensor/switch chip.
INFO_DOMAINS = [
    "sensor",
    "binary_sensor",
    "switch",
    "select",
    "number",
]

CONTROL_DOMAINS = [
    "select",
    "switch",
    "number",
    "button",
    "input_select",
    "input_boolean",
    "input_number",
]

APPLIANCE_TYPES = [
    "washer",
    "dryer",
    "dishwasher",
    "oven",
    "fridge",
    "freezer",
    "microwave",
    "water_softener",
    "sewage_pump",
    "generic",
]

TYPE_ICONS = {
    "washer": "mdi:washing-machine",
    "dryer": "mdi:tumble-dryer",
    "dishwasher": "mdi:dishwasher",
    "oven": "mdi:stove",
    "fridge": "mdi:fridge",
    "freezer": "mdi:freezer",
    "microwave": "mdi:microwave",
    "water_softener": "mdi:water-outline",
    "sewage_pump": "mdi:pump",
    "generic": "mdi:power-plug",
    "climate": "mdi:snowflake",
}

# Valori di stato testuale considerati "in funzione" (confronto in minuscolo,
# sottostringa). Coprono SmartThings Samsung, LG ThinQ, Home Connect e
# sensori template in italiano/inglese.
DEFAULT_RUNNING_VALUES = [
    "run",
    "wash",
    "dry",
    "rinse",
    "spin",
    "heat",
    "cool",
    "cook",
    "preheat",
    "active",
    "pause",
    "in funzione",
    "lavaggio",
    "asciugatura",
    "risciacquo",
    "centrifuga",
    "riscaldamento",
    "raffreddamento",
    "cottura",
    "pausa",
]

# Allarmi frigo/congelatore: la temperatura deve restare sopra soglia
# in modo persistente (apertura porta e sbrinamento non devono
# allarmare); la porta aperta troppo a lungo allarma prima.
DEFAULT_TEMP_ALARM_C = -12.0
DEFAULT_TEMP_ALARM_DELAY_MINUTES = 30.0
DEFAULT_DOOR_ALARM_DELAY_MINUTES = 5.0
DEFAULT_SALT_ALARM_PCT = 20.0
DEFAULT_PUMP_LONG_RUN_MINUTES = 10.0
DEFAULT_PUMP_MAX_STARTS_HOUR = 6.0

DEFAULT_POWER_START_W = 10.0
DEFAULT_POWER_END_W = 3.0
DEFAULT_FINISH_DELAY_MINUTES = 2.0
DEFAULT_MIN_CYCLE_MINUTES = 1.0

STATE_OFF = "off"
STATE_RUNNING = "running"
STATE_PAUSED = "paused"
STATE_SCHEDULED = "scheduled"
STATE_FINISHED = "finished"

# Valori stato macchina considerati "in pausa" (parola intera,
# case-insensitive): Samsung SmartThings/LocalThings usa "pause".
DEFAULT_PAUSED_VALUES = ["pause", "paused", "pausa", "in pausa", "sospeso", "sospesa"]

# Valori di stato testuale considerati "prodotto da rabboccare"
# (confronto per parola intera, case-insensitive; configurabili).
DEFAULT_PRODUCT_ALARM_VALUES = [
    "on",
    "low",
    "empty",
    "refill",
    "add",
    "aggiungi",
    "aggiungere",
    "basso",
    "bassa",
    "vuoto",
    "vuota",
    "esaurito",
    "esaurita",
    "mancante",
    "scarso",
    "scarsa",
]

# Eventi sul bus HA per automazioni utente.
EVENT_CYCLE_STARTED = "appliance_monitor_cycle_started"
EVENT_CYCLE_FINISHED = "appliance_monitor_cycle_finished"
EVENT_PRODUCT_LOW = "appliance_monitor_product_low"
EVENT_MAINTENANCE_DUE = "appliance_monitor_maintenance_due"
# Allarme frigo/congelatore (data: kind = "temperature" | "door").
EVENT_COLD_ALARM = "appliance_monitor_cold_alarm"
EVENT_COLD_ALARM_RECOVERED = "appliance_monitor_cold_alarm_recovered"
EVENT_UTILITY_ALARM = "appliance_monitor_utility_alarm"
EVENT_UTILITY_ALARM_RECOVERED = "appliance_monitor_utility_alarm_recovered"
# v0.5.0: sensore offline (data: entity_id, friendly_name) e rientro;
# manutenzione a intervallo scaduta (data: task, slot, interval_days).
EVENT_SENSOR_OFFLINE = "appliance_monitor_sensor_offline"
EVENT_SENSOR_RECOVERED = "appliance_monitor_sensor_recovered"
EVENT_MAINTENANCE_TASK_DUE = "appliance_monitor_maintenance_task_due"
# v0.6.0: ciclo fuori banda appresa (data: program, anomalies).
EVENT_CYCLE_ANOMALY = "appliance_monitor_cycle_anomaly"

# Valori testuali "manutenzione dovuta" (parola intera, configurabili).
DEFAULT_MAINTENANCE_ALARM_VALUES = [
    "on", "due", "required", "necessaria", "necessario",
    "reminder", "promemoria", "overdue", "scaduta", "scaduto",
    "clean", "pulizia", "care", "manutenzione",
]
DEFAULT_MAINTENANCE_THRESHOLD = 0.0

# -- Gestione carichi (v0.4.0) -------------------------------------------
CONF_ENTRY_KIND = "entry_kind"
ENTRY_KIND_APPLIANCE = "appliance"
ENTRY_KIND_HOME = "home"
ENTRY_KIND_CLIMATE = "climate"
CONF_CLIMATE_ENTITY = "climate_entity"
CONF_LOAD_PAUSABLE = "load_pausable"
CONF_LOAD_PRIORITY = "load_priority"
CONF_TYPICAL_POWER_W = "typical_power_w"
CONF_HOME_POWER_ENTITY = "home_power_entity"
# v0.5.0 voce Casa: ritardo offline globale, tariffa globale,
# dimensione storico decisioni gestione carichi.
CONF_OFFLINE_DEFAULT_DELAY_MINUTES = "offline_default_delay_minutes"
CONF_LOAD_LOG_SIZE = "load_log_size"
DEFAULT_LOAD_LOG_SIZE = 50
CONF_MAX_POWER_W = "max_power_w"
CONF_THRESHOLD_PCT = "threshold_pct"
CONF_OVER_MINUTES = "over_minutes"
CONF_UNDER_MINUTES = "under_minutes"
DEFAULT_LOAD_PRIORITY = 100
DEFAULT_MAX_POWER_W = 4500.0
DEFAULT_THRESHOLD_PCT = 90.0
DEFAULT_OVER_MINUTES = 2.0
DEFAULT_UNDER_MINUTES = 5.0
EVENT_LOAD_PAUSED = "appliance_monitor_load_paused"
EVENT_LOAD_RESUMED = "appliance_monitor_load_resumed"

# Climatizzatori come dispositivi propri (v0.4.23): una config entry
# per climatizzatore, come gli elettrodomestici. Gli slot nelle
# opzioni Casa (v0.4.21) restano solo come sorgente di migrazione:
# al setup vengono importati come entry clima e poi ignorati.
MAX_CLIMATE_LOADS = 4
DEFAULT_CLIMATE_PRIORITY = 30
DEFAULT_CLIMATE_TYPICAL_POWER_W = 1200.0
# Protezione compressore: ripresa non prima di 3 min dalla pausa,
# nuova pausa non prima di 5 min dalla ripresa (anti short-cycle).
CLIMATE_MIN_OFF_MINUTES = 3.0
CLIMATE_MIN_ON_MINUTES = 5.0


def climate_slot_keys(index: int) -> dict:
    """Chiavi config dello slot climatizzatore (1-based)."""
    return {
        "entity": f"climate_{index}_entity",
        "enabled": f"climate_{index}_enabled",
        "priority": f"climate_{index}_priority",
        "typical_power_w": f"climate_{index}_typical_power_w",
        "power_entity": f"climate_{index}_power_entity",
    }
