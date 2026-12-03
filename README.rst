JuJu snmpd Charm
----------------

This charm is used to install/configure the SNMPD daemon.

Usage
~~~~~

How to use this Charm:

.. code::

   juju deploy jblesener/snmp-daemon
   juju add-relation othercharm snmp-daemon

This will deploy the Charm and make it a sub-ordinate to any other charm. This
will make sure that it is deployed alongside the parent charm at all times.

Configuration may be updated using the JuJu charm configuration variables. This
will automatically update the snmpd.conf and restart snmpd as required.

Configuration
~~~~~~~~~~~~~

There are a couple of configuration knobs:

  - sysLocation: Updates the sysLocation configuration variable
  - sysContact: Updates the sysContact configuration variable
  - acls: Multi-line string that contains ACL information such as community
    strings
  - monitor-disks: Enables monitoring of all disks. Defaults to true.
  - disk-threshold: Minimum percentage of free disk space. Defaults to 10, and
    is rendered as ``includeAllDisks 10%`` when disk monitoring is enabled.
    Disabling monitor-disks omits the directive.
  - other: Multi-line string that contains other valid snmpd.conf
    configuration. Allows for great flexibility in building the snmpd.conf as
    required.

Known Limitations and Issues
~~~~~~~~~~~~~~~~~~~~~~~~~~~~

None at this moment.

Contact Information
~~~~~~~~~~~~~~~~~~~

This charm was created by Bert JW Regeer <bertjw@regeer.org> and updated by John Blesener <jblesener@reactivelabs.com>

 - Project: https://github.com/jblesener/juju_snmpd/
 - Issues: https://github.com/jblesener/juju_snmpd/issues

Maintenance information
~~~~~~~~~~~~~~~~~~~~~~~

Authenticate Github Actions to Charmhub
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

Generate a charmcraft token:

.. code::

   charmcraft login --export=secret.txt --channel=latest/edge --permission=package-manage --permission=package-view --charm=snmp-daemon --ttl 31536000

Put the contents of secret.txt in the CHARMHUB_AUTH Github Actions secret.

Release a new version of the charm
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

Note that each base (ubuntu@22.04, ubuntu@24.04) will get released as a separate revision which will have to be released to the channel separately.
For releasing revisions 12 for ubuntu@20.04, 13 for ubuntu@22.04, and 14 for ubuntu@24.04:

.. code::

   charmcraft release snmp-daemon --revision=12 --channel=latest/beta
   charmcraft release snmp-daemon --revision=13 --channel=latest/beta
   charmcraft release snmp-daemon --revision=14 --channel=latest/beta

   charmcraft release snmp-daemon --revision=12 --channel=latest/stable
   charmcraft release snmp-daemon --revision=13 --channel=latest/stable
   charmcraft release snmp-daemon --revision=14 --channel=latest/stable
