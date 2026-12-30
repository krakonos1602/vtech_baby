"""Switches: status LED, temperature alerts, sound detection and motion recording."""
from __future__ import annotations

import dataclasses
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any

from homeassistant.components.switch import SwitchEntity, SwitchEntityDescription
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .entity import VtechEntity
from .manager import CameraManager, CameraState


async def _led(m: CameraManager, on: bool) -> None:
    await m.async_command(lambda s: s.set_status_led(on))
    m.async_patch_state(status_led=on)


async def _temp_alert(m: CameraManager, on: bool) -> None:
    await m.async_command(lambda s: s.set_temp_alert(enabled=on))
    if m.data.temp_alert:
        m.async_patch_state(temp_alert=dataclasses.replace(m.data.temp_alert, enabled=on))


async def _sound(m: CameraManager, on: bool) -> None:
    await m.async_command(lambda s: s.set_sound_detect(on))
    m.async_patch_state(sound_detect=on)


def _recording_enabled(state: CameraState) -> bool | None:
    if not (state.devinfo and state.devinfo.rm5756v2_2218 and state.motion and state.motion.record in (0, 1)):
        return None
    return bool(state.motion.record)


async def _motion_recording(m: CameraManager, on: bool) -> None:
    session = m.session
    actual = await m.async_command(lambda s: s.set_motion_recording(on))
    if m.session is not session:
        raise HomeAssistantError("Camera reconnected while checking motion recording")
    m.async_patch_state(motion=actual)
    if actual.record != int(on):
        raise HomeAssistantError("Camera did not confirm the requested motion recording setting")


@dataclass(frozen=True, kw_only=True)
class VtechSwitchDescription(SwitchEntityDescription):
    is_on: Callable[[CameraState], bool | None]
    write: Callable[[CameraManager, bool], Awaitable[None]]


SWITCHES: tuple[VtechSwitchDescription, ...] = (
    VtechSwitchDescription(key="status_led", entity_category=EntityCategory.CONFIG,
                           is_on=lambda s: s.status_led, write=_led),
    VtechSwitchDescription(key="temperature_alerts", entity_category=EntityCategory.CONFIG,
                           is_on=lambda s: s.temp_alert.enabled if s.temp_alert else None, write=_temp_alert),
    VtechSwitchDescription(key="sound_detection", entity_category=EntityCategory.CONFIG,
                           is_on=lambda s: s.sound_detect, write=_sound),
)


async def async_setup_entry(hass: HomeAssistant, entry, async_add_entities: AddConfigEntryEntitiesCallback) -> None:
    m = entry.runtime_data
    descriptions = list(SWITCHES)
    if m.data and m.data.devinfo and m.data.devinfo.rm5756v2_2218:
        descriptions.append(VtechSwitchDescription(
            key="motion_recording", entity_category=EntityCategory.CONFIG,
            is_on=_recording_enabled, write=_motion_recording))
    async_add_entities(VtechSwitch(m, d) for d in descriptions)


class VtechSwitch(VtechEntity, SwitchEntity):
    entity_description: VtechSwitchDescription

    def __init__(self, manager: CameraManager, description: VtechSwitchDescription) -> None:
        super().__init__(manager, description.key)
        self.entity_description = description

    @property
    def is_on(self) -> bool | None:
        st = self.coordinator.data
        return self.entity_description.is_on(st) if st else None

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self.entity_description.write(self.coordinator, True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self.entity_description.write(self.coordinator, False)
