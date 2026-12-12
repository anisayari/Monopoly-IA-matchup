"""Local settings only. No imports from the application or its launch targets."""

import json
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier
from types import SimpleNamespace
from unittest.mock import patch

from services.user_settings import InvalidSettings, UserSettings, runtime_settings


class UserSettingsTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.file = Path(folder.name) / "settings.json"
        self.original = {
            "flask_port": 5001,
            "custom": {"nested": True},
            "memory_engine_path": "auxiliary",
            "refresh_interval": 2000,
        }
        self.file.write_text(json.dumps(self.original), encoding="utf-8")
        self.config = SimpleNamespace(
            USER_CONFIG_FILE=self.file,
            user_config=self.original.copy(),
            DOLPHIN_PATH="launch",
            DOLPHIN_MEMORY_ENGINE_PATH="auxiliary",
            MONOPOLY_ISO_PATH="file",
            SAVE_FILE_PATH="save",
            REFRESH_INTERVAL=2000,
        )
        self.settings = UserSettings(self.config)

    def test_partial_save_preserves_private_settings_without_exposing_them(self):
        self.settings.save({"savePath": "répertoire/test", "refresh_interval": "2500"})
        expected = dict(
            self.original, save_file_path="répertoire/test", refresh_interval=2500
        )
        self.assertEqual(json.loads(self.file.read_bytes()), expected)
        self.assertEqual(self.config.user_config, expected)
        self.assertEqual(
            self.settings.snapshot(),
            {
                "savePath": "répertoire/test",
                "dolphinPath": "launch",
                "memoryEnginePath": "auxiliary",
                "isoPath": "file",
                "refreshInterval": 2500,
            },
        )

    def test_invalid_patch_never_changes_runtime_or_disk(self):
        previous = self.settings.snapshot()
        for data in [
            None,
            [],
            {},
            {"flask_debug": True},
            {"flask_host": "invalid"},
            {"memory_engine_path": None},
            {"savePath": "bad\0path"},
            {"isoPath": "a", "monopoly_iso_path": "b"},
            *(
                {"dolphin_path": "changed", "refresh_interval": value}
                for value in (None, True, 0, -1, 0.1, "NaN", 2**31)
            ),
        ]:
            with self.subTest(data=data), self.assertRaises(InvalidSettings):
                self.settings.save(data)
            self.assertEqual(self.settings.snapshot(), previous)
            self.assertEqual(json.loads(self.file.read_bytes()), self.original)

    def test_failed_write_preserves_previous_file_and_allows_retry(self):
        previous = self.file.read_bytes()
        for operation in ("fsync", "replace"):
            with (
                patch("services.user_settings.os." + operation, side_effect=OSError),
                self.assertRaises(OSError),
            ):
                self.settings.save({"refresh_interval": 5000})
            self.assertEqual(self.config.REFRESH_INTERVAL, 2000)
            self.assertEqual(self.config.user_config, self.original)
            self.assertEqual(self.file.read_bytes(), previous)
            self.assertEqual(list(self.file.parent.iterdir()), [self.file])
        self.settings.save({"refresh_interval": 5000})
        self.assertEqual(self.config.REFRESH_INTERVAL, 5000)

    def test_reload_preserves_unknown_keys_and_handles_legacy_input(self):
        data = dict(self.original, refresh_interval="1001", save_file_path=None)
        self.file.write_text(json.dumps(data), encoding="utf-8-sig")
        self.assertEqual(
            runtime_settings(self.file), dict(self.original, refresh_interval=1001)
        )
        self.assertEqual(json.loads(self.file.read_bytes()), data)

    def test_damage_is_not_silently_overwritten(self):
        for broken in (b"{", b"[]", b"\xff"):
            self.file.write_bytes(broken)
            with self.assertRaises((ValueError, TypeError)):
                self.settings.save({"refresh_interval": 5000})
            self.assertEqual(self.file.read_bytes(), broken)
            self.assertEqual(self.config.REFRESH_INTERVAL, 2000)

    def test_concurrent_disjoint_updates_are_merged(self):
        self.file.unlink()
        changes = {
            "save_file_path": "local",
            "refresh_interval": 5555,
            "dolphin_path": "new",
        }
        barrier = Barrier(len(changes), timeout=5)

        def save(key):
            barrier.wait()
            self.settings.save({key: changes[key]})

        with ThreadPoolExecutor(len(changes)) as pool:
            list(pool.map(save, changes))
        self.assertEqual(json.loads(self.file.read_bytes()), changes)
        self.assertEqual(self.config.user_config, changes)
        self.assertEqual(self.settings.snapshot()["savePath"], "local")
