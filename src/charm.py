#!/usr/bin/env python3
# Copyright 2022 Erik Lonroth <erik.lonroth@gmail.com>
# See LICENSE file for licensing details.
#
# Learn more at: https://juju.is/docs/sdk

"""snmpd service charm."""

import logging
from pathlib import Path

import ops
from charmlibs import systemd
from jinja2 import Environment, FileSystemLoader

import snmpd

logger = logging.getLogger(__name__)

TEMPLATE_DIR = Path(__file__).parent.parent / "templates"


class SnmpdCharm(ops.CharmBase):
    """snmpd service charm."""

    def __init__(self, *args):
        super().__init__(*args)

        self._stopped = False

        self.framework.observe(self.on.install, self._on_install)
        self.framework.observe(self.on.config_changed, self._on_config_changed)
        self.framework.observe(self.on.stop, self._on_stop)
        self.framework.observe(self.on.remove, self._on_stop)
        self.framework.observe(self.on.collect_unit_status, self._on_collect_unit_status)

    def _on_install(self, _event: ops.InstallEvent):
        """Install snmpd. If that fails, the unit goes into error and Juju tries again."""
        self.unit.status = ops.MaintenanceStatus("Installing snmpd")
        snmpd.install()

    def _on_config_changed(self, _event: ops.ConfigChangedEvent):
        """Apply the configuration. Juju also sends this after installing and upgrading."""
        self.unit.status = ops.MaintenanceStatus("Configuring snmpd")
        self.unit.set_ports(ops.Port("udp", 161))
        try:
            snmpd.configure(self._render_config())
        except systemd.SystemdError as error:
            # Probably caused by the config options, so the unit's status asks the user to act.
            logger.error("snmpd didn't start: %s", error)
        self.unit.set_workload_version(snmpd.version())

    def _on_stop(self, _event: ops.EventBase):
        """Stop the service before the unit is removed."""
        snmpd.stop()
        self._stopped = True

    def _on_collect_unit_status(self, event: ops.CollectStatusEvent):
        """Report whether snmpd is running and accepted its configuration."""
        if self._stopped:
            event.add_status(ops.MaintenanceStatus("snmpd is stopped"))
            return
        if not snmpd.is_running():
            event.add_status(
                ops.BlockedStatus(
                    "snmpd isn't running, check 'journalctl -u snmpd' on the machine"
                )
            )
        elif problems := snmpd.config_problems():
            event.add_status(
                ops.BlockedStatus(f"snmpd ignored invalid configuration: {'; '.join(problems)}")
            )
        event.add_status(ops.ActiveStatus())

    def _render_config(self) -> str:
        """Return the contents of snmpd.conf."""
        config_attrs = {
            "sysLocation": self.sys_location,
            "sysContact": self.sys_contact,
            "acls": [line.strip() for line in self.acls.splitlines()],
            "monitorDisks": self.monitor_disks,
            "diskThreshold": self.disk_threshold,
            "other": [line.strip() for line in self.other.splitlines()],
        }

        environment = Environment(loader=FileSystemLoader(TEMPLATE_DIR))
        return environment.get_template("snmpd.conf").render(config_attrs)

    @property
    def sys_location(self) -> str:
        """SNMP sysLocation."""
        return str(self.config["sysLocation"])

    @property
    def sys_contact(self) -> str:
        """SNMP sysContact."""
        return str(self.config["sysContact"])

    @property
    def acls(self) -> str:
        """SNMP ACLs."""
        return str(self.config["acls"])

    @property
    def monitor_disks(self) -> bool:
        """Whether all disks should be monitored."""
        return bool(self.config["monitor-disks"])

    @property
    def disk_threshold(self) -> int:
        """Minimum percentage of free disk space."""
        return int(self.config["disk-threshold"])

    @property
    def other(self) -> str:
        """SNMP other config."""
        return str(self.config["other"])


if __name__ == "__main__":
    ops.main(SnmpdCharm)
