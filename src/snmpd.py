"""Install, configure and control the snmpd service."""

import logging
import re
import subprocess
import time
from pathlib import Path

from charmlibs import apt, systemd

logger = logging.getLogger(__name__)

PACKAGE = "snmpd"
SERVICE = "snmpd.service"
CONFIG_PATH = Path("/etc/snmp/snmpd.conf")

# Seconds to wait before each new attempt. Another process may be using apt.
INSTALL_RETRY_DELAYS = (10, 30)

CONFIG_PROBLEM = re.compile(rf"{re.escape(str(CONFIG_PATH))}: line \d+: (?:Warning|Error): (.+)")


def install() -> None:
    """Install the snmpd package.

    Raises:
        apt.PackageError: if the package can't be installed after several attempts.
        subprocess.CalledProcessError: if the package isn't known and apt can't be updated.
    """
    for delay in INSTALL_RETRY_DELAYS:
        try:
            _install()
            return
        except (apt.PackageError, subprocess.CalledProcessError) as error:
            logger.warning("Installing snmpd failed, retrying in %s seconds: %s", delay, error)
            time.sleep(delay)
    _install()


def _install() -> None:
    try:
        apt.update()
    except subprocess.CalledProcessError:
        # Any broken repository on the machine causes this, such as one added by the principal
        # charm. snmpd may still be installable.
        logger.warning("Updating the apt cache failed, trying to install snmpd anyway")
    apt.add_package(PACKAGE)


def version() -> str:
    """Return the version of the installed package."""
    return apt.DebianPackage.from_installed_package(PACKAGE).fullversion


def configure(config: str) -> None:
    """Write the configuration file, and restart snmpd to apply it.

    Raises:
        systemd.SystemdError: if snmpd doesn't start.
    """
    CONFIG_PATH.write_text(config)
    # Removing the charm disables the service, so enable it in case the charm was here before.
    systemd.service_enable(SERVICE)
    systemd.service_restart(SERVICE)


def stop() -> None:
    """Stop snmpd, and don't start it again when the machine restarts.

    Raises:
        systemd.SystemdError: if snmpd is still running.
    """
    for action in (systemd.service_stop, systemd.service_disable):
        try:
            action(SERVICE)
        except systemd.SystemdError as error:
            # Expected if the package was never installed or has been removed.
            logger.warning("%s", error)
    if is_running():
        raise systemd.SystemdError("snmpd is still running after stopping it")


def is_running() -> bool:
    """Report whether snmpd is running."""
    return systemd.service_running(SERVICE)


def config_problems() -> list[str]:
    """Return what snmpd logged about configuration lines it couldn't use when it started."""
    invocation = subprocess.run(
        ["/usr/bin/systemctl", "show", "--property=InvocationID", "--value", SERVICE],
        capture_output=True,
        check=True,
        text=True,
    ).stdout.strip()
    if not invocation:  # Not started since the machine booted.
        return []
    log = subprocess.run(
        [
            "/usr/bin/journalctl",
            "--quiet",
            "--output=cat",
            f"_SYSTEMD_INVOCATION_ID={invocation}",
        ],
        capture_output=True,
        check=True,
        text=True,
    ).stdout
    # snmpd logs each error twice.
    return list(dict.fromkeys(CONFIG_PROBLEM.findall(log)))
