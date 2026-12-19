import logging
import unittest
from unittest.mock import patch

from src.core.utils import AutomationStopped, ExecutionControl
from src.flow.cafeteria import flujo_cafeteria


class CafeteriaSerieTests(unittest.TestCase):
    def test_sends_shift_c_between_year_and_invoice(self):
        actions = []
        with (
            patch("src.core.utils.pause"),
            patch("src.core.utils._check_failsafe"),
            patch("src.core.utils.keyboard.write", side_effect=lambda c: actions.append(("text", c))),
            patch("src.core.utils.pyautogui.press", side_effect=lambda k: actions.append(("key", k))),
            patch("src.core.utils.pyautogui.hotkey", side_effect=lambda *keys: actions.append(("hotkey", *keys))),
        ):
            flujo_cafeteria(7, logging.getLogger("cafeteria"), ExecutionControl(), ano="21")
        self.assertEqual(actions[:9], [
            ("key", "enter"), ("text", "2"), ("text", "1"), ("key", "enter"),
            ("hotkey", "shift", "c"), ("key", "enter"), ("text", "7"),
            ("key", "enter"), ("key", "f12"),
        ])

    def test_stopped_lot_never_sends_series(self):
        ctl = ExecutionControl()
        ctl.stop_event.set()
        with patch("src.core.utils.pyautogui.hotkey") as hotkey:
            with self.assertRaises(AutomationStopped):
                flujo_cafeteria(7, logging.getLogger("cafeteria"), ctl, ano="21")
            hotkey.assert_not_called()
