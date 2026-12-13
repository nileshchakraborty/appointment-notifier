"""Send a Talos Telegram warning when the Fedora host battery runs low."""

from __future__ import annotations

import asyncio
import logging
from pathlib import Path
from typing import Callable

from .store import AlertStore


LOGGER = logging.getLogger(__name__)
STATE_KEY = "talos_fedora_battery_alert_sent"


def read_battery(power_supply_root: Path = Path("/sys/class/power_supply")) -> tuple[int, str] | None:
    """Return the lowest battery percentage and its status, if one exists."""
    batteries: list[tuple[int, str]] = []
    for device in power_supply_root.glob("*"):
        try:
            if (device / "type").read_text().strip().lower() != "battery":
                continue
            capacity = int((device / "capacity").read_text().strip())
            status = (device / "status").read_text().strip().lower()
        except (OSError, ValueError):
            LOGGER.warning("Could not read battery information from %s", device)
            continue
        if 0 <= capacity <= 100:
            batteries.append((capacity, status))
    return min(batteries, default=None)


class BatteryAlert:
    def __init__(
        self,
        store: AlertStore,
        send_message: Callable[[str, str], None],
        chat_ids: tuple[str, ...],
        power_supply_root: Path = Path("/sys/class/power_supply"),
    ) -> None:
        self.store = store
        self.send_message = send_message
        self.chat_ids = tuple(dict.fromkeys(chat_id for chat_id in chat_ids if chat_id))
        self.power_supply_root = power_supply_root

    async def check_once(self) -> None:
        battery = read_battery(self.power_supply_root)
        if battery is None:
            return
        capacity, status = battery
        if capacity >= 20:
            if self.store.get_state(STATE_KEY) == "1":
                self.store.set_state(STATE_KEY, "0")
            for chat_id in self.chat_ids:
                if self.store.get_state(f"{STATE_KEY}:{chat_id}") == "1":
                    self.store.set_state(f"{STATE_KEY}:{chat_id}", "0")
            return
        if capacity >= 15 or status not in {"discharging", "not charging"}:
            return
        if self.store.get_state(STATE_KEY) == "1" or not self.chat_ids:
            return
        message = (
            f"⚠️ Fedora battery is at {capacity}% and {status}. "
            "Connect power now; Talos services may stop if the battery runs out."
        )
        for chat_id in self.chat_ids:
            recipient_state = f"{STATE_KEY}:{chat_id}"
            if self.store.get_state(recipient_state) == "1":
                continue
            response = await asyncio.to_thread(self.send_message, chat_id, message)
            if isinstance(response, dict) and response.get("ok") is False:
                raise RuntimeError("Telegram rejected the low-battery alert")
            self.store.set_state(recipient_state, "1")
        self.store.set_state(STATE_KEY, "1")
        LOGGER.info("Sent Fedora low-battery alert at %s%%", capacity)

    async def run(self, interval_seconds: int = 60) -> None:
        if not self.chat_ids:
            LOGGER.warning("Fedora battery alert disabled: no numeric Talos Telegram chat IDs configured")
            return
        while True:
            try:
                await self.check_once()
            except asyncio.CancelledError:
                raise
            except Exception:
                LOGGER.exception("Fedora battery alert check failed; will retry")
            await asyncio.sleep(interval_seconds)
