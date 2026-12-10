from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any


APP_NAME = "Auto-Facturas"
VALID_CAJAS = {"Hotel", "Restaurante", "Cafetería", "Albergue"}


def data_dir() -> Path:
    base = os.getenv("LOCALAPPDATA")
    return (Path(base) if base else Path.home() / ".auto-facturas") / APP_NAME


def settings_path() -> Path:
    return data_dir() / "config.json"


def validate_range(initial: str | int, final: str | int) -> tuple[int, int]:
    try:
        start, end = int(initial), int(final)
    except (TypeError, ValueError) as exc:
        raise ValueError("Las facturas deben ser números enteros no negativos.") from exc
    if start < 0 or end < 0:
        raise ValueError("Las facturas deben ser números enteros no negativos.")
    if end < start:
        raise ValueError("La factura final no puede ser menor que la inicial.")
    return start, end


def load_settings(path: Path | None = None) -> dict[str, Any] | None:
    target = path or settings_path()
    try:
        value = json.loads(target.read_text(encoding="utf-8"))
        caja = value["caja"]
        start, end = validate_range(value["inicial"], value["final"])
        if caja not in VALID_CAJAS:
            return None
        loaded = {"caja": caja, "inicial": start, "final": end,
                  "show_welcome": bool(value.get("show_welcome", True)),
                  "ano": value.get("ano") if isinstance(value.get("ano"), str) and len(value["ano"]) == 2 and value["ano"].isascii() and value["ano"].isdigit() else None}
        recovery_start = value.get("recovery_start")
        if type(recovery_start) is int and start < recovery_start <= end + 1:
            loaded["recovery_start"] = recovery_start
        return loaded
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError):
        return None


def save_settings(caja: str, initial: int, final: int,
                  show_welcome: bool = True, path: Path | None = None, *, ano: str | None = None,
                  recovery_start: int | None = None) -> None:
    if ano is not None and (not isinstance(ano, str) or len(ano) != 2 or not ano.isascii() or not ano.isdigit()):
        raise ValueError("El año debe tener dos cifras.")
    if caja not in VALID_CAJAS:
        raise ValueError("Caja no válida.")
    start, end = validate_range(initial, final)
    target = path or settings_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_suffix(".tmp")
    settings = {"version": 4, "caja": caja, "inicial": start, "final": end,
                "ano": ano, "show_welcome": show_welcome}
    if recovery_start is not None:
        if type(recovery_start) is not int or not start < recovery_start <= end + 1:
            raise ValueError("El nuevo inicio no corresponde al rango guardado.")
        settings["recovery_start"] = recovery_start
    temporary.write_text(json.dumps(settings, ensure_ascii=False, indent=2), encoding="utf-8")
    temporary.replace(target)


def save_recovery_start(number: int, path: Path | None = None) -> None:
    saved = load_settings(path)
    if saved is None:
        raise ValueError("No hay una configuración guardada para esa factura.")
    save_settings(saved["caja"], saved["inicial"], saved["final"], saved["show_welcome"],
                  path, ano=saved["ano"], recovery_start=number)


def save_welcome_preference(show: bool, path: Path | None = None) -> None:
    current = load_settings(path) or {"caja": "Hotel", "inicial": 0, "final": 0}
    save_settings(current["caja"], current["inicial"], current["final"], show, path,
                  ano=current.get("ano"), recovery_start=current.get("recovery_start"))
