# What runs in Blood and what runs in dopbase

Dopblood does one job in Blood: `dopblood run -- COMMAND` with a server and a runner token. For
everything else it replaces itself with the `dopbase` program, which is written in Rust.

## By command

| You type | Runs in |
|---|---|
| `dopblood run -- COMMAND`, with `DOPBASE_SERVER` and a runner token set | Blood |
| `dopblood --help`, `-h` or `help` | Blood. It adds the output of `dopbase --help` when `dopbase` is installed. |
| `dopblood --version`, `-V` or `-v` | Blood |
| `dopblood run -- COMMAND`, with a personal token (`dpp_`) | `dopbase` |
| `dopblood run -- COMMAND`, with no server or no token set | `dopbase`, which can use your saved login. If it isn't installed, Dopblood says which setting is missing. |
| `dopblood run acme/dev -- COMMAND` | `dopbase` |
| `dopblood run --only KEY -- COMMAND`, or any other option before `--` | `dopbase` |
| Anything else, such as `dopblood server start` | `dopbase` |

Once Dopblood has tried to fetch the secrets, it never falls back to `dopbase`. If the server is down
or refuses the token, Dopblood says so and stops.

These are the commands that Dopbase 0.2.6 has and Dopblood doesn't:

| Command | What `dopbase` does |
|---|---|
| `server` | Set up, start and inspect a local Dopbase server |
| `connect` | Choose the server to talk to |
| `status` | Show the active server and login |
| `login`, `logout` | Sign in and out |
| `init` | Link a folder to an environment |
| `project`, `env` | Manage projects and environments |
| `secret` | Manage secrets |
| `import`, `export` | Read secrets from a file, or write them to one |
| `token` | Manage runner tokens and personal tokens |
| `access` | Show what you can reach |
| `audit` | Read the audit log |
| `cache` | Inspect and clean the local cache |
| `admin` | Manage a server while it is offline |
| `update` | Check for a newer Dopbase release |
| `backup`, `restore` | Back up a server and restore it |

Dopblood has no list of allowed commands. A command that a later Dopbase adds works without a new
Dopblood.

## By part

| Part | Written in |
|---|---|
| Reading the arguments and settings | Blood |
| The HTTP request, its time limits and the one retry | Blood, with Blood's own HTTP client |
| TLS | C, in [AWS-LC](https://github.com/aws/aws-lc). Blood's own TLS code is unaudited, and Dopblood doesn't use it. |
| Checking the response and each secret | Blood |
| Finding the command, building its environment and starting it | Blood |
| Asking before an install | Blood |
| The install itself | Shell: the official script from `https://dopbase.com/install.sh` |
| Every command in the second table | Rust, in `dopbase` |

Dopblood's own code is about 1,000 lines of Blood in [src](../src). The end-to-end tests and the
benchmark are Python, and aren't in the binary.

## How the hand-over works

Dopblood looks for `dopbase` on `PATH`, then in the installer's folder (`~/.local/bin`, or
`DOPBASE_INSTALL_DIR`). It becomes that process, so input, output and the exit code are the same as
when you call `dopbase` yourself. Dopblood prints nothing of its own.

`dopbase` gets the same arguments and environment, including `DOPBASE_TOKEN`. Only `DOPBASE_SERVER`
can change: `acme.dopbase.dev` becomes `https://acme.dopbase.dev`, because `dopbase` doesn't accept a
bare host.

If `dopbase` isn't installed:

| Where | What happens |
|---|---|
| At a terminal | Dopblood asks first. After a yes it runs the installer, then your command. After a no it stops with exit code 130. |
| Without a terminal, as in CI | It installs nothing, prints the install command and stops with exit code 2. |

`dopbase` can change secrets if your login allows it. Dopblood's read-only promise covers only the
rows marked Blood in the first table.
