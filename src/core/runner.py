from __future__ import annotations

import logging
import threading
from collections.abc import Callable

import pyautogui

from src.core.utils import AutomationStopped, ExecutionControl, countdown
from src.flow.albergue import flujo_albergue
from src.flow.cafeteria import flujo_cafeteria
from src.flow.hotel import flujo_hotel
from src.flow.restaurante import flujo_restaurante

Flow = Callable[[int, logging.Logger, ExecutionControl], None]
FLOWS: dict[str, Flow] = {"Hotel": flujo_hotel, "Restaurante": flujo_restaurante,
                          "Cafetería": flujo_cafeteria, "Albergue": flujo_albergue}


class AutomationRunner:
    def __init__(self, emit: Callable[..., None], logger: logging.Logger) -> None:
        self.emit, self.logger = emit, logger
        self.control = ExecutionControl()
        self._thread: threading.Thread | None = None
        self._lock = threading.Lock()
        self._last_completed: int | None = None

    @property
    def active(self) -> bool:
        return bool(self._thread and self._thread.is_alive())

    def start(self, caja: str, initial: int, final: int, ano: str | None = None) -> bool:
        with self._lock:
            if self.active:
                return False
            if (
                    not isinstance(ano, str) or len(ano) != 2
                    or not ano.isascii() or not ano.isdigit()):
                raise ValueError("Introduce el año con dos cifras.")
            self.control = ExecutionControl()
            self._last_completed = None
            self._thread = threading.Thread(target=self._run, args=(caja, initial, final, ano),
                                            name="auto-facturas", daemon=False)
            self._thread.start()
            return True

    def toggle_pause(self) -> bool:
        with self._lock:
            if not self.active or self.control.stop_event.is_set():
                return False
            if self.control.pause_event.is_set():
                self.control.pause_event.clear()
                self.emit("state", state="ejecutando", message="El proceso continúa.")
            else:
                self.control.pause_event.set()
                self.emit("state", state="pausado", message="Proceso en pausa. Pulsa Continuar cuando estés preparado.")
            return self.control.pause_event.is_set()

    def paused_checkpoint(self) -> int | None:
        """Return the last sequence that finished sending, not the current invoice."""
        with self._lock:
            if self.active and self.control.pause_event.is_set() and not self.control.stop_event.is_set():
                return self._last_completed
            return None

    def stop(self) -> None:
        with self._lock:
            self.control.stop_event.set()

    def join(self, timeout: float | None = None) -> None:
        if self._thread:
            self._thread.join(timeout)

    def _run(self, caja: str, initial: int, final: int, ano: str | None = None) -> None:
        completed, total = 0, final - initial + 1
        try:
            self.emit("state", state="cuenta atrás", message="Selecciona Fortune4 durante la cuenta atrás.")
            countdown(5, self.logger, self.control,
                      lambda value: self.emit("countdown", remaining=value))
            self.emit("state", state="ejecutando", message="Enviando la secuencia de pulsaciones.")
            for number in range(initial, final + 1):
                self.emit("progress", current=number, completed=completed, total=total)
                self.logger.info("%s | FACTURA %d | INICIO", caja.upper(), number)
                def record_sent():
                    nonlocal completed
                    with self._lock:
                        self._last_completed = number
                    completed += 1
                    self.logger.info("%s | FACTURA %d | SECUENCIA ENVIADA", caja.upper(), number)
                    self.emit("progress", current=number, completed=completed, total=total)

                self.control.on_invoice_sent = record_sent
                try:
                    FLOWS[caja](number, self.logger, self.control, ano=ano)
                finally:
                    self.control.on_invoice_sent = None
            self.emit("finished", state="completado", message="Secuencia completada. Revisa el resultado en Fortune4.")
        except AutomationStopped:
            self.logger.warning("PROCESO DETENIDO | Solicitud del usuario.")
            self.emit("finished", state="detenido", message="El proceso se ha detenido. No se enviarán más pulsaciones.")
        except pyautogui.FailSafeException:
            self.logger.warning("PARADA DE EMERGENCIA | FailSafe activado.")
            self.emit("finished", state="detenido", message="Parada de seguridad activada. No se enviarán más pulsaciones.")
        except Exception as exc:
            self.logger.exception("ERROR INESPERADO")
            message = "El proceso se ha detenido por un problema inesperado. Revisa el registro antes de volver a intentarlo."
            self.emit("finished", state="error", message=message)
