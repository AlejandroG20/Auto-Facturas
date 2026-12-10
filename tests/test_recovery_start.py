import itertools
import logging
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from src.core.persistence import (load_settings, save_recovery_start, save_settings,
                                  save_welcome_preference)
from src.core.utils import ExecutionControl, press_key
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
                    else:
                        control.on_invoice_sent()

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
                expected = 126 if click else 124
                saved = load_settings(path)
                expected_settings = dict(caja=caja, inicial=124, final=130, ano="26", show_welcome=False)
                if click:
                    expected_settings["recovery_start"] = expected
                self.assertEqual(saved, expected_settings)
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
            for number in (123, 124, 132):
                with self.assertRaises(ValueError):
                    save_recovery_start(number, path)
            self.assertEqual(path.read_bytes(), original)

    def test_final_enter_counts_before_the_wait_in_every_cash_desk(self):
        for caja, flow in FLOWS.items():
            with self.subTest(caja=caja):
                runner = AutomationRunner(Mock(), logging.getLogger(__name__))
                final_wait = threading.Event()

                def final_delay(control):
                    final_wait.set()
                    control.stop_event.wait(2)
                    control.check()

                def tracked_press(key, description, logger, control, *, finalizes_invoice=False):
                    if finalizes_invoice:
                        with patch("src.core.utils.pause", side_effect=final_delay):
                            return press_key(key, description, logger, control, finalizes_invoice=True)
                    return press_key(key, description, logger, control)

                module = flow.__module__
                with (patch("src.core.runner.countdown"), patch("src.core.utils.pause"),
                      patch("src.core.utils.pyautogui.press") as press,
                      patch(f"{module}.write_text"), patch(f"{module}.press_key", side_effect=tracked_press)):
                    self.assertTrue(runner.start(caja, 4549, 4549, ano="26"))
                    try:
                        self.assertTrue(final_wait.wait(1))
                        self.assertTrue(runner.toggle_pause())
                        press.assert_called_with("enter")
                        self.assertEqual(runner.paused_checkpoint(), 4549)
                        runner.emit.assert_any_call("progress", current=4549, completed=1, total=1)
                    finally:
                        runner.stop()
                        runner.join(2)

    def test_failed_enter_does_not_count(self):
        callback = Mock()
        control = ExecutionControl(on_invoice_sent=callback)
        with (patch("src.core.utils.pyautogui.press", side_effect=RuntimeError("failed")),
              self.assertRaises(RuntimeError)):
            press_key("enter", "Enter final", logging.getLogger(__name__), control, finalizes_invoice=True)
        callback.assert_not_called()

    def test_recovering_an_exhausted_range_leaves_last_invoice_blank(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "config.json"
            save_settings("Hotel", 4543, 4549, path=path, ano="26")
            app = Mock()
            app._state, app.resume_job = AppState.PAUSED, None
            app.runner.paused_checkpoint.return_value = 4549
            with patch("src.gui.app.save_recovery_start",
                       side_effect=lambda number: save_recovery_start(number, path)):
                AutoFacturasApp._update_recovery_start(app)
            save_welcome_preference(False, path)
            with patch("src.gui.app.load_settings", return_value=load_settings(path)):
                AutoFacturasApp._load_last(app)
            app.initial.insert.assert_called_once_with(0, "4550")
            app.final.delete.assert_called_once_with(0, "end")
            app.final.insert.assert_not_called()
            app.runner.start.assert_not_called()
