# SNMP Daemon charm

This [Juju](https://canonical.com/juju) charm installs and configures `snmpd`, the
[Net-SNMP](https://www.net-snmp.org/) agent, so that a monitoring system can query
your machines over SNMP.

It is a subordinate charm: you relate it to another application, and it runs on
each of that application's machines. It supports Ubuntu 20.04, 22.04 and 24.04
on amd64.

## Tutorial

In this tutorial you deploy `snmpd` next to an application, query it, and then
let another machine query it too. You need a Juju machine controller, such as
[one on LXD](https://canonical.com/juju/docs/juju/latest/).

### Deploy

Create a model, deploy an Ubuntu machine and the charm, and relate them. Both
applications must use the same base:

```shell
juju add-model snmp-tutorial
juju deploy ubuntu --base ubuntu@24.04
juju deploy snmp-daemon --base ubuntu@24.04
juju integrate ubuntu snmp-daemon
```

Run `juju status --watch 5s` until the `snmp-daemon/0` unit, listed under
`ubuntu/0`, is active with the message `snmpd installed/configured`. This takes a
few minutes. Press Ctrl+C to stop watching.

### Query the daemon

By default only the machine itself can query `snmpd`. Install an SNMP client on
it, and ask for the system location:

```shell
juju ssh ubuntu/0 -- 'sudo apt-get update && sudo apt-get install -y snmp'
juju ssh ubuntu/0 -- snmpget -v2c -c public 127.0.0.1 1.3.6.1.2.1.1.6.0
```

The answer is the default value of the `sysLocation` option:

```text
iso.3.6.1.2.1.1.6.0 = STRING: "undermydesk"
```

### Change the configuration

Set a real location:

```shell
juju config snmp-daemon sysLocation="Rack 4, Room 101"
```

When `juju status` shows the unit as active and idle again, repeat the `snmpget`
command. It now returns `"Rack 4, Room 101"`.

### Allow another machine

Give your monitoring machine access with its own community string. Replace
`192.0.2.10` with its IP address:

```shell
juju config snmp-daemon acls="rocommunity public localhost
rocommunity my-community 192.0.2.10"
```

From that machine, query the public address that `juju status` shows for the unit:

```shell
snmpget -v2c -c my-community <unit address> 1.3.6.1.2.1.1.6.0
```

### Clean up

```shell
juju destroy-model snmp-tutorial
```

## Relation

| Endpoint | Interface | Required | Purpose |
|---|---|---|---|
| `host-system` | `juju-info` | Yes | Attaches the charm to the machines of another application |

Every Juju machine application provides `juju-info` without declaring it, so the
charm works with any of them. No data is exchanged. Until this relation exists,
the charm has no units and does nothing.

Removing the relation stops `snmpd`. The package and its configuration stay on the
machine, and the service is still enabled, so it starts again if the machine
restarts. To remove it completely, run `sudo apt-get purge snmpd` on the machine.

## Configuration

Set these with `juju config snmp-daemon <option>=<value>`. Each change rewrites
`/etc/snmp/snmpd.conf` and restarts `snmpd`.

| Option | Default | Purpose |
|---|---|---|
| `sysLocation` | `undermydesk` | Where the machine is |
| `sysContact` | `John Doe <john.doe@example.org>` | Who is responsible for the machine |
| `acls` | `rocommunity public localhost` | Access rules, one per line, copied into `snmpd.conf` |
| `monitor-disks` | `true` | Monitor all disks, and report an error when free space is below `disk-threshold` |
| `disk-threshold` | `10` | The minimum percentage of free disk space. Only used with `monitor-disks` |
| `other` | empty | Any other `snmpd.conf` lines, added to the end of the file |

The [snmpd.conf manual](https://manpages.ubuntu.com/manpages/noble/en/man5/snmpd.conf.5.html)
describes everything that `acls` and `other` accept.

### Security

SNMP versions 1 and 2c send the community string and all data unencrypted. Limit
each community to the addresses that need it, and only use it on a network you
trust. Where you can, use SNMPv3 with authentication and encryption instead:

```shell
juju config snmp-daemon other="createUser monitor SHA <auth password> AES <privacy password>
rouser monitor authPriv"
```

Anyone who can read the model's configuration can see the community strings and
passwords in it.

## Differences from the Ubuntu package

A plain `apt install snmpd` on Ubuntu 24.04 is set up differently:

- **Addresses:** the package only listens on the local machine. The charm listens
  on every IPv4 address, UDP port 161, and relies on `acls` to refuse requests.
- **Data:** the package only shows basic system information to the `public`
  community. The charm's default `acls` show everything, but only to the machine
  itself.
- **Disk monitoring:** on by default with the charm, off with the package.
- **Extra files:** the package reads `/etc/snmp/snmpd.conf.d`. The charm's
  configuration doesn't, so use `other` instead.

## Limitations

- The charm overwrites `/etc/snmp/snmpd.conf`, so changes made to it by hand are
  lost.
- The configuration isn't validated. The unit stays active even if `snmpd` ignores
  a line it doesn't understand. After changing `acls` or `other`, check the log
  with `journalctl -u snmpd` on the machine.
- `juju expose` doesn't open the SNMP port. If a cloud firewall protects the
  machine, allow UDP port 161 there yourself.
- Over IPv6, only the machine itself can query `snmpd`.
- The charm doesn't upgrade the `snmpd` package after installing it. Keep it up to
  date like the machine's other packages.
- Only deploy one application of this charm to a machine, because they would
  overwrite each other's configuration.

## Contributing and support

- [Report a problem or ask a question](https://github.com/jblesener/juju_snmpd/issues)
- [Contribute to the charm](https://github.com/jblesener/juju_snmpd/blob/main/CONTRIBUTING.md)
- [Report a security problem](https://github.com/jblesener/juju_snmpd/blob/main/SECURITY.md)

This charm was created by Bert JW Regeer <bertjw@regeer.org> and is maintained by
John Blesener <jblesener@reactivelabs.com>. It is released under the
[ISC licence](https://github.com/jblesener/juju_snmpd/blob/main/LICENSE).
