# Dopblood

Dopblood runs a command with secrets from [Dopbase](https://github.com/dophq/dopbase), using only a
server address and a token.

```sh
export DOPBASE_SERVER=acme.dopbase.dev
export DOPBASE_TOKEN=dbs_...
dopblood run -- npm run deploy
```

Dopblood is an experiment in [Blood](https://github.com/anomalyco/blood), a language that is still
early pre-alpha. Dopbase is the mature product. For production, use `dopbase` or one of its SDKs
([Node](https://github.com/dophq/node-sdk), [Python](https://github.com/dophq/py-sdk),
[Go](https://github.com/dophq/go-sdk), [Rust](https://github.com/dophq/rust-sdk)).

Dopblood's own code only reads secrets. Every command other than `run` goes to the `dopbase` CLI,
which can change secrets if your login allows it.

## Security

What protects you:

- A runner token can only read its own environment. The Dopbase server enforces this, so it holds
  even if Dopblood has a bug.
- HTTPS uses [AWS-LC](https://github.com/aws/aws-lc), a maintained C library. Blood's own TLS code is
  unaudited, and Dopblood doesn't use it.
- The token only goes to the server you set. Dopblood doesn't follow redirects, and only
  `localhost` can use plain HTTP.
- The command doesn't receive the token, and no message from Dopblood shows a token or a secret value.
- `run` writes nothing to disk.
- Dopblood installs Dopbase only after someone answers yes at a terminal.

What it can't protect against:

- Anyone who gets the runner token can read that environment until the token expires or is revoked.
  Use one token per environment and give it an expiry.
- The command can read and print the secrets it receives. So can an AI agent that runs code in it.
- With `dopbase` installed and a login that can write, `dopblood secret set` changes secrets. In CI,
  use a runner token.
- Blood's ownership checker still accepts some unsafe programs, so a memory bug in Dopblood is more
  likely than in a tool written in a mature language.

To report a security problem, use
[Dopbase's private form on GitHub](https://github.com/dophq/dopbase/security/advisories/new).

## Install

```sh
curl -fsSL https://dopbase.com/install.sh | sh -s -- --client
```

The `--client` option isn't on dopbase.com yet. Until it is, download Dopblood from the
[releases](https://github.com/dophq/dopblood/releases) page.

Without `--client`, the same script installs `dopbase`. The client goes to `~/.local/bin/dopblood`
after the script has checked its SHA-256 checksum. These variables change what it does:

| Variable | Effect |
|---|---|
| `DOPBLOOD_VERSION` | Installs this version, such as `0.1.0`. The default is the latest. |
| `DOPBASE_INSTALL_DIR` | Installs into this folder |
| `DO_NOT_TRACK=1` | Doesn't send the install event, which holds the version, system and result |

| System | Needs |
|---|---|
| Linux x64 and arm64 | glibc 2.34: Debian 12, Ubuntu 22.04, RHEL 9 or later |
| macOS on Apple Silicon | macOS 15 or later |

The archives are also on the [releases](https://github.com/dophq/dopblood/releases) page. They are
under 2 MB. The `dopbase` 0.2.6 download for Linux x64 is 8.9 MB, and it includes the server, the
admin UI and the whole CLI.

## Settings

| Variable | Value |
|---|---|
| `DOPBASE_SERVER` | Your Dopbase server. `acme.dopbase.dev` means HTTPS. `localhost:8840` means HTTP. |
| `DOPBASE_TOKEN` | A runner token, which starts with `dbs_`. Create one with `dopbase token create acme/production`. |
| `DOPBASE_ENV` | Optional, such as `acme/production`. Dopblood stops if the token belongs to another environment. |

There is no option for the token, because other users on the machine can see command arguments.

## GitHub Actions

Add `DOPBASE_TOKEN` as a secret in the repository's settings, then:

```yaml
name: Deploy

on:
  push:
    branches: [main]

permissions:
  contents: read

jobs:
  deploy:
    runs-on: ubuntu-24.04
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

Only the last step gets the token. GitHub hides the token in the job's log, but it doesn't know the
secrets Dopblood fetches, so make sure your command doesn't print them.

In a job with a `container`, use an image based on Debian or Ubuntu. Alpine images won't work.

## What runs in Blood and what runs in dopbase

Dopblood replaces itself with `dopbase` for everything it doesn't do itself:

| You run | Runs in |
|---|---|
| `dopblood run -- npm start`, with a server and a runner token set | Blood |
| `dopblood --help` and `dopblood --version` | Blood |
| `dopblood run -- npm start`, with no token set or a personal token | `dopbase run -- npm start`, which can use your saved login |
| `dopblood run acme/dev -- npm start`, or `run` with an option such as `--only` | `dopbase run` with the same arguments |
| `dopblood server start`, `dopblood env list --json` and every other command | `dopbase` with the same arguments |

Two parts of Dopblood aren't Blood: TLS is AWS-LC, which is C, and Dopbase's own shell script does the
install. [docs/commands.md](docs/commands.md) lists every command and part.

If `dopbase` isn't installed, Dopblood asks first, runs the official installer, and then continues
with your command. In CI and other places without a terminal it installs nothing and stops with exit
code 2.

`dopblood --help` lists the commands of the `dopbase` you have installed.

## How run behaves

- A secret replaces a variable of the same name that is already set.
- Some names are never set from a secret: `PATH`, `HOME`, names starting with `DOPBASE_`, and names
  that make a program load code, such as `LD_PRELOAD` and `NODE_OPTIONS`. Dopblood lists the ones it
  skipped.
- If anything fails, the command doesn't start. There is no offline cache, so a job fails while the
  Dopbase server is down.
- A refused or dropped connection or a 5xx answer is tried once more. The whole fetch ends after 15
  seconds. If none of the system's DNS servers answer, it can take longer: we measured 28 seconds with
  three.
- Exit code 1 means Dopblood failed, 2 means wrong arguments or a missing `dopbase`, and 130 means you
  declined the install. Once the command starts, the exit code is its own.

## Scope and limits

Dopblood runs one command with the secrets of one runner token. It has no offline copy of the secrets,
no config file and no login of its own, and it doesn't restart the command when a secret changes.

- No Alpine Linux, Windows or Intel Mac builds.
- TLS 1.3 only. A server behind a proxy that stops at TLS 1.2 won't work.
- `HTTP_PROXY`, `HTTPS_PROXY` and `SSL_CERT_FILE` are ignored.
- A private certificate authority has to be in the system's trust store.
- On Linux, one secret can hold up to 128 KB. That is the system's limit for one variable.
- Arguments must be valid UTF-8.

[docs/scope.md](docs/scope.md) has the full list, with what to do about each limit.

## Performance

Dopblood came first in every size, speed and memory measure. The number in brackets is how many times
Dopblood's result it is.

| Tool | Download, Linux x64 | Time added to a command | Peak memory |
|---|---|---|---|
| **Dopblood 0.1.0** | **1.8 MB** | **3.7 ms** | **5.6 MB** |
| envconsul 0.14.1 (Vault) | 5.4 MB (2.9x) | 7.7 ms (2.1x) | 19 MB (3.4x) |
| Doppler 3.77.1 without its offline copy | 5.0 MB (2.7x) | 7.8 ms (2.1x) | 18 MB (3.3x) |
| dopbase 0.2.6 | 8.9 MB (4.8x) | 11.5 ms (3.1x) | 8.4 MB (1.5x) |
| Infisical 0.46.5 | 41.6 MB (22x) | 19.1 ms (5.2x) | 72 MB (13x) |
| Doppler 3.77.1, default | 5.0 MB (2.7x) | 53.5 ms (14.5x) | 19 MB (3.3x) |
| Vault Agent 2.2.3 | 189.7 MB (103x) | 2,050 ms (557x), of which 2,000 ms is a fixed wait | 162 MB (29x) |
| 1Password 2.44.0 | 16.6 MB (9.0x) | Not measured, needs an account | Not measured |

This is the time to fetch 50 secrets and start `true`, as the median of 200 runs (20 for Vault Agent)
on Linux arm64. Every tool talked to the same local test server, so the vendors' own services and the
internet aren't part of it. Dopblood is quick because it does less. The other tools are more mature
and do much more.

[docs/comparison.md](docs/comparison.md) has the setup, more measurements, and what the other tools do
that Dopblood doesn't.

## Build and test

You need `make`, Python 3, Clang (16 or later, or 18 on Linux arm64) and Blood 0.0.30. If you don't
have Blood yet, this downloads it and adds it to `PATH` for the current shell:

```sh
export PATH="$(scripts/install-blood.sh "$HOME/.cache/dopblood-toolchain"):$PATH"
```

| Command | What it does |
|---|---|
| `make build` | Builds `dist/dopblood` and its release archive |
| `make lint` | Checks the code |
| `make test` | Runs the unit tests |
| `make e2e` | Runs the end-to-end tests |
| `make e2e-real` | Runs the tests against a real Dopbase server. Needs Docker and `dopbase`. |
| `make check` | Runs `lint`, `test` and `e2e` |

The end-to-end commands build the binary first if the code has changed. To run only some tests, add
part of their name: `make e2e T=test_401`.

## Documentation

| Document | What it covers |
|---|---|
| [docs/commands.md](docs/commands.md) | What runs in Blood and what runs in `dopbase` |
| [docs/scope.md](docs/scope.md) | Scope, limits and what to do about them |
| [docs/comparison.md](docs/comparison.md) | Speed, size and features next to other tools |
| [docs/requirements.md](docs/requirements.md) | What Dopblood has to do, and why |
| [docs/testing.md](docs/testing.md) | The test behind each requirement |

## Report a problem

Open an [issue](https://github.com/dophq/dopblood/issues) with the output of `dopblood --version` and
your system. Leave out tokens and secret values.

## License

[Apache 2.0](LICENSE). The binary also contains AWS-LC and parts of Blood, under the licenses in
[licenses/](licenses).
