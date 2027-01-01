<p align="center">
  <a href="https://dopbase.com">
    <img src="./.github/assets/banner.png" alt="Dopblood, written in Blood. Official secrets manager client for Dopbase, experimental." width="100%" />
  </a>
</p>

<p align="center">
  <b>Dopblood</b>: an experimental client for <a href="https://github.com/dophq/dopbase">Dopbase</a>, written in Blood<br/>Runs any command with your Dopbase secrets, in a download under 2 MB.
</p>

<p align="center">
  <a href="https://github.com/dophq/dopblood/releases/latest"><img src="https://img.shields.io/github/v/release/dophq/dopblood?style=flat-square&label=release&color=863BFF" alt="Latest release" /></a>
  <a href="https://github.com/dophq/dopblood/actions/workflows/ci.yml"><img src="https://img.shields.io/github/actions/workflow/status/dophq/dopblood/ci.yml?branch=main&style=flat-square&label=CI" alt="CI status" /></a>
  <a href="./LICENSE"><img src="https://img.shields.io/github/license/dophq/dopblood?style=flat-square&color=863BFF" alt="Apache 2.0 license" /></a>
  <a href="https://github.com/anomalyco/blood"><img src="https://img.shields.io/badge/written%20in-Blood-DC1F3A?style=flat-square" alt="Written in Blood" /></a>
  <a href="./docs/scope.md#systems"><img src="https://img.shields.io/badge/platform-macOS%20%7C%20Linux-863BFF?style=flat-square" alt="Supported platforms: macOS and Linux" /></a>
  <a href="https://dopbase.com"><img src="https://img.shields.io/badge/website-dopbase.com-863BFF?style=flat-square" alt="Dopbase website" /></a>
</p>

> [!IMPORTANT]
> Dopblood is an experiment in [Blood](https://github.com/anomalyco/blood), a language that is still
> early pre-alpha. For production, use [Dopbase](https://github.com/dophq/dopbase) or one of its SDKs.

## Quick start

1. Install it on macOS or Linux:

   ```sh
   curl -fsSL https://dopbase.com/install.sh | sh -s -- --client
   ```

   The `--client` option isn't on dopbase.com yet. Until it is, download Dopblood from the
   [releases](https://github.com/dophq/dopblood/releases) page.

2. Set your server and a runner token. `dopbase token create acme/production` creates one.

   ```sh
   export DOPBASE_SERVER=acme.dopbase.dev
   export DOPBASE_TOKEN=dbs_...
   ```

3. Run your command:

   ```sh
   dopblood run -- npm start
   ```

It needs macOS 15 on Apple Silicon, or Linux with glibc 2.34 (Debian 12, Ubuntu 22.04) or later.
Alpine, Windows and Intel Macs aren't supported. See [install options](docs/commands.md#install-options)
and [all settings](docs/commands.md#settings).

## GitHub Actions

Add `DOPBASE_TOKEN` to the repository's secrets, then:

```yaml
steps:
  - uses: actions/checkout@v7
  - name: Install Dopblood
    run: |
      curl -fsSL https://dopbase.com/install.sh | sh -s -- --client
      echo "$HOME/.local/bin" >> "$GITHUB_PATH"
  - name: Deploy
    run: dopblood run -- npm run deploy
    env:
      DOPBASE_SERVER: acme.dopbase.dev
      DOPBASE_TOKEN: ${{ secrets.DOPBASE_TOKEN }}
```

GitHub hides the token in the log, but not the secrets Dopblood fetches, so make sure your command
doesn't print them.

## Blood or dopbase

| You run | Runs in |
|---|---|
| `dopblood run -- COMMAND` with a runner token | Blood |
| `dopblood --help` and `--version` | Blood |
| Everything else, such as `dopblood server start` | `dopbase`, with the same arguments |

If `dopbase` isn't installed, Dopblood asks before installing it. In CI it installs nothing and stops.
[commands.md](docs/commands.md) lists every case, and the parts that aren't Blood.

## Performance

Time to fetch 50 secrets and start a command, from a local test server on Linux arm64:

| Tool | Download, Linux x64 | Time added | Peak memory |
|---|---|---|---|
| **Dopblood 0.1.0** | **1.8 MB** | **3.7 ms** | **5.6 MB** |
| envconsul 0.14.1 (Vault) | 5.4 MB | 7.7 ms | 19 MB |
| dopbase 0.2.6 | 8.9 MB | 11.5 ms | 8.4 MB |
| Infisical 0.46.5 | 41.6 MB | 19.1 ms | 72 MB |
| Doppler 3.77.1 | 5.0 MB | 53.5 ms, or 7.8 ms without its offline copy | 19 MB |

Dopblood is quick because it does less. [comparison.md](docs/comparison.md) has the method, Vault
Agent and 1Password, and what the other tools do that Dopblood doesn't.

## Security

- A runner token can only read its own environment, and the Dopbase server enforces that.
- The token goes only to your server, over TLS 1.3, or plain HTTP for `localhost`. Your command doesn't
  receive it.
- `run` writes nothing to disk, and Dopblood never prints a secret value.
- Your command can read and print the secrets it gets, and so can an AI agent running in it.
- Commands handed to `dopbase` can change secrets if your login allows it.

There is no offline copy, so a job fails while the server is down. Read
[scope and limits](docs/scope.md) before you rely on it. Report a vulnerability through
[Dopbase's private form](https://github.com/dophq/dopbase/security/advisories/new).

## Development

`make check` runs the linter, unit tests and end-to-end tests. [testing.md](docs/testing.md) covers
the setup, and [requirements.md](docs/requirements.md) explains what Dopblood has to do and why. For
bugs, open an [issue](https://github.com/dophq/dopblood/issues) without tokens or secret values.

## License

[Apache 2.0](LICENSE). The binary also contains AWS-LC and parts of Blood, under the licenses in
[licenses/](licenses).
