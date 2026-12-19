import logging
import threading

from src.core.utils import enter_times, press_key, write_text


def flujo_cafeteria(numero: int, logger: logging.Logger, stop_event: threading.Event, *, ano: str) -> None:
    """Introduce el número y la referencia siguiendo la secuencia de Cafetería."""
    if len(ano) != 2 or not ano.isascii() or not ano.isdigit():
        raise ValueError("El año debe tener dos cifras.")
    enter_times(1, logger, stop_event)
    write_text(ano, "Año", logger, stop_event)
    enter_times(1, logger, stop_event)
    press_key("c", "Serie C (Mayús+C)", logger, stop_event, modifier="shift")
    enter_times(1, logger, stop_event)
    write_text(str(numero), "Número de factura", logger, stop_event)
    enter_times(1, logger, stop_event)
    press_key("f12", "F12", logger, stop_event)
    press_key("enter", "Enter", logger, stop_event)
    write_text(f"FRA {numero}", "Referencia", logger, stop_event)
    press_key("enter", "Enter final", logger, stop_event, finalizes_invoice=True)
