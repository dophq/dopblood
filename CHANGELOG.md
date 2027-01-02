# Changelog

All notable changes to Dopblood are documented in this file.

## 0.1.1 - 2027-01-02

A security fix for Dopblood, the small client that runs a command with your
[Dopbase](https://dopbase.com) secrets. Update if your `DOPBASE_SERVER` is a
`localhost` address. Nothing else has changed.

### Security

- `localhost` is always this machine. A changed hosts file or a DNS search
  domain could point it at another one, which then got the token unencrypted.

## 0.1.0 - 2027-01-01

First version. Dopblood is an experimental client for
[Dopbase](https://dopbase.com), written in Blood. It runs a command with the
secrets of a runner token.

### Added

- `dopblood run -- COMMAND` fetches the secrets and replaces itself with the
  command, so signals and the exit code are the command's own.
- Every other command runs in `dopbase`: `dopblood server start` runs
  `dopbase server start`. If `dopbase` isn't installed, Dopblood asks before it
  runs the official installer.
- `dopblood --help` also shows the commands of the installed `dopbase`.
- Builds for Linux x64, Linux arm64 and macOS on Apple Silicon.
- `curl -fsSL https://dopbase.com/install.sh | sh -s -- --client` installs
  Dopblood.
