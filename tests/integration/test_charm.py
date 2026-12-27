"""Deploy the charm next to a principal and check that snmpd really works."""

import pathlib
import time

import jubilant
import pytest

APP = "snmp-daemon"
PRINCIPAL = "ubuntu"
PRINCIPAL_UNIT = f"{PRINCIPAL}/0"
SYS_LOCATION_OID = "1.3.6.1.2.1.1.6.0"


def deployed_and_active(status: jubilant.Status) -> bool:
    """Report whether the subordinate unit exists and everything is active."""
    return bool(status.get_units(APP)) and jubilant.all_active(status, APP, PRINCIPAL)


def service_state(juju: jubilant.Juju, query: str = "is-active") -> str:
    """Return what systemd reports for snmpd, such as ``active`` or ``inactive``."""
    # The command exits non-zero when the answer is negative, which isn't an error here.
    task = juju.exec(f"systemctl {query} snmpd.service || true", unit=PRINCIPAL_UNIT)
    return task.stdout.strip()


def wait_for_sys_location(juju: jubilant.Juju, expected: str, timeout: float = 120) -> None:
    """Query snmpd over SNMP until it reports the expected sysLocation."""
    command = f"snmpget -v2c -c public -Oqv 127.0.0.1 {SYS_LOCATION_OID}"
    deadline = time.monotonic() + timeout
    result = "no response"
    while time.monotonic() < deadline:
        try:
            result = juju.exec(command, unit=PRINCIPAL_UNIT).stdout.strip().strip('"')
        except jubilant.TaskError as error:  # snmpd may be restarting.
            result = str(error)
        if result == expected:
            return
        time.sleep(3)
    pytest.fail(f"sysLocation was not {expected!r} after {timeout}s, last result: {result}")


@pytest.mark.juju_setup
def test_deploy_and_integrate(juju: jubilant.Juju, charm: pathlib.Path, base: str):
    """The charm becomes active when related to a principal over juju-info."""
    juju.deploy(PRINCIPAL, base=base, channel="latest/stable")
    juju.deploy(charm, app=APP, base=base)
    juju.integrate(f"{PRINCIPAL}:juju-info", f"{APP}:host-system")
    juju.wait(deployed_and_active, error=jubilant.any_error, timeout=20 * 60)

    # The SNMP client isn't part of the charm; it's only needed to query the daemon.
    juju.exec(
        "DEBIAN_FRONTEND=noninteractive apt-get -o DPkg::Lock::Timeout=300 install -y snmp",
        unit=PRINCIPAL_UNIT,
    )


def test_service_is_running(juju: jubilant.Juju):
    """Active status means that snmpd is really running."""
    assert service_state(juju) == "active"


def test_default_config_is_served(juju: jubilant.Juju):
    """The daemon answers SNMP queries using the charm's default config."""
    wait_for_sys_location(juju, "undermydesk")


def test_config_change_is_applied(juju: jubilant.Juju):
    """Changing a config option reconfigures the running daemon."""
    juju.config(APP, {"sysLocation": "integration-test-rack"})
    wait_for_sys_location(juju, "integration-test-rack")
    juju.wait(deployed_and_active, error=jubilant.any_error)
    assert service_state(juju) == "active"


def test_port_is_opened(juju: jubilant.Juju):
    """The charm opens the SNMP port, so that ``juju expose`` can allow access to it."""
    (unit,) = juju.status().get_units(APP).values()
    assert unit.open_ports == ["161/udp"]


def test_invalid_config_blocks_until_fixed(juju: jubilant.Juju):
    """Lines that snmpd can't use are reported, and correcting them is enough to recover."""
    juju.config(APP, {"other": "nonsense directive"})
    status = juju.wait(lambda status: jubilant.all_blocked(status, APP), timeout=300)
    assert "nonsense" in status.apps[APP].app_status.message

    juju.config(APP, reset="other")
    juju.wait(deployed_and_active, error=jubilant.any_error, timeout=300)


def test_stopped_service_is_reported(juju: jubilant.Juju):
    """The unit isn't active when snmpd isn't running."""
    juju.exec("systemctl stop snmpd.service", unit=PRINCIPAL_UNIT)
    # Shorten the wait for the event that notices this, which is five minutes by default.
    juju.model_config({"update-status-hook-interval": "1m"})
    juju.wait(lambda status: jubilant.all_blocked(status, APP), timeout=300)

    juju.exec("systemctl start snmpd.service", unit=PRINCIPAL_UNIT)
    juju.wait(deployed_and_active, error=jubilant.any_error, timeout=300)


@pytest.mark.juju_teardown
def test_remove_relation_stops_service(juju: jubilant.Juju):
    """Removing the relation removes the subordinate unit and stops snmpd for good."""
    juju.remove_relation(f"{PRINCIPAL}:juju-info", f"{APP}:host-system")
    juju.wait(lambda status: not status.get_units(APP), error=jubilant.any_error, timeout=600)
    assert service_state(juju) == "inactive"
    assert service_state(juju, "is-enabled") == "disabled"
