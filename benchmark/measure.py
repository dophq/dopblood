"""Times each tool. Runs inside the container that run.py starts, and prints JSON.

`standin` starts an HTTPS server on this machine that answers every tool in its own API's format,
with the same 50 secrets. `real` uses the Dopbase server in DOPBASE_SERVER.
"""

import json
import os
import random
import shutil
import statistics
import subprocess
import sys
import tempfile
import time

HOST = "bench.test"
URL = f"https://{HOST}"
WEB = "/srv/standin"
LOG = "/tmp/requests.log"
TRUE = "/bin/true"
PATH = "/tools:/usr/bin:/bin"

SECRETS = {f"BENCH_SECRET_{i:02}": f"{i:02}-" + "abcdefghijklmnopqrstuvwxyz012345" for i in range(1, 51)}

VAULT_CONFIG = (
    f'vault {{ address = "{URL}" }}\n'
    'auto_auth { method "token_file" { config = { token_file_path = "/tmp/vault-token" } } }\n'
    + "".join(
        f'env_template "{name}" {{ contents = "{{{{ with secret \\"secret/data/app\\" }}}}'
        f'{{{{ .Data.data.{name} }}}}{{{{ end }}}}" }}\n'
        for name in SECRETS
    )
    + 'exec { command = [%s] }\n'
)

# Made up, and only ever sent to the stand-in server.
FAKE_DOPBASE_TOKEN = "dbs_" + "a" * 43
FAKE_DOPPLER_TOKEN = "dp.st.bench." + "a" * 40
FAKE_INFISICAL_TOKEN = "eyJhbGciOiJIUzI1NiJ9." + "a" * 200 + "." + "a" * 43
FAKE_VAULT_TOKEN = "hvs." + "a" * 24


def vault_agent(command):
    path = f"/tmp/vault-{os.path.basename(command[0])}.hcl"
    with open(path, "w") as file:
        file.write(VAULT_CONFIG % ", ".join(json.dumps(part) for part in command))
    return ["vault", "agent", f"-config={path}"]


DOPBASE = {"DOPBASE_SERVER": URL, "DOPBASE_TOKEN": FAKE_DOPBASE_TOKEN}
DOPPLER = {"DOPPLER_API_HOST": URL, "DOPPLER_TOKEN": FAKE_DOPPLER_TOKEN}
VAULT = {"VAULT_ADDR": URL, "VAULT_TOKEN": FAKE_VAULT_TOKEN}
RUN = {
    "dopblood": (lambda command: ["dopblood", "run", "--", *command], DOPBASE),
    "dopbase": (lambda command: ["dopbase", "run", "--", *command], DOPBASE),
    "doppler": (lambda command: ["doppler", "run", "--", *command], DOPPLER),
    # Doppler saves an encrypted copy of the secrets by default, for when its service is down.
    "doppler_no_fallback": (lambda command: ["doppler", "run", "--no-fallback", "--", *command], DOPPLER),
    "infisical": (lambda command: ["infisical", "run", "--projectId=bench", "--env=dev", "--", *command],
                  {"INFISICAL_DOMAIN": URL, "INFISICAL_TOKEN": FAKE_INFISICAL_TOKEN}),
    "envconsul": (lambda command: ["envconsul", "-vault-renew-token=false", "-no-prefix",
                                   "-secret=secret/data/app", *command], VAULT),
    "vault": (vault_agent, VAULT),
}
VERSION = {
    "dopblood": ["dopblood", "--version"],
    "dopbase": ["dopbase", "--version"],
    "doppler": ["doppler", "--version"],
    "infisical": ["infisical", "--version"],
    "envconsul": ["envconsul", "-version"],
    "vault": ["vault", "version"],
    "op": ["op", "--version"],
}
# Takes over a second each time, so a smaller sample is enough.
FEWER_RUNS = {"vault": 20}
# Each tool's own switch for update checks and usage reports. Without them the result would depend
# on how fast an unrelated server answers, or on how a lookup fails in a container with no network.
QUIET = {"DO_NOT_TRACK": "1", "INFISICAL_DISABLE_UPDATE_CHECK": "1"}
DOPPLER_QUIET = "flags:\n  analytics: false\n  update-check: false\n"


def answers():
    """What each API sends for these secrets, by path."""
    dopbase = {"success": True, "data": {
        "projectId": "p" * 24, "project": "bench", "environment": "production", "environmentId": "e" * 24,
        "revision": "r" * 24, "entries": [{"key": k, "value": v} for k, v in SECRETS.items()]}}
    infisical = {"secrets": [{
        "id": f"{i:036}", "_id": f"{i:036}", "workspace": "bench", "environment": "dev", "version": 1,
        "type": "shared", "secretKey": k, "secretValue": v, "secretComment": "", "secretPath": "/",
        "skipMultilineEncoding": False, "secretValueHidden": False, "tags": [], "secretMetadata": [],
        "createdAt": "2027-01-01T00:00:00.000Z", "updatedAt": "2027-01-01T00:00:00.000Z",
    } for i, (k, v) in enumerate(SECRETS.items())], "imports": []}
    envelope = {"request_id": "b" * 36, "lease_id": "", "renewable": False, "lease_duration": 0,
                "wrap_info": None, "warnings": None, "auth": None}
    return {
        "/api/v1/runtime/secrets": dopbase,
        "/v3/configs/config/secrets/download": SECRETS,
        "/api/v4/secrets": infisical,
        "/v1/secret/data/app": {**envelope, "data": {"data": SECRETS, "metadata": {
            "created_time": "2027-01-01T00:00:00Z", "deletion_time": "", "destroyed": False, "version": 1}}},
        "/v1/sys/internal/ui/mounts/secret/data/app": {**envelope, "data": {
            "path": "secret/", "type": "kv", "options": {"version": "2"}}},
        "/v1/sys/health": {"initialized": True, "sealed": False, "standby": False, "version": "2.2.3"},
        "/v1/auth/token/lookup-self": {**envelope, "data": {
            "id": FAKE_VAULT_TOKEN, "policies": ["default"], "renewable": True, "ttl": 2764800,
            "creation_ttl": 2764800, "type": "service"}},
        "/v1/auth/token/renew-self": {**envelope, "data": None, "auth": {
            "client_token": FAKE_VAULT_TOKEN, "policies": ["default"], "lease_duration": 2764800, "renewable": True,
            "token_type": "service"}},
    }


def start_standin():
    for path, body in answers().items():
        os.makedirs(WEB + os.path.dirname(path), exist_ok=True)
        with open(WEB + path, "w") as file:
            json.dump(body, file)
    run = lambda *args: subprocess.run(args, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    authority = "/usr/local/share/ca-certificates/bench.crt"
    run("openssl", "req", "-x509", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:P-256", "-nodes", "-days", "30",
        "-subj", "/CN=Benchmark test authority", "-keyout", "/tmp/ca.key", "-out", authority)
    with open("/tmp/san", "w") as file:
        file.write(f"subjectAltName=DNS:{HOST}\nbasicConstraints=CA:FALSE\nextendedKeyUsage=serverAuth\n")
    run("openssl", "req", "-new", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:P-256", "-nodes",
        "-subj", f"/CN={HOST}", "-keyout", "/tmp/server.key", "-out", "/tmp/server.csr")
    run("openssl", "x509", "-req", "-in", "/tmp/server.csr", "-CA", authority, "-CAkey", "/tmp/ca.key",
        "-CAcreateserial", "-days", "30", "-extfile", "/tmp/san", "-out", "/tmp/server.crt")
    run("update-ca-certificates")
    with open("/etc/hosts", "a") as file:
        file.write(f"127.0.0.1 {HOST}\n")
    with open("/tmp/vault-token", "w") as file:
        file.write(FAKE_VAULT_TOKEN)
    with open("/tmp/nginx.conf", "w") as file:
        file.write(f"""
worker_processes 2;
events {{}}
http {{
  log_format short '$request_method $uri $status $ssl_protocol';
  access_log {LOG} short;
  default_type application/json;
  server {{
    listen 127.0.0.1:443 ssl http2;
    server_name {HOST};
    ssl_certificate /tmp/server.crt;
    ssl_certificate_key /tmp/server.key;
    ssl_protocols TLSv1.2 TLSv1.3;
    root {WEB};
    location = /v1/auth/token/renew-self {{ error_page 405 =200 $uri; }}
  }}
}}
""")
    run("nginx", "-c", "/tmp/nginx.conf")


def new_home():
    """An empty home folder, as in a new CI job, apart from Doppler's switch: it has no variable for it."""
    home = tempfile.TemporaryDirectory()
    os.mkdir(home.name + "/.doppler", 0o700)
    with open(home.name + "/.doppler/.doppler.yaml", "w") as file:
        file.write(DOPPLER_QUIET)
    return home


def environment(extra, home):
    return {"PATH": PATH, "HOME": home, **QUIET, **extra}


def check(name, build, extra):
    """Every tool has to deliver all the secrets, or its time means nothing."""
    open(LOG, "w").close()
    with new_home() as home:
        done = subprocess.run(build(["/usr/bin/env", "-0"]), env=environment(extra, home), capture_output=True,
                              stdin=subprocess.DEVNULL, timeout=60)
    got = dict(line.split("=", 1) for line in done.stdout.decode(errors="replace").split("\0") if "=" in line)
    missing = [key for key, value in SECRETS.items() if got.get(key) != value]
    if done.returncode or missing:
        sys.exit(f"{name}: exit {done.returncode}, {len(missing)} secrets missing\n{done.stderr.decode()[-2000:]}")
    time.sleep(0.05)
    with open(LOG) as log:
        return log.read().splitlines()


def once(argv, env, null):
    """Wall time and CPU time in milliseconds, from start to exit."""
    program = shutil.which(argv[0], path=PATH)
    actions = [(os.POSIX_SPAWN_DUP2, null, fd) for fd in (0, 1, 2)]
    started = time.perf_counter_ns()
    pid = os.posix_spawn(program, argv, env, file_actions=actions)
    _, status, usage = os.wait4(pid, 0)
    wall = (time.perf_counter_ns() - started) / 1e6
    if status:
        sys.exit(f"{argv[0]} failed while it was timed: {os.waitstatus_to_exitcode(status)}")
    return wall, (usage.ru_utime + usage.ru_stime) * 1000


def measure(cases, rounds, limits={}):
    """Runs the tools in turn, in a new order each round, so a slow moment doesn't hit only one."""
    samples = {name: [] for name in cases}
    null = os.open("/dev/null", os.O_RDWR)
    order = list(cases)
    shuffle = random.Random(1).shuffle
    for number in range(rounds + 5):
        shuffle(order)
        for name in order:
            argv, extra = cases[name]
            if len(samples[name]) >= limits.get(name, rounds):
                continue
            with new_home() as home:
                sample = once(argv, environment(extra, home), null)
            if number >= 5:
                samples[name].append(sample)
    return {name: {**summary(values), "memory_kib": memory(*cases[name])} for name, values in samples.items()}


def memory(argv, extra):
    """Median peak memory of five runs. Linux counts the peak of the process that started a program as
    the program's own, so this goes through GNU time, which is smaller than every tool here."""
    peaks = []
    for _ in range(5):
        with new_home() as home:
            subprocess.run(["/usr/bin/time", "-f", "%M", "-o", "/tmp/peak", *argv], env=environment(extra, home),
                           check=True, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        with open("/tmp/peak") as file:
            peaks.append(int(file.read()))
    return int(statistics.median(peaks))


def summary(values):
    wall = sorted(value[0] for value in values)
    at = lambda share: round(wall[min(len(wall) - 1, int(len(wall) * share))], 2)
    return {
        "runs": len(wall), "median_ms": round(statistics.median(wall), 2), "p10_ms": at(0.1), "p90_ms": at(0.9),
        "cpu_ms": round(statistics.median(value[1] for value in values), 2),
    }


def main():
    mode, rounds = sys.argv[1], int(sys.argv[2])
    if mode == "standin":
        start_standin()
        tools = RUN
    else:
        real = {name: os.environ[name] for name in ("DOPBASE_SERVER", "DOPBASE_TOKEN")}
        tools = {name: (RUN[name][0], real) for name in ("dopblood", "dopbase")}
    result = {"requests": {name: check(name, *tool) for name, tool in tools.items()}}
    nothing = {"nothing": ([TRUE], {})}
    result["run"] = measure({**nothing, **{name: (build([TRUE]), extra) for name, (build, extra) in tools.items()}},
                            rounds, FEWER_RUNS)
    if mode == "standin":
        result["start"] = measure({**nothing, **{name: (argv, {}) for name, argv in VERSION.items()}}, rounds)
    json.dump(result, sys.stdout)


main()
