"""Config flow for Vacuum Schedule: one entry per vacuum."""

from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.core import callback
from homeassistant.helpers.selector import (
    EntitySelector,
    EntitySelectorConfig,
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
)

from .const import CONF_RUN_BUFFER, CONF_VACUUM, DEFAULT_RUN_BUFFER, DOMAIN, MAX_RUN_BUFFER, MIN_RUN_BUFFER

_RUN_BUFFER_SELECTOR = NumberSelector(
    NumberSelectorConfig(
        min=MIN_RUN_BUFFER,
        max=MAX_RUN_BUFFER,
        step=1,
        mode=NumberSelectorMode.BOX,
        unit_of_measurement="min",
    )
)


class VacuumScheduleConfigFlow(ConfigFlow, domain=DOMAIN):
    """Add a vacuum."""

    VERSION = 1

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Pick the vacuum and its run buffer."""
        if user_input is not None:
            vacuum = user_input[CONF_VACUUM]
            await self.async_set_unique_id(vacuum)
            self._abort_if_unique_id_configured()
            state = self.hass.states.get(vacuum)
            return self.async_create_entry(
                title=state.name if state else vacuum,
                data={CONF_VACUUM: vacuum},
                options={CONF_RUN_BUFFER: int(user_input[CONF_RUN_BUFFER])},
            )

        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_VACUUM): EntitySelector(EntitySelectorConfig(domain="vacuum")),
                    vol.Required(CONF_RUN_BUFFER, default=DEFAULT_RUN_BUFFER): _RUN_BUFFER_SELECTOR,
                }
            ),
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        """Return the options flow."""
        return VacuumScheduleOptionsFlow()


class VacuumScheduleOptionsFlow(OptionsFlow):
    """Change the run buffer."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Show the run buffer."""
        if user_input is not None:
            return self.async_create_entry(data={CONF_RUN_BUFFER: int(user_input[CONF_RUN_BUFFER])})

        current = self.config_entry.options.get(CONF_RUN_BUFFER, DEFAULT_RUN_BUFFER)
        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema(
                {vol.Required(CONF_RUN_BUFFER, default=current): _RUN_BUFFER_SELECTOR}
            ),
        )
