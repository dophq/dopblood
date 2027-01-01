"""Compares Dopblood with other tools that start a command with secrets. See docs/comparison.md.

Needs Docker, and `dopbase` on PATH or in DOPBASE_BIN. Pass the folder with Dopblood's two Linux
archives, dopblood-linux-x64.tar.gz and dopblood-linux-arm64.tar.gz. They are on the releases page,
and `make build` on Linux puts the one for that machine in dist/.

    python3 benchmark/run.py FOLDER [ROUNDS]

The tools are downloaded once to ~/.cache/dopblood-benchmark and checked against the hashes below.
They are timed in containers without internet access, and no vendor's service is contacted.
Results go to benchmark/results.json.
"""

import hashlib
import json
import os
import platform
import subprocess
import sys
import tarfile
import urllib.request
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.expanduser("~/.cache/dopblood-benchmark")
IMAGE = "dopblood-benchmark"
ARCH = {"arm64": "arm64", "aarch64": "arm64", "x86_64": "amd64", "AMD64": "amd64"}[platform.machine()]

# Program: version, download address, and the SHA-256 of the amd64 and arm64 archives. Every vendor
# but 1Password publishes the hashes. 1Password's are of the files as downloaded on 1 January 2027.
TOOLS = {
    "dopbase": ("0.2.6", "https://github.com/dophq/dopbase/releases/download/0.2.6/dopbase_0.2.6_linux_{arch}.tar.gz",
                "4c49f67d63336a50e8f2dca2ffa0a7b64c1bd9595dc30a65710974ba670e4857",
                "25d1d975a351825fbe99ed7abc6eab6fb627eff406481046923e9d8ab1a2df16"),
    "infisical": ("0.46.5", "https://github.com/Infisical/cli/releases/download/v0.46.5/cli_0.46.5_linux_{arch}.tar.gz",
                  "b54f77aa4dd9eff3e411e9aa65d7bc058bf1d93baa438c999ded4057e7583b19",
                  "6324eb32cc83a4a6fc9055f781ea6db5fd57ccb092773804b864b67059d62d60"),
    "doppler": ("3.77.1", "https://github.com/DopplerHQ/cli/releases/download/3.77.1/doppler_3.77.1_linux_{arch}.tar.gz",
                "001f89a42629f9cb827cd86683c4c2dbf87c6299a8d6130643b98044bf5ed80a",
                "a7f4be5b30295921dfe1cdc34f905cd017210ec3264a47d46e315ab09cb03e1c"),
    "envconsul": ("0.14.1", "https://releases.hashicorp.com/envconsul/0.14.1/envconsul_0.14.1_linux_{arch}.zip",
                  "e975c6628207d4efc08ad218664357197da7098b928c1c21fdce1b4a694aea4c",
                  "92544657444a36883bf36fe0b81b4aa826a6ff65532d72186f6aff5eba8561dd"),
    "vault": ("2.2.3", "https://releases.hashicorp.com/vault/2.2.3/vault_2.2.3_linux_{arch}.zip",
              "20510e55f84c231b78d216539fa0fc8e0116ce1e67ddd6b0f6d57eb730fc3216",
              "1bb6a68dfd5fb237048c5214efd47456b91ab77783cadcf6e7f71495b5ed5eef"),
    "op": ("2.44.0", "https://cache.agilebits.com/dist/1P/op2/pkg/v2.44.0/op_linux_{arch}_v2.44.0.zip",
           "1a4ee124f17d306bb280916be7cb51b0ff897944f776f2110d2d19b05b54824c",
           "8f16080e2a947bdc41b50c1169eb02c1b8a2aacda5a326ffbc67cc3833182c4a"),
}


def sha256(path):
    with open(path, "rb") as file:
        return hashlib.sha256(file.read()).hexdigest()


def download(url, expected):
    path = os.path.join(CACHE, url.rsplit("/", 1)[1])
    if not os.path.exists(path):
        print("downloading", url, file=sys.stderr)
        urllib.request.urlretrieve(url, path + ".part")
        os.replace(path + ".part", path)
    if sha256(path) != expected:
        sys.exit(f"{path} doesn't have the expected SHA-256. Delete it and try again.")
    return path


def unpack(archive, name, folder):
    """Writes the one program out of the archive, and returns its size."""
    if archive.endswith(".zip"):
        with zipfile.ZipFile(archive) as file:
            data = file.read(name)
    else:
        with tarfile.open(archive) as file:
            data = file.extractfile(name).read()
    path = os.path.join(folder, name)
    with open(path, "wb") as file:
        file.write(data)
    os.chmod(path, 0o755)
    return len(data)


def measure(tools, mode, rounds, *options):
    command = ["docker", "run", "--rm", "--init", *options, "-v", f"{tools}:/tools:ro",
               "-v", f"{HERE}/measure.py:/measure.py:ro", IMAGE, "python3", "/measure.py", mode, str(rounds)]
    done = subprocess.run(command, stdout=subprocess.PIPE, text=True)
    if done.returncode:
        sys.exit(done.returncode)
    return json.loads(done.stdout)


def measure_real(tools, rounds):
    """Starts a Dopbase server the way the end-to-end tests do, and removes it afterwards."""
    sys.dont_write_bytecode = True
    sys.path.insert(0, os.path.join(HERE, "..", "e2e"))
    import real_server as real

    secrets = {f"BENCH_SECRET_{i:02}": f"{i:02}-abcdefghijklmnopqrstuvwxyz012345" for i in range(1, 51)}
    try:
        real.setUpModule()
        real.dopbase("init", "bench/production", "--from", "-", "--format", "json", stdin=json.dumps(secrets))
        os.environ["DOPBASE_TOKEN"] = real.dopbase("token", "create", "bench/production")["plaintextToken"]
        os.environ["DOPBASE_SERVER"] = "http://localhost:8840"
        return measure(tools, "real", rounds, "--network", f"container:{real.container}",
                       "-e", "DOPBASE_TOKEN", "-e", "DOPBASE_SERVER")
    finally:
        real.unittest.doModuleCleanups()


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    rounds = int(sys.argv[2]) if len(sys.argv) > 2 else 200
    os.makedirs(CACHE, exist_ok=True)
    sizes = {}
    for arch in ("amd64", "arm64"):
        folder = os.path.join(CACHE, "tools-" + arch)
        os.makedirs(folder, exist_ok=True)
        archives = {"dopblood": os.path.join(sys.argv[1], f"dopblood-linux-{arch.replace('amd64', 'x64')}.tar.gz")}
        for name, (_, url, amd64, arm64) in TOOLS.items():
            archives[name] = download(url.format(arch=arch), amd64 if arch == "amd64" else arm64)
        for name, archive in archives.items():
            sizes.setdefault(name, {})[arch] = {
                "download": os.path.getsize(archive), "program": unpack(archive, name, folder)}
    tools = os.path.join(CACHE, "tools-" + ARCH)
    subprocess.run(["docker", "build", "-q", "-t", IMAGE, HERE], check=True, stdout=subprocess.DEVNULL)
    machine = subprocess.run(["docker", "info", "--format", "{{.OperatingSystem}}, Linux {{.KernelVersion}}, {{.NCPU}} CPUs"],
                             capture_output=True, text=True).stdout.strip()
    results = {
        "machine": machine, "arch": ARCH, "versions": {name: tool[0] for name, tool in TOOLS.items()},
        "sizes": sizes,
        "standin": measure(tools, "standin", rounds, "--network", "none"),
        "real_dopbase": measure_real(tools, rounds),
    }
    with open(os.path.join(HERE, "results.json"), "w") as file:
        json.dump(results, file, indent=2)
        file.write("\n")
    for part in ("standin", "real_dopbase"):
        for kind in ("run", "start"):
            for name, row in results[part].get(kind, {}).items():
                print(f"{part:13}{kind:6}{name:10}", *(f"{key} {value:<9}" for key, value in row.items()))


main()
