"""Fixtures for the integration tests.

The ``juju`` fixture, which provides a temporary model, comes from pytest-jubilant.
"""

import os
import pathlib
import zipfile

import pytest
import yaml


@pytest.fixture(scope="session")
def charm() -> pathlib.Path:
    """Return the absolute path of the packed charm under test.

    Uses CHARM_PATH if set, otherwise the only .charm file in the current directory.
    """
    charm_path = os.environ.get("CHARM_PATH")
    if not charm_path:
        charms = list(pathlib.Path().glob("*.charm"))
        assert len(charms) == 1, (
            f"Expected exactly one .charm file, found {len(charms)}. "
            "Run 'charmcraft pack --platform <platform>' or set CHARM_PATH."
        )
        charm_path = charms[0]
    path = pathlib.Path(charm_path).resolve()
    assert path.is_file(), f"{path} is not a file"
    return path


@pytest.fixture(scope="session")
def base(charm: pathlib.Path) -> str:
    """Return the base the charm was built for, such as ``ubuntu@22.04``.

    A subordinate must run on the same base as its principal.
    """
    with zipfile.ZipFile(charm) as archive:
        manifest = yaml.safe_load(archive.read("manifest.yaml"))
    charm_base = manifest["bases"][0]
    return f"{charm_base['name']}@{charm_base['channel']}"
