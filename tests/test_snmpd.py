import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import call, patch

from charmlibs import apt, systemd

import snmpd

APT_UPDATE_ERROR = subprocess.CalledProcessError(100, "apt-get update")

# Copied from snmpd 5.9.4 on Ubuntu 24.04.
LOG = """\
/etc/snmp/snmpd.conf: line 7: Warning: Unknown token: nonsense.
/etc/snmp/snmpd.conf: line 9: Error: Blank line following rocommunity token.
net-snmp: 1 error(s) in config file(s)
/etc/snmp/snmpd.conf: line 9: Error: Blank line following rocommunity token.
net-snmp: 1 error(s) in config file(s)
"""


class TestInstall(unittest.TestCase):
    def setUp(self):
        self.update = patch.object(apt, "update").start()
        self.add = patch.object(apt, "add_package").start()
        self.sleep = patch("time.sleep").start()
        self.addCleanup(patch.stopall)

    def test_success(self):
        snmpd.install()
        self.add.assert_called_once_with("snmpd")
        self.sleep.assert_not_called()

    def test_broken_repository_is_tolerated(self):
        self.update.side_effect = APT_UPDATE_ERROR
        snmpd.install()
        self.add.assert_called_once_with("snmpd")

    def test_temporary_failures_are_retried(self):
        self.add.side_effect = [apt.PackageError("locked"), APT_UPDATE_ERROR, None]
        snmpd.install()
        self.assertEqual(self.add.call_count, 3)

    def test_persistent_failure_is_raised(self):
        self.add.side_effect = apt.PackageError("no such package")
        with self.assertRaises(apt.PackageError):
            snmpd.install()
        self.assertEqual(self.add.call_count, 3)


class TestService(unittest.TestCase):
    def setUp(self):
        self.command = patch("subprocess.run").start()
        self.addCleanup(patch.stopall)

    def commands(self):
        return [call.args[0] for call in self.command.call_args_list]

    def test_configure(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "snmpd.conf"
            with patch.object(snmpd, "CONFIG_PATH", path):
                self.command.return_value.returncode = 0
                snmpd.configure("sysLocation here\n")
            self.assertEqual(path.read_text(), "sysLocation here\n")
        self.assertEqual(
            self.commands(),
            [["systemctl", "enable", "snmpd.service"], ["systemctl", "restart", "snmpd.service"]],
        )

    def test_stop(self):
        self.command.return_value.returncode = 3  # What is-active returns for a stopped service.
        snmpd.stop()
        self.assertEqual(
            self.commands()[:2],
            [["systemctl", "stop", "snmpd.service"], ["systemctl", "disable", "snmpd.service"]],
        )

    def test_config_problems(self):
        self.command.side_effect = [
            subprocess.CompletedProcess([], 0, stdout="0123abcd\n"),
            subprocess.CompletedProcess([], 0, stdout=LOG),
        ]
        self.assertEqual(
            snmpd.config_problems(),
            ["Unknown token: nonsense.", "Blank line following rocommunity token."],
        )
        self.assertIn("_SYSTEMD_INVOCATION_ID=0123abcd", self.commands()[1])

    def test_no_config_problems_if_never_started(self):
        self.command.return_value = subprocess.CompletedProcess([], 0, stdout="\n")
        self.assertEqual(snmpd.config_problems(), [])


class TestStopErrors(unittest.TestCase):
    def setUp(self):
        error = systemd.SystemdError("no such unit")
        self.stop = patch.object(systemd, "service_stop", side_effect=error).start()
        self.disable = patch.object(systemd, "service_disable", side_effect=error).start()
        self.running = patch.object(systemd, "service_running").start()
        self.addCleanup(patch.stopall)

    def test_missing_service_does_not_prevent_removal(self):
        self.running.return_value = False
        snmpd.stop()
        self.assertEqual(self.disable.call_args, call("snmpd.service"))

    def test_still_running_is_an_error(self):
        self.running.return_value = True
        with self.assertRaises(systemd.SystemdError):
            snmpd.stop()


if __name__ == "__main__":
    unittest.main()
