"""Runs the built dopblood binary against a scripted server and fake programs.

Only the standard library is used, so the tests run anywhere Python 3.9 does.
"""

import http.server
import json
import os
import pty
import select
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BINARY = os.path.abspath(os.environ.get("DOPBLOOD_BIN", os.path.join(ROOT, "dist", "dopblood")))
INSTALL_COMMAND = "curl -fsSL https://dopbase.com/install.sh | sh"

# Made up for these tests. Every run checks that neither reaches Dopblood's own output.
TOKEN = "dbs_" + "TokenCanary" + "x" * 32
PERSONAL_TOKEN = "dpp_" + "TokenCanary" + "x" * 32
CANARY = "SecretCanary-4711"


def entry(key, value=CANARY):
    return {"key": key, "value": value}


def envelope(entries, **changes):
    data = {
        "projectId": "prj_1",
        "project": "acme",
        "environment": "production",
        "environmentId": "env_1",
        "revision": "rev_1",
        "entries": entries,
        "files": [],
    }
    data.update(changes)
    return {"success": True, "data": data}


def read_text(path):
    if not os.path.exists(path):
        return ""
    with open(path) as file:
        return file.read()


class Reply:
    """One scripted answer. `delay` waits first; `hang_up` closes without answering."""

    def __init__(self, status=200, body=b"", headers=None, delay=0, hang_up=False, cut_short=False):
        self.status = status
        self.body = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.headers = headers or {}
        self.delay = delay
        self.hang_up = hang_up
        self.cut_short = cut_short


def secrets_reply(*entries):
    return Reply(body=envelope(list(entries)))


class Server:
    """Answers with `replies` in order, then repeats the last one. Records every request."""

    def __init__(self, *replies, host="127.0.0.1", tls=None):
        self.requests = []
        self.closing = threading.Event()
        outer = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                index = len(outer.requests)
                outer.requests.append({"path": self.path, "headers": dict(self.headers.items())})
                reply = replies[min(index, len(replies) - 1)]
                if reply.delay:
                    outer.closing.wait(reply.delay)
                if reply.hang_up:
                    self.close_connection = True
                    self.connection.shutdown(socket.SHUT_RDWR)
                    return
                try:
                    self.send_response(reply.status)
                    for name, value in reply.headers.items():
                        self.send_header(name, value)
                    self.send_header("Content-Length", str(len(reply.body)))
                    self.end_headers()
                    self.wfile.write(reply.body[: len(reply.body) // 2] if reply.cut_short else reply.body)
                    self.close_connection = True
                except OSError:
                    pass

            def log_message(self, *_args):
                pass

        class Quiet(http.server.ThreadingHTTPServer):
            daemon_threads = True
            address_family = socket.AF_INET6 if ":" in host else socket.AF_INET

            def handle_error(self, *_args):
                pass

        self.httpd = Quiet((host, 0), Handler)
        if tls:
            self.httpd.socket = tls.wrap_socket(self.httpd.socket, server_side=True)
        self.port = self.httpd.server_address[1]
        threading.Thread(target=self.httpd.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True).start()

    def close(self):
        self.closing.set()
        self.httpd.shutdown()
        self.httpd.server_close()


class Result:
    def __init__(self, code, stdout, stderr, seconds):
        self.code = code
        self.stdout = stdout
        self.stderr = stderr
        self.seconds = seconds


class DopbloodTest(unittest.TestCase):
    maxDiff = None

    def setUp(self):
        self.hidden = ["TokenCanary", CANARY]
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="dopblood-e2e-"))
        self.addCleanup(shutil.rmtree, self.tmp)
        self.bin = os.path.join(self.tmp, "bin")
        self.home = os.path.join(self.tmp, "home")
        os.mkdir(self.bin)
        os.mkdir(self.home)
        self.env = {"PATH": f"{self.bin}:/usr/bin:/bin", "HOME": self.home}
        # Ahead of the real curl, so a broken build can never download and run the real installer.
        self.program("curl", "#!/bin/sh\nexit 22\n")

    def serve(self, *replies, **options):
        server = Server(*replies, **options)
        self.addCleanup(server.close)
        self.env["DOPBASE_SERVER"] = f"http://127.0.0.1:{server.port}"
        self.env["DOPBASE_TOKEN"] = TOKEN
        return server

    def program(self, name, script, folder=None, mode=0o755):
        folder = folder or self.bin
        os.makedirs(folder, exist_ok=True)
        path = os.path.join(folder, name)
        with open(path, "w") as file:
            file.write(script)
        os.chmod(path, mode)
        return path

    def report_program(self, name="report", folder=None):
        """A program that writes its arguments and environment to a file, and prints nothing."""
        out = os.path.join(self.tmp, name + ".json")
        script = (
            f"#!{sys.executable} -I\n"
            "import json, os, sys\n"
            f"json.dump({{'argv': sys.argv[1:], 'env': dict(os.environ), 'path': sys.argv[0]}}, open({out!r}, 'w'))\n"
        )
        self.program(name, script, folder)

        def read():
            if not os.path.exists(out):
                return None
            with open(out) as file:
                return json.load(file)

        return read

    def dopblood(self, *args, env=None, stdin="", timeout=40, child_prints=False, cwd=None):
        started = time.monotonic()
        done = subprocess.run(
            [BINARY, *args], env=self.env if env is None else env, input=stdin, capture_output=True,
            text=True, timeout=timeout, cwd=cwd or self.tmp,
        )
        result = Result(done.returncode, done.stdout, done.stderr, time.monotonic() - started)
        self.assert_clean(result.stderr + ("" if child_prints else result.stdout))
        return result

    def at_terminal(self, *args, answer=None, timeout=20, more_input=""):
        """Runs with a terminal on standard input and error. Standard output stays a pipe."""
        master, slave = pty.openpty()
        started = time.monotonic()
        process = subprocess.Popen(
            [BINARY, *args], env=self.env, stdin=slave, stdout=subprocess.PIPE, stderr=slave, cwd=self.tmp,
            start_new_session=True,
        )
        seen = b""
        answered = answer is None
        try:
            while time.monotonic() - started < timeout:
                # Asked before the select, so what a process prints just before it exits is still read.
                exited = process.poll() is not None
                ready, _, _ = select.select([master], [], [], 0.05)
                if ready:
                    try:
                        chunk = os.read(master, 4096)
                    except OSError:
                        chunk = b""
                    if not chunk:
                        break
                    seen += chunk
                elif exited:
                    break
                if not answered and seen.endswith(b"Continue? [y/N] "):
                    os.write(master, (answer + more_input).encode())
                    answered = True
            stdout, _ = process.communicate(timeout=timeout)
        finally:
            if process.poll() is None:
                process.kill()
                process.communicate()
            # Open until here. Otherwise Dopblood is the last to close the terminal, and it is up to the
            # system what happens to output nobody has read yet.
            os.close(slave)
            os.close(master)
        text = seen.decode().replace("\r\n", "\n")
        self.assert_clean(text + stdout.decode())
        return Result(process.returncode, stdout.decode(), text, time.monotonic() - started)

    def assert_clean(self, text):
        for value in self.hidden:
            self.assertNotIn(value, text, "Dopblood printed a token or a secret value")
