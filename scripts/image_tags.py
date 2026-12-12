#!/usr/bin/env python3
"""Select image references and bind release publication to its exact Git commit."""

import json
import os
from pathlib import Path
import re
import subprocess

SEMVER = re.compile(r"v(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)(-[0-9A-Za-z][0-9A-Za-z.-]*)?")
LEGACY = re.compile(r"v([0-9]+)\.([0-9]{2})")
SHA = re.compile(r"[0-9a-f]{40}")


def version(tag):
    if len(tag) > 128:
        raise ValueError("Image version tags must not exceed 128 characters")
    match = SEMVER.fullmatch(tag)
    if match:
        return tuple(int(value) for value in match.groups()[:3]), bool(match[4])
    match = LEGACY.fullmatch(tag)
    if match:
        return (int(match[1]), int(match[2]), 0), False
    raise ValueError("Expected a SemVer tag or a legacy Ubuntu tag such as v24.04")


def plan(*, event, ref, sha, image, tags, release_tag="", image_sha="",
         validate_only=False, main_sha=None):
    if not SHA.fullmatch(sha):
        raise ValueError("Expected the workflow's full commit SHA")
    image = image.lower()
    if not re.fullmatch(r"[a-z0-9][a-z0-9_.-]*/[a-z0-9][a-z0-9_.-]*", image):
        raise ValueError("Expected an owner/repository image name")
    if event == "pull_request":
        if release_tag or image_sha or validate_only:
            raise ValueError("Pull requests cannot request release publication")
        publish, suffixes, selected_tag = False, ["sha-" + sha], ""
    elif event in ("push", "workflow_dispatch"):
        if ref != "refs/heads/main" and not (event == "push" and ref.startswith("refs/tags/")):
            raise ValueError("Only main or version-tag pushes can publish")
        if validate_only:
            if not SHA.fullmatch(image_sha) or release_tag:
                raise ValueError("Validation requires an exact commit and no release tag")
            sha = image_sha
            publish, suffixes, selected_tag = False, ["sha-" + sha], ""
        else:
            if bool(release_tag) != bool(image_sha):
                raise ValueError("Release tag and source SHA must be supplied together")
            if event == "workflow_dispatch" and not release_tag:
                raise ValueError("Recovery requires an existing release tag and exact SHA")
            if release_tag:
                if not SHA.fullmatch(image_sha):
                    raise ValueError("Expected the release's full commit SHA")
                sha, selected_tag = image_sha, release_tag
            elif ref.startswith("refs/tags/"):
                selected_tag = ref.removeprefix("refs/tags/")
            else:
                selected_tag = ""
            publish = True
            if selected_tag:
                current, prerelease = version(selected_tag)
                stable = []
                for tag in tags:
                    try:
                        value, preview = version(tag)
                        if not preview:
                            stable.append(value)
                    except ValueError:
                        continue
                suffixes = [selected_tag]
                if not prerelease and current >= max(stable, default=current):
                    suffixes.append("latest")
            else:
                suffixes = ["unstable"]
                # A delayed main run must not overwrite a newer unstable image.
                publish = main_sha is None or sha == main_sha
    else:
        raise ValueError("Unsupported workflow event")
    return {"sha": sha, "release_tag": selected_tag, "publish": publish,
            "tags": [f"{registry}/{image}:{tag}" for registry in ("ghcr.io", "docker.io")
                     for tag in suffixes]}


def git(*args, directory="."):
    return subprocess.check_output(["git", "-C", str(directory), *args],
                                   text=True, stderr=subprocess.PIPE).strip()


def verify_source(sha, release_tag, directory="."):
    if not SHA.fullmatch(sha):
        raise ValueError("Expected an exact source SHA")
    try:
        if git("rev-parse", "--verify", sha + "^{commit}", directory=directory) != sha:
            raise ValueError("Source SHA does not identify a commit")
        if release_tag:
            version(release_tag)
            actual = git("rev-parse", "--verify", "refs/tags/" + release_tag + "^{commit}",
                         directory=directory)
            if actual != sha:
                raise ValueError("Release tag and source SHA do not match")
    except subprocess.CalledProcessError as error:
        raise ValueError("Source commit or release tag does not exist") from error


def main():
    result = plan(event=os.environ["GITHUB_EVENT_NAME"], ref=os.environ["GITHUB_REF"],
                  sha=os.environ["GITHUB_SHA"], image=os.environ["GITHUB_REPOSITORY"],
                  tags=git("tag", "--list").splitlines(),
                  release_tag=os.environ.get("RELEASE_TAG", ""),
                  image_sha=os.environ.get("IMAGE_SHA", ""),
                  validate_only=os.environ.get("VALIDATE_ONLY", "false") == "true",
                  main_sha=git("rev-parse", "refs/remotes/origin/main"))
    verify_source(result["sha"], result["release_tag"])
    print(json.dumps(result, indent=2))
    if "GITHUB_OUTPUT" in os.environ:
        with Path(os.environ["GITHUB_OUTPUT"]).open("a") as output:
            output.write(f"sha={result['sha']}\npublish={str(result['publish']).lower()}\n")
            output.write("tags<<IMAGE_TAGS\n" + "\n".join(result["tags"]) + "\nIMAGE_TAGS\n")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, subprocess.CalledProcessError) as error:
        raise SystemExit(str(error)) from error
