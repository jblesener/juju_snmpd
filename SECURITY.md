# Security policy

## Supported versions

Security fixes are made for the newest revisions of the charm, on every Ubuntu
base it is currently built for. They are published to `latest/edge` first and
then released to `latest/stable`. Older revisions don't get fixes, so refresh to
the newest one:

```shell
juju refresh snmp-daemon
```

## Reporting a vulnerability

Please don't open a public issue for a security problem. Instead,
[report it privately on GitHub](https://github.com/jblesener/juju_snmpd/security/advisories/new).
If you can't use GitHub, email John Blesener at <jblesener@reactivelabs.com>.
Include:

- the charm revision and Ubuntu base (both are shown by `juju status`)
- the charm's configuration, with community strings and passwords removed
- how to reproduce the problem, and what an attacker could do with it

Once a fix is released, the problem is described publicly and you are credited,
unless you prefer not to be.

## Problems in snmpd itself

The charm installs `snmpd` from the Ubuntu archive. Report vulnerabilities in the
daemon to [Ubuntu](https://ubuntu.com/security/disclosure-policy) or to
[Net-SNMP](https://github.com/net-snmp/net-snmp/security/policy).
