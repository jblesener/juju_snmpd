# Contributing

Bug reports, ideas and pull requests are welcome. Report problems and suggest
changes in the [issue tracker](https://github.com/jblesener/juju_snmpd/issues).
For security problems, follow [SECURITY.md](SECURITY.md) instead.

## Set up

You need Python 3.10 or newer and [tox](https://tox.wiki):

```shell
git clone https://github.com/jblesener/juju_snmpd.git
cd juju_snmpd
pipx install tox
```

To build and deploy the charm you also need Charmcraft and a Juju machine
controller. On an Ubuntu machine or VM that you can dedicate to this,
[Concierge](https://github.com/canonical/concierge) installs both, along with LXD:

```shell
sudo snap install --classic concierge
sudo concierge prepare -p machine --juju-channel 3.6/stable
```

## Where things are

| Path | Contents |
|---|---|
| `charmcraft.yaml` | Metadata, config options, the relation, and supported bases |
| `src/charm.py` | The charm: handles Juju events and reports the status |
| `src/snmpd.py` | Installs, configures and controls `snmpd` |
| `pyproject.toml`, `uv.lock` | Python dependencies and their exact versions, and tool settings |
| `templates/snmpd.conf` | Template for the daemon's configuration file |
| `tests/` | Unit tests, with integration tests in `tests/integration` |
| `charmcraft-test.yaml`, `spread/` | Lets `charmcraft test` run the integration tests |
| `.github/` | CI workflows, and the script that publishes the charm |

## Check your change

```shell
tox -e format   # Format the code and fix simple problems
tox -e lint     # Check style, spelling and types
tox -e unit     # Run the unit tests
```

The integration tests deploy the packed charm to a temporary Juju model, query it
over SNMP, change its configuration and remove it:

```shell
charmcraft test --platform noble-amd64
```

This packs the charm and runs the tests in a new LXD virtual machine with its own
Juju controller, which needs 12 GB of memory and support for virtualisation. CI uses
the same command, but runs the tests directly on its temporary machine.

To use the Juju controller that you already have, which is faster, run:

```shell
charmcraft pack --platform noble-amd64
tox -e integration
```

If there is more than one `.charm` file in the directory, choose one by setting
`CHARM_PATH`.

## Change dependencies

The charm and the tools above use the exact versions in `uv.lock`. After changing a
dependency in `pyproject.toml`, update the lock file with
[uv](https://docs.astral.sh/uv/), and commit both files:

```shell
uv lock
```

Dependabot opens a pull request each week if there are newer versions.

## Open a pull request

1. Create a branch from `main`.
2. Make your change, with tests for any change in behaviour.
3. Update `README.md` if you add or change a config option or a limitation.
4. Open a pull request that says what changes and why.

CI runs the lint, unit and integration tests on every pull request, the last of
these on each supported base. All of them should pass before the change is merged.
Contributions are accepted under the [ISC licence](LICENSE).

## Releasing (maintainers)

Every push to `main` runs the tests again and then publishes the charm to
`latest/edge`. Each base is a separate revision. If one base fails to publish,
re-run only its failed job.

### Release to other channels

Find the revisions that are in `latest/edge`:

```shell
charmcraft status snmp-daemon
```

Then release the revision for each base. For example, if they are 23, 24 and 25:

```shell
charmcraft release snmp-daemon --revision=23 --channel=latest/stable
charmcraft release snmp-daemon --revision=24 --channel=latest/stable
charmcraft release snmp-daemon --revision=25 --channel=latest/stable
```

### Renew the Charmhub token

The release workflow signs in to Charmhub with a token that lasts for a year.
Create a new one with:

```shell
charmcraft login --export=secret.txt --channel=latest/edge --permission=package-manage --permission=package-view --charm=snmp-daemon --ttl 31536000
```

Save the contents of `secret.txt` as the `CHARMCRAFT_AUTH` secret in the
repository's GitHub Actions settings, then delete the file.
