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
- Version tags publish their exact version. Only the highest stable version
  also updates `latest`; older versions and prereleases cannot replace it.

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
rerun the **Docker** workflow on `main` with that existing `release_tag`, its
exact full commit SHA as `image_sha`, and `validate_only` disabled. The workflow
verifies that tag and SHA agree, retries both registries, and recomputes whether
`latest` applies. Do not create another release just to retry an image push.
