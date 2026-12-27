# Changelog

## 4.0

* Add support for newer series (26.04)
* Remove support for older series (20.04)
* Update to ops 3, which needs Python 3.10 or newer
* Lock the versions of the charm's Python dependencies
* Fail the installation if snmpd can't be installed, instead of reporting active
* Report blocked if snmpd isn't running or ignores invalid configuration
* Disable snmpd when the charm is removed, so that it doesn't start again
* Open UDP port 161, so that `juju expose` works
* Only declare support for amd64, because arm64 was never released
* Add a logo to the charm's icon

## 3.0

* Update to new charmcraft.yaml syntax
* Add support for newer series (24.04)
* Remove support for older series (18.04)

## 2.0

* Convert from reactive to ops framework
* Add support for newer series (Jammy)

## 1.0

* Update for charmcraft pack
* Add support for newer series (focal)
