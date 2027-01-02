# Dopblood requirements

What Dopblood 0.1.0 has to do, and why. [testing.md](testing.md) names the test behind each
requirement, [scope.md](scope.md) lists what it leaves out, and [commands.md](commands.md) shows what
runs in Blood and what goes to `dopbase`.

Approved on 1 January 2027 and built since. [Status](#status) lists what is still open.

## The problem

A CI job that only needs secrets for one command downloads the full Dopbase binary. It holds the
server, the admin UI and the whole CLI. For Linux x64, release 0.2.6 is an 8.9 MB download and takes
23.6 MB unpacked.

The SDKs fetch secrets without that binary, but each one works in a single language and some need
code changes.

## Goals

1. Run any command with secrets from Dopbase, using only a server address and a token.
2. Be clearly smaller to download than the `dopbase` binary.
3. Keep Dopblood's own code read-only, with the runner token's limit enforced by the server.
4. Find out how well Blood handles a real network tool, and publish what we learn, including what went
   badly.
5. Make Dopblood and Dopbase work as one tool when both are installed.

## Who it is for

- Developers with a CI job that needs secrets for one command
- Blood users looking for a real project to read or try
- Dopbase users who want a smaller client and accept an experimental one

## How run works

1. Read `DOPBASE_SERVER`, `DOPBASE_TOKEN` and the optional `DOPBASE_ENV`.
2. Find the command on `PATH`.
3. Call `GET /api/v1/runtime/secrets` with the token.
4. Check the response.
5. Build the command's environment and remove `DOPBASE_TOKEN` from it.
6. Replace the Dopblood process with the command.

Because of step 6, signals and the exit code belong to the command itself, and Dopblood isn't left
running beside it.

## Requirements

The server, token and response rules come from the [Node SDK](https://github.com/dophq/node-sdk),
which uses the same endpoint. The rules for starting a command come from `dopbase run`. The number I4
isn't used.

### Commands

| ID | Requirement |
|---|---|
| C1 | `dopblood run -- COMMAND [ARGS]` runs a command with the secrets. |
| C2 | `dopblood --version` and `dopblood --help` work without a server or token. So do their short forms (see D10). |
| C3 | There is no command for installing Dopbase. Using a Dopbase command offers it when it is missing (see D6). |
| C4 | There is no flag for the token, because other users on the machine can see command arguments. |
| C5 | Any other command or option is handed to `dopbase` (see [Handing over to Dopbase](#handing-over-to-dopbase)). |

### Settings

| ID | Requirement |
|---|---|
| S1 | `DOPBASE_SERVER` takes a bare host, which means HTTPS, or a URL with an optional base path. |
| S2 | A local server works over plain HTTP: `http://localhost:8840`, `http://127.0.0.1:8840` or `http://[::1]:8840`. Without `http://`, as in `localhost:8840`, a local address also means HTTP. `localhost` is always this machine and is never looked up. |
| S3 | A server value with credentials, a query string or a fragment is refused. |
| S4 | `DOPBASE_TOKEN` must be a runner token: `dbs_` followed by 43 characters. A personal token goes to `dopbase` (see D2). |
| S5 | `DOPBASE_ENV` is optional. When set, it goes to the server as `reference`, and the server refuses if the token belongs to another environment. |
| S6 | `DOPBASE_URL` and `DOPBASE_HOST` are never used as the server. If `DOPBASE_SERVER` is missing and one of them is set, the error says so. |
| S7 | Plain HTTP to any other address is refused, including one on the local network. |

### Fetching

| ID | Requirement |
|---|---|
| F1 | The whole fetch takes at most 15 seconds, and connecting at most 5. Known exception: Blood can't interrupt the system's DNS lookup, so with three DNS servers that don't answer it took 28 seconds. |
| F2 | After a refused or dropped connection or a 5xx answer, it retries once after 500 ms. It never retries after a timeout, because each full read writes an audit record. |
| F3 | Redirects are refused, so the token never goes to another host. |
| F4 | A response over 4 MiB or 1,000 entries is refused. |
| F5 | An entry is refused if its key is empty, appears twice, or contains `=` or NUL, or if its value contains NUL. |
| F6 | The `User-Agent` is `dopblood/VERSION`. |
| F7 | The server's certificate is checked against the system's trust store. There is no option to skip the check. |

### Running the command

| ID | Requirement |
|---|---|
| R1 | If anything fails before this point, the command does not start. |
| R2 | A secret replaces a variable of the same name that is already set, as in `dopbase run`. |
| R3 | `PATH`, `HOME`, `PS1`, `PS2` and names starting with `DOPBASE_`, `XDG_` or `LC_` are never set from a secret. |
| R4 | Names that make a program load code, such as `LD_PRELOAD` and `NODE_OPTIONS`, are skipped. Use the full list from `dopbase run`, including names starting with `GIT_CONFIG_`. The Node SDK's list is shorter. |
| R5 | Skipped names are listed on standard error, without values. |
| R6 | The command never receives `DOPBASE_TOKEN`. |
| R7 | File secrets arrive as plain variables, as they do in `dopbase run` without `--mount`. |
| R8 | A command without a path is looked up on the `PATH` Dopblood was started with. If it's missing or can't be executed, the error names it. |

### Installing Dopbase

| ID | Requirement |
|---|---|
| I1 | After a yes, Dopblood runs the official installer from `https://dopbase.com/install.sh`, on macOS and Linux. Dopblood has no download or unpacking code of its own. |
| I2 | Before it runs anything, it shows the command and asks `Continue? [y/N]`. Only `y` or `yes` continues. |
| I3 | Without a terminal, as in CI, it refuses and prints the installer command to use instead. There is no flag to skip the question. |
| I5 | The installer never receives `DOPBASE_TOKEN`. |
| I6 | If the script can't be downloaded, the install fails with exit code 1. A plain `curl ... \| sh` can report success in that case. |
| I7 | The question says that the installer reports the version, system and result to Dopbase, and that `DO_NOT_TRACK=1` turns it off. Dopblood passes that variable on. |

The installer checks the download against the release's checksum and puts `dopbase` in `~/.local/bin`. If that folder isn't on `PATH`, it prints the line to add.

### Handing over to Dopbase

| ID | Requirement |
|---|---|
| D1 | A command or option that Dopblood doesn't have is handed to `dopbase` with the same arguments. `dopblood env list` runs `dopbase env list`. |
| D2 | `run` is handed over when it needs something Dopblood doesn't have: an option such as `--only` or `--mount`, an environment named as an argument, a personal token (`dpp_`), or a saved login or server because `DOPBASE_TOKEN` or `DOPBASE_SERVER` isn't set. |
| D3 | `run` is never handed over after Dopblood has tried to fetch. If the server is down or refuses the token, Dopblood reports that and stops. |
| D4 | Dopblood replaces itself with `dopbase`, so the input, output and exit code are the same as calling `dopbase` directly. It prints nothing of its own, so `--json` output stays valid. |
| D5 | `dopbase` gets the same environment, including `DOPBASE_TOKEN`. `DOPBASE_SERVER` is passed as a full URL, because `dopbase` doesn't accept a bare host such as `acme.dopbase.dev`. |
| D6 | If `dopbase` isn't installed and there is a terminal, Dopblood asks the install question (see I2). After a successful install it runs the original command. If `run` only lacks a server or token, it reports the missing setting instead of offering an install. |
| D7 | If `dopbase` isn't installed and there is no terminal, as in CI, Dopblood stops with exit code 2, says what needs `dopbase`, and installs nothing. |
| D8 | `dopbase` is looked up on `PATH`, then in the installer's folder, so it works right after an install. Dopblood never hands over to itself. |
| D9 | A message from Dopblood names the command or option only. It never repeats the other arguments, which could contain a secret. |
| D10 | `--help`, `help` and `--version` on their own are Dopblood's, with the short forms `-h`, `-V` and `-v`. `--help` explains `run`, then shows what `dopbase --help` prints. If `dopbase` isn't installed, it shows a built-in list of its commands. `dopblood env --help` is handed over. |

What happens with `dopblood env list`:

| `dopbase` installed | Terminal | Result |
|---|---|---|
| Yes | Either | Runs `dopbase env list` |
| No | Yes | Offers to install, then runs `dopbase env list` |
| No | No | Stops with exit code 2 and installs nothing |

The offer looks like this:

```text
$ dopblood env list
"env" is a Dopbase command, and Dopbase isn't installed.

This runs the official installer:
  curl -fsSL https://dopbase.com/install.sh | sh

It reports the version, system and result to Dopbase.
Set DO_NOT_TRACK=1 to turn that off.
Continue? [y/N]
```

### Output and errors

| ID | Requirement |
|---|---|
| E1 | During `run`, Dopblood writes only to standard error, so the command's output stays clean. |
| E2 | On success it prints one line: `Dopblood: 12 secrets loaded`. It doesn't name the project or environment, since CI logs are often shared. |
| E3 | No message ever shows a secret value or the token. |
| E4 | Each error says what happened and what to do next. |
| E5 | Exit code 1 means Dopblood failed, 2 means wrong arguments, and 130 means the install question was declined. Once `run` starts a command, the exit code is the command's own. |

Errors that need their own message: missing or invalid settings, host not found, connection refused, certificate not trusted, timeout, token refused (401), wrong kind of token or wrong environment (403), server too old (404), an invalid response, and a system without any trusted certificates, as in slim container images.

## Security

A runner token can only read its own environment. The Dopbase server enforces this, so it holds even
if Dopblood has a bug, and also for commands handed to `dopbase`.

- Dopblood's own code never changes a secret.
- HTTPS uses AWS-LC, a maintained C library. Blood's own TLS is unaudited, and Dopblood doesn't use it.
- `run` writes nothing to disk.
- Dopblood installs Dopbase only after a person says yes at a terminal.

[scope.md](scope.md#what-it-cant-protect-against) lists what this does not protect against.

## Platforms

| Platform | 0.1.0 | Reason |
|---|---|---|
| Linux x64 (glibc 2.34 or later) | Yes | Most CI jobs run here |
| Linux arm64 (glibc 2.34 or later) | Yes | Supported by Blood and by its AWS-LC package |
| macOS 15 or later on Apple Silicon | Yes | Local use and development |
| Alpine Linux (musl) | No | Blood can build for it, but its AWS-LC package has no build for it |
| Intel Mac | No | Blood can only cross-compile for it, with no CI |
| Windows | No | Experimental in Blood |

Linux x64 is built with `BLOOD_CPU=generic`, so it also runs on older CI machines.

A release archive may be at most 3 MB, about a third of Dopbase's. `scripts/package.sh` fails above
that. The 0.1.0 archives are 1.6 to 1.8 MB.

## Decisions

| Question | Decision |
|---|---|
| Is there an offline cache? | No. If the Dopbase server is down, the job fails. |
| Does a secret win over a variable that is already set? | Yes, as in `dopbase run`. The Node SDK does the opposite. |
| Can 0.1.0 ship without Alpine? | Yes, with a clear note. Many CI images use Alpine, so this is the largest gap. |
| Is there a setting for a private certificate authority? | No. It has to be in the system's trust store. |
| Does Dopblood replace `dop`, the small Rust runner postponed until after 1.0? | No, they are separate. |
| Why Blood and not Rust? | To try the language. Our Rust prototype from November was about 1.5 MB unpacked. |

## Risks

| Risk | What we do |
|---|---|
| A Blood release breaks the build | The Blood version is pinned and upgraded on purpose |
| A compiler bug corrupts memory or leaks data | Label it experimental, keep it read-only, and keep the code small |
| People use it in production anyway | The warning is at the top of the README and in `--help` |
| People read "read-only" as covering handed-over commands | The README explains the hand-over next to the read-only claim |
| The installer's address or behavior changes | Dopblood only starts the script, so a fix on dopbase.com reaches every version |

## Status

| What | State |
|---|---|
| Every requirement has a test or a check by hand | Done, listed in [testing.md](testing.md) |
| No output or error message shows a secret value or the token | Done, checked in the end-to-end tests |
| Works with a real Dopbase server | Done with Dopbase 0.2.6 in Docker, on macOS, Linux arm64 and Linux x64 |
| Archive of 3 MB or less | Done |
| Comparison with other tools | Done, in [comparison.md](comparison.md) |
| Accepting the install offer on a clean machine | Done on Debian 12. Open on macOS. |
| A GitHub Actions job with secrets from a real server | Done for the binary, in the CI job "Real Dopbase server". The workflow in the README hasn't run yet. |
| The install script with `--client`, from the published release | Open until 0.1.0 is tagged |
| The release workflow and the download links | Open until 0.1.0 is tagged |
