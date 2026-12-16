"""Distribution start: the clock time the user says deliveries begin (never the moment the plan is made)."""

from datetime import datetime, time

from .validation import LOCAL, dt


def distribution_start_at(day, clock):
    """Plan date plus the chosen "HH:MM" clock time, as an aware Europe/Istanbul datetime."""
    return datetime.combine(day, time.fromisoformat(str(clock)), tzinfo=LOCAL)


def closed_before_start(orders, start):
    """Orders (not cancelled/finished) whose delivery window ends before the distribution start."""
    skipped = {"CANCELLED", "UNSERVICEABLE", "DELIVERED", "LOADED"}
    return [o for o in orders if o["status"] not in skipped and dt(o["window_end"]) < start]


def start_time_message(orders, start):
    """Turkish rejection text naming the start time and the affected orders, or None when all fit."""
    late = closed_before_start(orders, start)
    if not late:
        return None, []
    ids = [str(o.get("external_id") or o["id"]) for o in late]
    clock = start.astimezone(LOCAL).strftime("%H:%M")
    message = (
        f"Dağıtım başlangıç saati {clock}. Teslimat saat aralığı bu saatten önce biten sipariş(ler): "
        f"{', '.join(ids)}. Bu siparişlerin teslimat saat aralığını genişletin veya daha erken bir "
        "dağıtım başlangıç saati seçin."
    )
    return message, ids
