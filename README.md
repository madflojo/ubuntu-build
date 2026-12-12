# Ubuntu build container

An Ubuntu-based build environment for compiling software and running CI jobs.
It includes:

- `build-essential` (Make, GCC, G++, and related tools)
- curl, Git, jq, and Python 3 with pip
- Docker tooling and the Docker Compose plugin

## Run a build

Mount your project and run its build command. For a project with a Makefile:

```sh
docker run --rm --user "$(id -u):$(id -g)" -e HOME=/tmp \
  -v "$PWD:/workspace" -w /workspace \
  madflojo/ubuntu-build:latest make
```

The command uses your host UID and GID so build output is owned by you, and
provides a writable home directory inside the temporary container.

Images target `linux/amd64` and `linux/arm64`. You can pull from either registry:

- `docker.io/madflojo/ubuntu-build`
- `ghcr.io/madflojo/ubuntu-build`

For example, replace the image in the command above with
`ghcr.io/madflojo/ubuntu-build:latest` to use GitHub Container Registry.

## Choose an image tag

- `latest` tracks the highest stable release. Older releases and prereleases
  do not replace it.
- Version tags, such as `v24.4.1`, select a particular release.
- `unstable` tracks builds from `main` for testing unreleased changes.

Release versions are independent of the Ubuntu base version. New releases use
`vMAJOR.MINOR.PATCH`; legacy tags such as `v22.04` and `v24.04` keep their names.
Pin an image digest when you need the same image contents each time. Tags can
change; pinning the image does not fix your other build inputs.

## Contributing

For local checks, release automation, publishing requirements, and recovery
procedures, see the [contributor guide](CONTRIBUTING.md).
