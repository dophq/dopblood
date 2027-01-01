# How Dopblood compares

Dopblood next to `dopbase` and the command-line tools of Infisical, Doppler, HashiCorp and 1Password.
Measured on 1 January 2027 with [benchmark/run.py](../benchmark/run.py). The raw numbers are in
[benchmark/results.json](../benchmark/results.json).

## Summary

Dopblood came first in every size, speed and memory measure. 1x is Dopblood's own number, and lower is
better.

| Tool | Download | Unpacked | Time added to a command | Memory | Start time alone |
|---|---|---|---|---|---|
| **Dopblood 0.1.0** | **1x** (1.8 MB) | **1x** (4.3 MB) | **1x** (3.7 ms) | **1x** (5.6 MB) | **1x** (0.3 ms) |
| envconsul 0.14.1 (Vault) | 2.9x | 3.3x | 2.1x | 3.4x | 4.5x |
| Doppler 3.77.1 | 2.7x | 3.0x | 2.1x, or 14.5x with its offline copy | 3.3x | 5.9x |
| dopbase 0.2.6 | 4.8x | 5.5x | 3.1x | 1.5x | 1.7x |
| Infisical 0.46.5 | 22x | 29x | 5.2x | 13x | 34x |
| Vault Agent 2.2.3 | 103x | 131x | 557x, mostly a fixed wait of 2 seconds | 29x | 63x |
| 1Password 2.44.0 | 9.0x | 11x | Not measured | Not measured | 8.8x |

It wins because it does the least. The other tools are more mature and
[do much more](#what-the-other-tools-do-that-dopblood-doesnt). All of them but Vault Agent start a
command within 60 ms, and on a real network, connecting to the server can easily take longer than that.

## Starting a command with 50 secrets

Each tool fetched the same 50 secrets over HTTPS and ran `true`, which ends at once.

| Tool | Time added | 10th to 90th percentile | CPU time | Peak memory |
|---|---|---|---|---|
| Dopblood 0.1.0 | 3.7 ms | 3.6 to 3.9 ms | 3.4 ms | 5.6 MB |
| envconsul 0.14.1 (Vault) | 7.7 ms | 7.3 to 9.5 ms | 9.3 ms | 19 MB |
| Doppler 3.77.1, `--no-fallback` | 7.8 ms | 7.4 to 8.9 ms | 8.9 ms | 18 MB |
| dopbase 0.2.6 | 11.5 ms | 9.9 to 13.2 ms | 5.9 ms | 8.4 MB |
| Infisical 0.46.5 | 19.1 ms | 17.9 to 21.0 ms | 23.2 ms | 72 MB |
| Doppler 3.77.1, default | 53.5 ms | 52.1 to 56.5 ms | 54.6 ms | 19 MB |
| Vault Agent 2.2.3 | 2,050 ms | 2,047 to 2,066 ms | 67 ms | 162 MB |

Times are medians of 200 runs, and of 20 runs for Vault Agent. Running `true` without any tool takes
0.14 ms.

Three of these rows need an explanation:

- Doppler saves an encrypted copy of the secrets on every run, so a command can start while Doppler is
  down. Most of its 53.5 ms goes into that. Dopblood has no such copy, so `--no-fallback` is the closer
  comparison.
- `dopbase` also saves an encrypted copy, and has no option to turn that off.
- Vault Agent is made to stay running next to an app. It waits two seconds after the last change to a
  secret before it starts the command. A real Vault server gave the same two seconds. envconsul is
  HashiCorp's smaller tool for this job.

1Password isn't in this table. `op run` only works with a 1Password account.

## With a real Dopbase server

Dopblood and `dopbase` with the same runner token and 50 secrets, against Dopbase 0.2.6 in Docker. The
connection was local and used plain HTTP.

| Tool | Time added | 10th to 90th percentile | CPU time | Peak memory |
|---|---|---|---|---|
| Dopblood 0.1.0 | 1.2 ms | 1.1 to 1.4 ms | 0.5 ms | 2.9 MB |
| dopbase 0.2.6 | 6.6 ms | 5.8 to 7.6 ms | 1.7 ms | 7.8 MB |

## Size

In CI the download often matters more than the milliseconds above. The last column is the download
alone at 100 Mbit/s, calculated from the size.

| Tool | Download, Linux x64 | Program, unpacked | At 100 Mbit/s |
|---|---|---|---|
| Dopblood 0.1.0 | 1.8 MB | 4.3 MB | 0.1 s |
| Doppler 3.77.1 | 5.0 MB | 12.9 MB | 0.4 s |
| envconsul 0.14.1 | 5.4 MB | 14.0 MB | 0.4 s |
| dopbase 0.2.6 | 8.9 MB | 23.6 MB | 0.7 s |
| 1Password 2.44.0 | 16.6 MB | 48.8 MB | 1.3 s |
| Infisical 0.46.5 | 41.6 MB | 123.5 MB | 3.3 s |
| Vault 2.2.3 | 189.7 MB | 561.9 MB | 15.2 s |

`dopbase` and `vault` also contain their servers. Dopblood's numbers are from a local build of 0.1.0,
which isn't released yet.

## Start time alone

The time to print a version number, without any network.

| Tool | Time | Peak memory |
|---|---|---|
| Dopblood 0.1.0 | 0.3 ms | 2.2 MB |
| dopbase 0.2.6 | 0.5 ms | 4.3 MB |
| envconsul 0.14.1 | 1.4 ms | 11 MB |
| Doppler 3.77.1 | 1.8 ms | 12 MB |
| 1Password 2.44.0 | 2.7 ms | 24 MB |
| Infisical 0.46.5 | 10.5 ms | 65 MB |
| Vault 2.2.3 | 19.4 ms | 147 MB |

## What the other tools do that Dopblood doesn't

| | Dopblood | dopbase | Infisical | Doppler | envconsul | Vault Agent | 1Password |
|---|---|---|---|---|---|---|---|
| Ready for production | No | Yes | Yes | Yes | Yes | Yes | Yes |
| Saves an offline copy of the secrets | No | Yes | Only for a logged-in person | Yes | No | Not in this test | Not tested |
| Can restart the command when a secret changes | No | No | Yes | Yes, in beta | Yes | Yes | No |
| Hides secret values in the command's output | No | No | No | No | No | No | Yes |
| Works on Alpine Linux | No | Yes | Yes | Yes | Yes | Yes | Yes |
| Windows build | No | Yes | Yes | Yes | Yes | Yes | Yes |
| License | Apache 2.0 | Apache 2.0 | MIT | Apache 2.0 | MPL 2.0 | BUSL 1.1 | Proprietary |

Dopblood also leaves a few things to `dopbase`, such as a login and choosing single secrets with
`--only`. [scope.md](scope.md) has the full list.

Pick another tool if you need any of these, or if your secrets aren't in Dopbase. Dopblood only works
with Dopbase.

## How it was measured

- Machine: Apple M3 Pro, Linux 7.3.7 arm64 in OrbStack, 11 CPUs. The programs were the vendors' own
  Linux arm64 releases, checked against pinned SHA-256 hashes.
- All the tools in the first table talked to one nginx on the same machine, over TLS 1.3. It answered
  each tool in the format of its own API. Before timing, the script checks that the command really
  received all 50 secrets.
- No vendor's service was contacted or measured. The containers had no internet access. How fast
  Infisical, Doppler, HashiCorp or 1Password answer from their own servers isn't part of this.
- The tools ran in turn, in a new random order each round, each time with an empty home folder as in a
  new CI job.
- Usage reports and update checks were turned off with each tool's own setting. They are on by default
  in Doppler and Infisical, and can add time.
- The program files were already in memory. The first start on a new machine is slower, above all for
  the large ones.
- Infisical and Vault usually log in first to get a token. That step isn't included. Every tool got a
  ready token.
- envconsul makes two requests and Vault Agent five. The others make one, so they lose less on a slow
  network.

To repeat it, put `dopblood-linux-x64.tar.gz` and `dopblood-linux-arm64.tar.gz` in a folder. They are on
the [releases](https://github.com/dophq/dopblood/releases) page, and `make build` on Linux puts the one
for that machine in `dist/`. Then run:

```sh
python3 benchmark/run.py FOLDER
```

It needs Docker and `dopbase`, downloads about 515 MB the first time, and takes about two minutes
after that.
