# Scope and limits

## What Dopblood does

- Runs one command with the secrets of one runner token
- Checks that the token belongs to the environment in `DOPBASE_ENV`, if you set it
- Passes every other command to `dopbase`, and offers to install it at a terminal

## What it leaves out

Dopblood doesn't do these itself. With `dopbase` installed, it hands over the ones `dopbase` has. See
[commands.md](commands.md).

- Creating, editing, deleting, importing or exporting secrets
- Login, personal tokens and saved credentials
- A config file or `dopbase.json`
- An offline copy of the secrets. If the Dopbase server is down, the job fails.
- Watching for changes while the command runs. The command gets the secrets as they were at the start.
- `--only`, `--preserve-env`, `--mount` and `--command`, which `dopbase run` has
- A command of its own to install, update or remove Dopbase

## Limits

### Systems

| Limit | What to do |
|---|---|
| No Alpine Linux, so images such as `node:alpine` don't work | Use a Debian or Ubuntu image, or `dopbase` |
| No Windows or Intel Mac | Use `dopbase` |
| Linux needs glibc 2.34 or later: Debian 12, Ubuntu 22.04, RHEL 9 | Use a newer image, or `dopbase` |
| macOS 15 or later | Use `dopbase` |

### Network

| Limit | What to do |
|---|---|
| TLS 1.3 only. A server behind a proxy that stops at TLS 1.2 doesn't work. | Turn on TLS 1.3, or use `dopbase` |
| `HTTP_PROXY`, `HTTPS_PROXY` and `SSL_CERT_FILE` are ignored | Use `dopbase` on a network that needs a proxy |
| A private certificate authority must be in the system's trust store | Add it there. Dopblood has no setting for it. |
| A system without any certificates, as in slim images, can't use HTTPS | Install `ca-certificates` |
| Redirects are refused, so the token stays on one host | Set `DOPBASE_SERVER` to the final address |
| Plain HTTP only works for `localhost`, `127.0.0.1` and `[::1]` | Use HTTPS |
| A fetch ends after 15 seconds. If no DNS server answers it can take longer, because Blood can't interrupt the system's lookup. We measured 28 seconds with three dead servers. | |

### Secrets and commands

| Limit | Detail |
|---|---|
| 1,000 secrets and 4 MiB per environment | A larger response is refused |
| 128 KB for one secret on Linux | The system's limit for one variable |
| Some names are never set from a secret | `PATH`, `HOME`, `PS1`, `PS2`, names starting with `DOPBASE_`, `XDG_` or `LC_`, and names that make a program load code, such as `LD_PRELOAD` and `NODE_OPTIONS`. Dopblood lists the ones it skipped. |
| A NUL byte in a value, or `=` or NUL in a name, stops the run | A variable can't hold them |
| File secrets arrive as plain variables, and binary files as base64 | For files on disk, use `dopbase run --mount` |
| Arguments must be valid UTF-8 | Blood can't pass other bytes on unchanged |

## What protects you

- A runner token can only read its own environment. The Dopbase server enforces this, so it holds
  even if Dopblood has a bug.
- HTTPS uses [AWS-LC](https://github.com/aws/aws-lc), a maintained C library. Blood's own TLS code is
  unaudited, and Dopblood doesn't use it.
- The token only goes to the server you set. Dopblood doesn't follow redirects, and only a local
  server can use plain HTTP.
- The command doesn't receive the token, and no message from Dopblood shows a token or a secret value.
- `run` writes nothing to disk.
- Dopblood installs Dopbase only after someone answers yes at a terminal.

## What it can't protect against

- Anyone who gets the runner token can read that environment's secrets until the token expires or is
  revoked. Use one token per environment and give it an expiry.
- The command can read and print the secrets it receives. So can an AI agent that runs code in it.
- With `dopbase` installed and a login that can write, `dopblood secret set` changes secrets, because
  `dopbase` does the work. In CI, use a runner token.
- Blood is early pre-alpha, and its ownership checker still accepts some unsafe programs. A memory bug
  in Dopblood is more likely than in a tool written in a mature language.

Dopblood is an experiment. For production, use `dopbase` or one of the SDKs.
