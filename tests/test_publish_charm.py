import json
import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).parent.parent / ".github" / "scripts"))

import publish_charm  # noqa: E402

DROPPED = "('Connection aborted.', RemoteDisconnected('Remote end closed connection'))"


class FakeStore:
    """Stands in for the charmcraft and gh commands, with failures to inject.

    Each failure is a tuple of the subcommand, the error output, and whether the command
    still takes effect, as when the connection drops after the store handled the request.
    """

    def __init__(self, *failures, upload_status="approved", release_works=True):
        self.failures = list(failures)
        self.revisions = {17: "released"}
        self.edge = 17
        self.upload_status = upload_status
        self.release_works = release_works
        self.calls = []

    def run(self, command, **_):
        action = command[1]
        self.calls.append(action)
        failure = next((f for f in self.failures if f[0] == action), None)
        if failure:
            self.failures.remove(failure)
            if failure[2]:
                self.apply(action, command)
            return subprocess.CompletedProcess(command, 1, "", failure[1])
        return subprocess.CompletedProcess(command, 0, self.apply(action, command), "")

    def apply(self, action, command):
        if action == "revisions":
            listed = [{"revision": r, "status": s} for r, s in self.revisions.items()]
            # A pending review finishes after it has been seen once.
            self.revisions = {
                r: "approved" if s == "new" else s for r, s in self.revisions.items()
            }
            return json.dumps(listed)
        if action == "upload":
            revision = max(self.revisions) + 1
            self.revisions[revision] = self.upload_status
            return json.dumps({"revision": revision})
        if action == "release" and command[0] == "charmcraft":
            if self.release_works:
                self.edge = int(command[3].split("=")[1])
            return ""
        if action == "status":
            base = {"name": "ubuntu", "channel": "24.04", "architecture": "amd64"}
            other = {"name": "ubuntu", "channel": "22.04", "architecture": "amd64"}
            return json.dumps(
                [
                    {
                        "track": "latest",
                        "mappings": [
                            {
                                "base": other,
                                "releases": [{"channel": "latest/edge", "revision": 99}],
                            },
                            {
                                "base": base,
                                "releases": [
                                    {"channel": "latest/stable", "revision": 14},
                                    {"channel": "latest/edge", "revision": self.edge},
                                ],
                            },
                        ],
                    }
                ]
            )
        return ""


class TestPublishCharm(unittest.TestCase):
    def publish(self, store):
        with (
            patch.object(subprocess, "run", store.run),
            patch("time.sleep") as sleep,
            patch("builtins.print"),
        ):
            self.sleep = sleep
            return publish_charm.publish(
                "snmp-daemon", "noble.charm", "latest/edge", "24.04", "amd64"
            )

    def assert_fails(self, store, message):
        with self.assertRaisesRegex(publish_charm.PublishError, message):
            self.publish(store)

    def test_success_uploads_once(self):
        store = FakeStore()
        self.assertEqual(self.publish(store), 18)
        self.assertEqual(store.edge, 18)
        self.assertEqual(store.calls.count("upload"), 1)
        self.sleep.assert_not_called()

    def test_dropped_upload_is_retried(self):
        store = FakeStore(("upload", DROPPED, False), ("upload", DROPPED, False))
        self.assertEqual(self.publish(store), 18)
        self.assertEqual(store.calls.count("upload"), 3)
        self.assertEqual([c.args[0] for c in self.sleep.call_args_list], [5, 10])

    def test_revision_created_by_failed_upload_is_reused(self):
        store = FakeStore(("upload", DROPPED, True), upload_status="new")
        self.assertEqual(self.publish(store), 18)
        self.assertEqual(store.calls.count("upload"), 1)
        self.assertEqual(store.edge, 18)

    def test_rejected_revision_is_not_released(self):
        store = FakeStore(("upload", DROPPED, True), upload_status="rejected")
        self.assert_fails(store, "rejected revision 18")
        self.assertEqual(store.edge, 17)

    def test_ambiguous_revisions_are_not_released(self):
        store = FakeStore(("upload", DROPPED, True))
        apply = store.apply

        def apply_with_other_upload(action, command):
            if action == "upload":
                apply(action, command)
            return apply(action, command)

        store.apply = apply_with_other_upload
        self.assert_fails(store, "at most one new revision")
        self.assertEqual(store.edge, 17)

    def test_permanent_error_is_not_retried(self):
        store = FakeStore(("upload", "Provided credentials are no longer valid", False))
        self.assert_fails(store, "upload failed")
        self.assertEqual(store.calls.count("upload"), 1)

    def test_gives_up_after_the_limit(self):
        failures = [("upload", DROPPED, False)] * publish_charm.ATTEMPTS
        store = FakeStore(*failures)
        self.assert_fails(store, "after 5 attempts")
        self.assertEqual(store.calls.count("upload"), publish_charm.ATTEMPTS)

    def test_failed_release_does_not_upload_again(self):
        store = FakeStore(("release", "[503] Service Unavailable.", False))
        self.assertEqual(self.publish(store), 18)
        self.assertEqual(store.calls.count("upload"), 1)
        self.assertEqual(store.calls.count("release"), 2)

    def test_channel_without_the_revision_is_an_error(self):
        store = FakeStore(release_works=False)
        self.assert_fails(store, "serves revision 17 for 24.04, expected 18")

    def test_failed_tag_is_only_a_warning(self):
        def fail(command, **_):
            return subprocess.CompletedProcess(command, 1, "", "HTTP 403: Forbidden")

        with patch.object(subprocess, "run", fail), patch("builtins.print") as output:
            publish_charm.tag(18, "latest/edge", "abc123")
        self.assertIn("::warning::", output.call_args.args[0])


if __name__ == "__main__":
    unittest.main()
