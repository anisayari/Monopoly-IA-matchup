"""Persist partial changes to the local launcher's settings."""

import json
import os
import tempfile
from pathlib import Path
from threading import Lock

# POST / disk name -> (GET name, attribute in the running configuration).
FIELDS = {
    "dolphin_path": ("dolphinPath", "DOLPHIN_PATH"),
    "monopoly_iso_path": ("isoPath", "MONOPOLY_ISO_PATH"),
    "save_file_path": ("savePath", "SAVE_FILE_PATH"),
    "memory_engine_path": ("memoryEnginePath", "DOLPHIN_MEMORY_ENGINE_PATH"),
    "refresh_interval": ("refreshInterval", "REFRESH_INTERVAL"),
}
ALIASES = {public: key for key, (public, _) in FIELDS.items()}


class InvalidSettings(ValueError):
    """The submitted patch cannot be applied."""


def validate_patch(data):
    if not isinstance(data, dict) or not data:
        raise InvalidSettings("Objet de configuration attendu.")
    changes = {}
    for name, value in data.items():
        key = ALIASES.get(name, name)
        if key not in FIELDS or key in changes:
            raise InvalidSettings("Paramètre inconnu ou répété.")
        if key == "refresh_interval":
            if (
                isinstance(value, str)
                and value.isascii()
                and value.isdigit()
                and len(value) <= 10
            ):
                value = int(value)
            if type(value) is not int or not 1 <= value <= 2_147_483_647:
                raise InvalidSettings("Intervalle invalide en millisecondes.")
        elif not isinstance(value, str) or "\0" in value:
            raise InvalidSettings("Chemin invalide.")
        changes[key] = value
    return changes


def read_settings(filename):
    try:
        with open(filename, encoding="utf-8-sig") as source:
            data = json.load(source)
    except FileNotFoundError:
        return {}
    if not isinstance(data, dict):
        raise TypeError("Format du fichier de configuration invalide.")
    return data


def runtime_settings(filename):
    """Use defaults for invalid legacy form fields without rewriting the file."""
    settings = read_settings(filename)
    for key in FIELDS.keys() & settings.keys():
        try:
            settings.update(validate_patch({key: settings[key]}))
        except InvalidSettings:
            del settings[key]
    return settings


def write_settings(filename, data):
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=Path(filename).parent, delete=False
        ) as stream:
            temporary = stream.name
            json.dump(data, stream, indent=2, ensure_ascii=False, allow_nan=False)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, filename)
        temporary = None
    finally:
        if temporary is not None:
            Path(temporary).unlink(missing_ok=True)


class UserSettings:
    """Serialize Flask threads through read, merge, replacement and publication."""

    def __init__(self, config):
        self.config = config
        self.lock = Lock()

    def snapshot(self):
        with self.lock:
            return {name: getattr(self.config, attr) for name, attr in FIELDS.values()}

    def save(self, data):
        changes = validate_patch(data)
        with self.lock:
            filename = self.config.USER_CONFIG_FILE
            settings = read_settings(filename)
            settings.update(changes)
            write_settings(filename, settings)
            for key, value in changes.items():
                setattr(self.config, FIELDS[key][1], value)
            self.config.user_config = settings
