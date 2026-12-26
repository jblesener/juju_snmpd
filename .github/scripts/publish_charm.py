#!/usr/bin/env python3
"""Upload a packed charm to Charmhub and release it, tolerating temporary failures.

Charmhub sometimes drops the connection during an upload. Charmcraft doesn't retry that
request, and it can't tell whether the revision was created. This script retries temporary
errors, and before uploading again it checks whether the revision already exists.

Only run one instance at a time for a charm. Otherwise, a revision created by another
upload could be mistaken for this one.
"""

import argparse
import json
import re
import subprocess
import sys
import time
from typing import Any, Callable, List, Optional, Set

ATTEMPTS = 5
FIRST_DELAY = 5  # Seconds. Doubles after every failed attempt.
POLL_ATTEMPTS = 20
POLL_DELAY = 6  # Seconds.

TEMPORARY_ERROR = re.compile(
    r"connection (aborted|refused|reset|broken)"
    r"|remote ?(end closed|disconnected)"
    r"|timed? ?out|timeout"
    r"|maximum retries exceeded|max retries exceeded"
    r"|temporary failure in name resolution"
    r"|\[(429|500|502|503|504)\]",
    re.IGNORECASE,
)


class PublishError(Exception):
    """Publishing failed, and trying again won't help."""


class TemporaryError(Exception):
    """A command failed in a way that is worth retrying."""


def log(message: str) -> None:
    """Print a progress message straight away, so that it's in order in the CI log."""
    print(message, flush=True)


def run(*command: str) -> str:
    """Run a command and return its stdout, classifying any failure."""
    log("$ " + " ".join(command))
    result = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    if result.returncode == 0:
        return result.stdout
    output = f"{result.stdout}\n{result.stderr}".strip()
    log(output)
    if TEMPORARY_ERROR.search(output):
        raise TemporaryError(output)
    raise PublishError(f"{' '.join(command[:2])} failed with exit code {result.returncode}")


def retry(action: Callable[[], Any], description: str) -> Any:
    """Call the action until it succeeds, fails permanently, or runs out of attempts."""
    delay = FIRST_DELAY
    for attempt in range(1, ATTEMPTS + 1):
        try:
            return action()
        except TemporaryError:
            if attempt == ATTEMPTS:
                break
            log(f"Could not {description} (attempt {attempt} of {ATTEMPTS}), waiting {delay}s")
            time.sleep(delay)
            delay *= 2
    raise PublishError(f"Could not {description} after {ATTEMPTS} attempts")


def list_revisions(name: str) -> List[dict]:
    """Return every revision of the charm, including unreleased ones."""
    return retry(
        lambda: json.loads(run("charmcraft", "revisions", name, "--format", "json")),
        "list the revisions",
    )


def find_new_revision(name: str, known: Set[int]) -> Optional[int]:
    """Return the revision created since the known ones were listed, if there is one."""
    new = sorted(r["revision"] for r in list_revisions(name) if r["revision"] not in known)
    if len(new) > 1:
        raise PublishError(f"Expected at most one new revision, found {new}. Release it by hand.")
    return new[0] if new else None


def wait_until_approved(name: str, revision: int) -> None:
    """Wait for Charmhub to finish reviewing a revision."""
    for _ in range(POLL_ATTEMPTS):
        status = next(r["status"] for r in list_revisions(name) if r["revision"] == revision)
        if status in ("approved", "released"):
            return
        if status == "rejected":
            raise PublishError(f"Charmhub rejected revision {revision}")
        time.sleep(POLL_DELAY)
    raise PublishError(f"Charmhub did not approve revision {revision} in time")


def upload(name: str, charm: str) -> int:
    """Upload the charm and return its revision, without creating duplicates."""
    known = {r["revision"] for r in list_revisions(name)}
    first_attempt = True

    def attempt() -> int:
        nonlocal first_attempt
        if not first_attempt:
            revision = find_new_revision(name, known)
            if revision is not None:
                log(f"The failed upload did create revision {revision}, using that")
                wait_until_approved(name, revision)
                return revision
        first_attempt = False
        output = run("charmcraft", "upload", charm, "--name", name, "--format", "json")
        return json.loads(output)["revision"]

    return retry(attempt, f"upload {charm}")


def released_revision(name: str, channel: str, base: str, arch: str) -> Optional[int]:
    """Return the revision that a channel serves for a base, such as 24.04."""
    output = retry(
        lambda: run("charmcraft", "status", name, "--format", "json"), "get the channel status"
    )
    for track in json.loads(output) or []:
        for mapping in track["mappings"]:
            mapped = mapping["base"]
            if not mapped or (mapped["channel"], mapped["architecture"]) != (base, arch):
                continue
            for release in mapping["releases"]:
                if release["channel"] == channel:
                    return release["revision"]
    return None


def verify(name: str, channel: str, base: str, arch: str, revision: int) -> None:
    """Check that the channel really serves the revision."""
    actual = None
    for _ in range(POLL_ATTEMPTS):
        actual = released_revision(name, channel, base, arch)
        if actual == revision:
            return
        time.sleep(POLL_DELAY)
    raise PublishError(f"{channel} serves revision {actual} for {base}, expected {revision}")


def publish(name: str, charm: str, channel: str, base: str, arch: str) -> int:
    """Upload, release and verify a charm, and return its revision."""
    revision = upload(name, charm)
    log(f"Uploaded {charm} as revision {revision}")
    # Releasing the same revision to the same channel twice is harmless.
    retry(
        lambda: run(
            "charmcraft", "release", name, f"--revision={revision}", f"--channel={channel}"
        ),
        f"release revision {revision}",
    )
    verify(name, channel, base, arch, revision)
    log(f"{channel} serves revision {revision} for {base} ({arch})")
    return revision


def tag(revision: int, channel: str, commit: str) -> None:
    """Create a GitHub release for the revision.

    The charm is already public at this point, so a failure is only a warning. Failing the job
    would invite a re-run, which would publish the charm again.
    """
    name = f"rev{revision}"

    def create() -> None:
        try:
            run("gh", "release", "view", name)
            return  # Created by an earlier attempt that seemed to fail.
        except PublishError:
            pass
        run(
            *("gh", "release", "create", name, "--target", commit, "--generate-notes"),
            *("--title", f"Revision {revision}", "--notes", f"Released to '{channel}'"),
        )

    try:
        retry(create, f"create the GitHub release {name}")
    except PublishError as error:
        log(f"::warning::Revision {revision} is published, but not tagged: {error}")


def main() -> int:
    """Run the command line interface."""
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("charm", help="path of the .charm file")
    parser.add_argument("--name", required=True, help="name of the charm on Charmhub")
    parser.add_argument("--channel", required=True, help="for example latest/edge")
    parser.add_argument("--base", required=True, help="for example 24.04")
    parser.add_argument("--arch", default="amd64")
    parser.add_argument("--tag-commit", help="create a GitHub release for this commit")
    args = parser.parse_args()
    try:
        revision = publish(args.name, args.charm, args.channel, args.base, args.arch)
    except PublishError as error:
        log(f"::error::{error}")
        return 1
    if args.tag_commit:
        tag(revision, args.channel, args.tag_commit)
    return 0


if __name__ == "__main__":
    sys.exit(main())
