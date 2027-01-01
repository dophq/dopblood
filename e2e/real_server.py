"""Tests Dopblood against a real Dopbase server and the real `dopbase` program.

Needs Docker, and `dopbase` on PATH or in DOPBASE_BIN. It starts a server in its own container
on a free local port, with a new data folder, and removes it at the end. Your own Dopbase login
isn't used or changed: every program runs with an empty home folder.
"""

import base64
import json
import os
import re
import shutil
import subprocess
import tempfile
import time
import unittest
import urllib.request
import uuid

from harness import BINARY, DopbloodTest

IMAGE = os.environ.get("DOPBASE_IMAGE", "dopbase/dopbase:0.2.6")
DOPBASE = os.environ.get("DOPBASE_BIN") or shutil.which("dopbase")
EMAIL = "root@dopbase.test"

SECRETS = {
    "API_KEY": "plain-value",
    "EMPTY": "",
    "SPACES": "  leading and trailing  ",
    "LINES": "-----BEGIN-----\nabc\r\ndef\n-----END-----\n",
    "QUOTES": "it's \"quoted\" \\ $HOME `id` $(id) %s",
    "UNICODE": "käse 日本 😀",
    "LONG": "x" * 60_000,
    "NODE_OPTIONS": "--require=/tmp/never-loaded.js",
}
BINARY_FILE = bytes(range(256))


def docker(*args):
    return subprocess.run(["docker", *args], check=True, capture_output=True, text=True)


def setUpModule():
    global container, server, session
    if not DOPBASE:
        raise unittest.SkipTest("dopbase isn't installed")
    container = "dopblood-test-" + uuid.uuid4().hex[:8]
    docker("run", "-d", "--rm", "--init", "--name", container, "-e", f"DOPBASE_ROOT_EMAIL={EMAIL}",
           "-p", "127.0.0.1::8840", IMAGE)
    unittest.addModuleCleanup(docker, "stop", "-t", "2", container)
    port = docker("port", container, "8840").stdout.split()[0].rsplit(":", 1)[1]
    server = f"http://127.0.0.1:{port}"
    for _ in range(100):
        logs = docker("logs", container)
        password = re.search(r"Password[^:\n]*: *(\S+)", logs.stdout + logs.stderr)
        if password and "server started" in logs.stdout + logs.stderr:
            break
        time.sleep(0.1)
    request = urllib.request.Request(
        server + "/api/v1/auth/login",
        json.dumps({"email": EMAIL, "password": password.group(1), "sessionKind": "cli"}).encode(),
        {"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(request) as response:
        session = json.load(response)["data"]["token"]
    dopbase("init", "shop/production", "--from", "-", "--format", "json", stdin=json.dumps(SECRETS))
    with tempfile.NamedTemporaryFile(suffix=".bin") as file:
        file.write(BINARY_FILE)
        file.flush()
        dopbase("secret", "set", "shop/production", "KEYSTORE", "--file", file.name)
    dopbase("env", "create", "shop/staging")


def dopbase(*args, stdin=""):
    with tempfile.TemporaryDirectory(prefix="dopblood-real-") as home:
        done = subprocess.run(
            [DOPBASE, "--json", *args], input=stdin, capture_output=True, text=True, cwd=home,
            env={"PATH": "/usr/bin:/bin", "HOME": home, "DOPBASE_SERVER": server, "DOPBASE_TOKEN": session},
        )
    if done.returncode != 0:
        raise AssertionError(f"dopbase {args[0]} failed: {done.stderr}{done.stdout}")
    return json.loads(done.stdout) if done.stdout.strip() else None


class RealServer(DopbloodTest):
    def setUp(self):
        super().setUp()
        token = self.runner_token()
        self.env.update(DOPBASE_SERVER=server, DOPBASE_TOKEN=token)
        self.hidden += [token, session, *(value for value in SECRETS.values() if value)]
        os.symlink(DOPBASE, os.path.join(self.bin, "dopbase"))

    def runner_token(self, environment="shop/production"):
        return dopbase("token", "create", environment)["plaintextToken"]

    def environment_from(self, program, *run):
        report = self.report_program()
        done = subprocess.run([program, "run", *run, "--", "report"], env=self.env, cwd=self.tmp,
                              capture_output=True, text=True)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assert_clean(done.stderr + done.stdout)
        return report()["env"]

    def test_every_value_arrives_unchanged(self):
        env = self.environment_from(BINARY)
        expected = {name: value for name, value in SECRETS.items() if name != "NODE_OPTIONS"}
        self.assertEqual({name: env.get(name) for name in expected}, expected)
        self.assertNotIn("NODE_OPTIONS", env)

    def test_file_secret_arrives_as_a_variable(self):
        self.assertEqual(base64.b64decode(self.environment_from(BINARY)["KEYSTORE"]), BINARY_FILE)

    def test_environment_is_the_same_as_with_dopbase_run(self):
        self.assertEqual(self.environment_from(BINARY), self.environment_from(DOPBASE))

    def test_matching_environment_name_is_accepted(self):
        self.env["DOPBASE_ENV"] = "shop/production"
        self.assertEqual(self.dopblood("run", "--", "true").code, 0)

    def test_token_of_another_environment_is_refused(self):
        self.env["DOPBASE_ENV"] = "shop/staging"
        result = self.dopblood("run", "--", "true")
        self.assertEqual(result.code, 1)
        self.assertIn("belongs to another environment", result.stderr)

    def test_revoked_token_is_refused(self):
        created = dopbase("token", "create", "shop/production")
        dopbase("token", "revoke", created["token"]["id"])
        self.env["DOPBASE_TOKEN"] = created["plaintextToken"]
        self.hidden.append(created["plaintextToken"])
        result = self.dopblood("run", "--", "true")
        self.assertEqual(result.code, 1)
        self.assertIn("refused the token", result.stderr)

    def test_one_run_is_one_read_in_the_audit_log(self):
        before = {event["id"] for event in dopbase("audit", "list")["items"]}
        self.dopblood("run", "--", "true")
        new = [event for event in dopbase("audit", "list")["items"] if event["id"] not in before]
        self.assertEqual([(event["action"], event["actorType"]) for event in new], [("secret.runtime_accessed", "runner")])

    def test_run_with_an_environment_goes_through_dopbase(self):
        env = self.environment_from(BINARY, "shop/production")
        self.assertEqual(env["API_KEY"], "plain-value")

    def test_handed_over_command_gives_the_same_result_as_dopbase(self):
        self.env["DOPBASE_TOKEN"] = session
        for args, code in ((["env", "list", "--json"], 0), (["env", "show", "no-such/env"], 1)):
            with self.subTest(args=args):
                results = [
                    subprocess.run([program, *args], env=self.env, cwd=self.tmp, capture_output=True, text=True)
                    for program in (BINARY, DOPBASE)
                ]
                self.assertEqual(results[0].returncode, code, results[0].stderr)
                self.assertEqual(
                    (results[0].returncode, results[0].stdout, results[0].stderr),
                    (results[1].returncode, results[1].stdout, results[1].stderr),
                )

    def test_help_list_matches_dopbase(self):
        os.remove(os.path.join(self.bin, "dopbase"))
        listed = self.dopblood("--help").stdout.split("use one of these:\n")[1]
        real = subprocess.run([DOPBASE, "--help"], capture_output=True, text=True).stdout
        commands = re.search(r"Commands:\n(.*?)\n\n", real, re.S).group(1)
        # `run` is Dopblood's own, and `help` is in every list.
        expected = set(re.findall(r"^  (\w+)", commands, re.M)) - {"run", "help"}
        self.assertEqual(set(re.findall(r"^  (\w+)", listed, re.M)), expected)


if __name__ == "__main__":
    unittest.main()
