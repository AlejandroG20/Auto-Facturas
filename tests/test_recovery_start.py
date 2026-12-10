import itertools
import logging
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from src.core.persistence import load_settings, save_recovery_start, save_settings
from src.core.runner import AutomationRunner, FLOWS
from src.gui.app import AutoFacturasApp
from src.gui.model import AppState


class RecoveryStartTests(unittest.TestCase):
    def test_explicit_update_is_the_only_way_to_replace_the_original_start(self):
        for caja, click in itertools.product(FLOWS, (False, True)):
            with self.subTest(caja=caja, click=click), tempfile.TemporaryDirectory() as folder:
                path = Path(folder) / "config.json"
                save_settings(caja, 124, 130, False, path, ano="26")
                runner = AutomationRunner(Mock(), logging.getLogger(__name__))
                partial = threading.Event()

                def flow(number, _logger, control, *, ano):
                    if number == 126:
                        partial.set()
                        control.stop_event.wait(2)
                        control.check()

                with patch("src.core.runner.countdown"), patch.dict(FLOWS, {caja: flow}):
                    self.assertTrue(runner.start(caja, 124, 130, ano="26"))
                    try:
                        self.assertTrue(partial.wait(1))
                        self.assertIsNone(runner.paused_checkpoint())
                        self.assertTrue(runner.toggle_pause())
                        self.assertEqual(runner.paused_checkpoint(), 125)
                        app = Mock()
                        app._state, app.resume_job, app.runner = AppState.PAUSED, None, runner
                        with patch("src.gui.app.save_recovery_start",
                                   side_effect=lambda number: save_recovery_start(number, path)):
                            if click:
                                AutoFacturasApp._update_recovery_start(app)
                        self.assertTrue(runner.control.pause_event.is_set())
                    finally:
                        runner.stop()
                        runner.join(2)
                self.assertFalse(runner.active)
                self.assertIsNone(runner.paused_checkpoint())
                expected = 125 if click else 124
                saved = load_settings(path)
                self.assertEqual(saved, dict(caja=caja, inicial=expected, final=130,
                                             ano="26", show_welcome=False))
                recovered = Mock()
                with patch("src.gui.app.load_settings", return_value=saved):
                    AutoFacturasApp._load_last(recovered)
                recovered.initial.insert.assert_called_once_with(0, str(expected))
                recovered.runner.start.assert_not_called()

    def test_button_is_unavailable_without_a_completed_sequence_or_outside_pause(self):
        app = Mock()
        with patch("src.gui.app.save_recovery_start") as save:
            for state, job, checkpoint in (
                (AppState.PAUSED, None, None),
                (AppState.RUNNING, None, 125),
                (AppState.PAUSED, "pending countdown", 125),
                (AppState.STOPPED, None, 125),
            ):
                app._state, app.resume_job = state, job
                app.runner.paused_checkpoint.return_value = checkpoint
                AutoFacturasApp._sync_checkpoint_button(app)
                app.update_start_button.configure.assert_called_with(state="disabled")
                AutoFacturasApp._update_recovery_start(app)
            save.assert_not_called()
        app._state, app.resume_job = AppState.PAUSED, None
        AutoFacturasApp._sync_checkpoint_button(app)
        app.update_start_button.configure.assert_called_with(state="normal")

    def test_missing_or_out_of_range_checkpoint_does_not_replace_config(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "config.json"
            with self.assertRaises(ValueError):
                save_recovery_start(125, path)
            save_settings("Hotel", 124, 130, path=path, ano="26")
            original = path.read_bytes()
            for number in (123, 131):
                with self.assertRaises(ValueError):
                    save_recovery_start(number, path)
            self.assertEqual(path.read_bytes(), original)
