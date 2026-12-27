import unittest
from unittest.mock import patch

import ops
from charmlibs import apt, systemd
from ops import testing

from charm import SnmpdCharm


class TestSnmpdCharm(unittest.TestCase):
    def setUp(self):
        # The whole module, so that no test touches this machine.
        self.snmpd = patch("charm.snmpd").start()
        self.addCleanup(patch.stopall)
        self.snmpd.is_running.return_value = True
        self.snmpd.config_problems.return_value = []
        self.snmpd.version.return_value = "5.9.4"
        self.ctx = testing.Context(SnmpdCharm)

    def test_install(self):
        self.ctx.run(self.ctx.on.install(), testing.State())
        self.snmpd.install.assert_called_once_with()

    def test_failed_install_is_an_error(self):
        self.snmpd.install.side_effect = apt.PackageError("no network")
        with self.assertRaises(testing.errors.UncaughtCharmError) as caught:
            self.ctx.run(self.ctx.on.install(), testing.State())
        self.assertIsInstance(caught.exception.__cause__, apt.PackageError)

    def test_config_is_applied(self):
        config = {
            "sysLocation": "Rack 4",
            "acls": "rocommunity one 192.0.2.1\n  rocommunity two 192.0.2.2",
            "other": "rouser monitor authPriv",
        }
        state = self.ctx.run(self.ctx.on.config_changed(), testing.State(config=config))
        lines = self.snmpd.configure.call_args.args[0].splitlines()
        self.assertIn("sysLocation    Rack 4", lines)
        self.assertIn("rocommunity one 192.0.2.1", lines)
        self.assertIn("rocommunity two 192.0.2.2", lines)
        self.assertIn("rouser monitor authPriv", lines)
        self.assertEqual(state.unit_status, ops.ActiveStatus())
        self.assertEqual(state.workload_version, "5.9.4")

    def test_snmp_port_is_opened(self):
        state = self.ctx.run(self.ctx.on.config_changed(), testing.State())
        self.assertEqual(state.opened_ports, {testing.UDPPort(161)})

    def test_blocked_if_snmpd_does_not_start(self):
        self.snmpd.configure.side_effect = systemd.SystemdError("failed")
        self.snmpd.is_running.return_value = False
        state = self.ctx.run(self.ctx.on.config_changed(), testing.State())
        self.assertIsInstance(state.unit_status, ops.BlockedStatus)
        self.assertIn("isn't running", state.unit_status.message)

    def test_blocked_if_snmpd_stops_later(self):
        self.snmpd.is_running.return_value = False
        state = self.ctx.run(self.ctx.on.update_status(), testing.State())
        self.assertIsInstance(state.unit_status, ops.BlockedStatus)

    def test_blocked_if_config_is_invalid(self):
        self.snmpd.config_problems.return_value = ["Unknown token: nonsense."]
        state = self.ctx.run(self.ctx.on.config_changed(), testing.State())
        self.assertIsInstance(state.unit_status, ops.BlockedStatus)
        self.assertIn("Unknown token: nonsense.", state.unit_status.message)

    def test_stop_and_remove(self):
        self.snmpd.is_running.return_value = False
        for event in (self.ctx.on.stop(), self.ctx.on.remove()):
            with self.subTest(event.name):
                self.snmpd.stop.reset_mock()
                state = self.ctx.run(event, testing.State())
                self.snmpd.stop.assert_called_once_with()
                self.assertEqual(state.unit_status, ops.MaintenanceStatus("snmpd is stopped"))


if __name__ == "__main__":
    unittest.main()
