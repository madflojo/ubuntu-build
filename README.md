# Ubuntu container for building things.

This project is a simple Dockerfile that installs the latest version of Ubuntu along with the basics required to build software.

This container includes packages like:

- build-essential - Meta package including make, gcc, & g++
- curl - Command line tool for interacting with the web
- python3-pip - For installing Python packages as needed

The objective of this container is to act as a build container for CI environments. For example, if you are using GitHub Actions and wish to install software that requires gcc, you can use this container as the build container the GitHub Action executes within.

To use this container, reference below:

```
$ docker run madflojo/ubuntu-build
```

## Image tags and releases

Images are built for `linux/amd64` and `linux/arm64` and published to both
`docker.io/madflojo/ubuntu-build` and `ghcr.io/madflojo/ubuntu-build`.

- Pull requests build and validate the image without logging in or publishing.
- Pushes to `main` publish `unstable`. Delayed builds cannot replace a newer
  main commit's image.
- Supported version tags publish their exact version. Only the highest stable
  version also updates `latest`; older versions and prereleases cannot replace it.
  Tags are limited to 128 characters in total, including the `v` prefix.
  New tags use `vMAJOR.MINOR.PATCH` without leading zeroes, optionally followed
  by a `-suffix` whose first character is alphanumeric and remaining characters
  are alphanumeric, dots, or hyphens (for example, `v24.4.2-alpha.1`). Build
  metadata (`+...`) and suffixes beginning with a hyphen, such as
  `v24.4.2--alpha`, are not supported. The workflow's `v*` trigger is only an
  event filter; the tag planner rejects unsupported formats before publication.

Release Please opens a release proposal from Conventional Commits on `main`.
Use `fix:` for a patch, `feat:` for a minor release, and `!` or
`BREAKING CHANGE:` for a major release. Review and merge the proposal to create
its GitHub release and publish that release's exact commit to both registries.
The release workflow calls image publishing directly because tags created with
`GITHUB_TOKEN` do not trigger a second tag-push workflow.

Image versions use SemVer independently of the Ubuntu base version. Existing
`v22.04` and `v24.04` tags remain unchanged; the manifest starts at `24.4.0`
(the normalized `v24.04` baseline). New releases use tags such as `v24.4.1`.
The bootstrap commit excludes changes already included in the existing image.
Release Please maintains `version.txt`, `CHANGELOG.md`, and the manifest.

The workflows use `GITHUB_TOKEN` and the existing `DOCKERHUB_USERNAME` and
`DOCKERHUB_TOKEN` secrets. Repository Actions permissions must allow GitHub
Actions to create pull requests. Publications share a concurrency queue so
older in-flight releases cannot overwrite a newer `latest` image.

### Validation and recovery

Run `make tests` for the tag selection and source-verification tests.

Release Please's `GITHUB_TOKEN`-created proposals do not automatically trigger
PR workflows. Before merging one, validate its exact head from the Actions UI:
run the **Docker** workflow on `main`, set `image_sha` to the proposal's full
commit SHA, leave `release_tag` empty, and keep `validate_only` enabled. This
runs the same two-platform build without registry credentials or publication.

Registry publication is not atomic. If a release publishes to only one registry,
preserve that image: do not rerun the build or overwrite the successful version
tag. The same Git commit can produce different contents when the Ubuntu base
image or apt packages change.

Before inspecting or copying images, coordinate a quiet publishing window.
Stop new release merges, `main`/tag pushes, and manual publication dispatches.
Let every active and queued Docker publication finish, confirm the publication
queue is empty, and keep all publishers (including any external tools) quiet
until the copy and final verification are complete. Do not cancel an upload
in flight. The manual copy does not join the Actions concurrency queue.

Confirm the original failed run's release tag and exact source commit SHA.
In that run's **Build image and publish only authorized events** step log, find
the completed `exporting manifest list sha256:<64 hex characters> ... done`
line for the final multi-platform image index. BuildKit logs this index digest
before pushing to the registries, so it remains available in the failed run's
log even when a later registry push fails. Use this **index digest**, not an
individual platform manifest, image config digest, or a later build's digest.
If the original log is missing, truncated, ambiguous, or lacks that completed
index export, stop recovery; do not invent the expected digest from a registry's
current mutable tag or rebuild it.

Before copying, inspect the version tag in both registries. The successful
registry must still resolve to the recorded index digest. Proceed only if the
destination version tag is confirmed absent or already has that same digest.
Stop on a different digest or an indeterminate authentication/network result;
an inspection error does not prove that a tag is absent.
With [Skopeo](https://github.com/podman-container-tools/skopeo/blob/main/docs/skopeo-copy.1.md)
installed and authenticated to the relevant registries, copy all platforms by
that digest into the failed registry. For example, if GHCR succeeded and Docker
Hub failed, replace the example tag and digest below with the recorded values:

```sh
RELEASE_TAG=v24.4.1
SOURCE_DIGEST=sha256:REPLACE_WITH_RECORDED_INDEX_DIGEST
skopeo copy --all --preserve-digests \
  "docker://ghcr.io/madflojo/ubuntu-build@${SOURCE_DIGEST}" \
  "docker://docker.io/madflojo/ubuntu-build:${RELEASE_TAG}"
```

Reverse the registry references if Docker Hub succeeded instead. `--all` copies
both platforms and the index; `--preserve-digests` fails if the destination
cannot retain their digests. Verify the destination version tag resolves to the
recorded index digest. Leave `latest` unchanged during this repair, and do not
create another Git release or tag.

Each registry retains its pre-recovery `latest` value (or its absence). After a
partial push, one may point at the recovered version while the other still
points at an older release. Version-only recovery deliberately avoids rolling
back a newer `latest` while repairing an older version. The next successful
publication of the highest stable Git version to both registries updates both
`latest` aliases; publishing an older version or prerelease does not. Until
then, use the repaired version tag or verified digest for matching images.
