"""`dopblood run`: fetching, the command's environment, and how the process is replaced."""

import json
import os
import signal
import subprocess
import time

from harness import BINARY, CANARY, TOKEN, DopbloodTest, Reply, Server, entry, envelope, read_text, secrets_reply


class Command(DopbloodTest):
    def test_command_gets_secrets_and_its_own_arguments(self):
        self.serve(secrets_reply(entry("API_KEY"), entry("MULTI", "a\nb=ü $HOME\\")))
        report = self.report_program()
        result = self.dopblood("run", "--", "report", "--flag", "two words", "", "--")
        self.assertEqual(result.code, 0, result.stderr)
        self.assertEqual(report()["argv"], ["--flag", "two words", "", "--"])
        self.assertEqual(report()["env"]["API_KEY"], CANARY)
        self.assertEqual(report()["env"]["MULTI"], "a\nb=ü $HOME\\")

    def test_prints_only_the_count_on_stderr(self):
        self.serve(secrets_reply(entry("A"), entry("B")))
        result = self.dopblood("run", "--", "echo", "out")
        self.assertEqual((result.stdout, result.stderr), ("out\n", "Dopblood: 2 secrets loaded\n"))

    def test_command_keeps_other_variables_but_not_the_token(self):
        self.serve(secrets_reply(entry("A")))
        self.env["KEEP"] = "kept"
        report = self.report_program()
        self.dopblood("run", "--", "report")
        self.assertEqual(report()["env"]["KEEP"], "kept")
        self.assertNotIn("DOPBASE_TOKEN", report()["env"])
        self.assertNotIn(TOKEN, json.dumps(report()))

    def test_secret_replaces_a_variable_that_is_already_set(self):
        self.serve(secrets_reply(entry("A", "from-dopbase")))
        self.env["A"] = "from-shell"
        report = self.report_program()
        self.dopblood("run", "--", "report")
        self.assertEqual(report()["env"]["A"], "from-dopbase")

    def test_skipped_names_are_listed_and_not_set(self):
        self.serve(secrets_reply(entry("PATH", "/evil"), entry("NODE_OPTIONS"), entry("LC_\x1b[2J"), entry("OK")))
        report = self.report_program()
        result = self.dopblood("run", "--", "report")
        self.assertEqual(
            result.stderr,
            "Dopblood: skipped PATH, NODE_OPTIONS, LC_?[2J. Secrets can't set those names.\n"
            "Dopblood: 1 secret loaded\n",
        )
        self.assertEqual(report()["env"]["PATH"], self.env["PATH"])
        self.assertNotIn("NODE_OPTIONS", report()["env"])

    def test_exit_code_is_the_commands_own(self):
        self.serve(secrets_reply())
        self.assertEqual(self.dopblood("run", "--", "sh", "-c", "exit 37").code, 37)

    def test_command_replaces_the_process_and_gets_signals_directly(self):
        self.serve(secrets_reply())
        ready = os.path.join(self.tmp, "ready")
        process = subprocess.Popen(
            [BINARY, "run", "--", "sh", "-c", 'echo $$ > "$0.tmp"; mv "$0.tmp" "$0"; exec sleep 30', ready],
            env=self.env, stderr=subprocess.DEVNULL,
        )
        self.addCleanup(process.wait)
        self.addCleanup(process.kill)
        for _ in range(200):
            if os.path.exists(ready):
                break
            time.sleep(0.02)
        self.assertEqual(int(read_text(ready)), process.pid)
        process.send_signal(signal.SIGTERM)
        self.assertEqual(process.wait(5), -signal.SIGTERM)

    def test_command_starts_with_default_signals(self):
        # An ignored SIGPIPE is inherited through exec, and then `yes` reports an error here.
        self.serve(secrets_reply())
        result = self.dopblood("run", "--", "sh", "-c", "yes | head -1", timeout=10)
        self.assertEqual((result.stdout, result.stderr), ("y\n", "Dopblood: 0 secrets loaded\n"))

    def test_command_reads_the_standard_input(self):
        self.serve(secrets_reply())
        self.assertEqual(self.dopblood("run", "--", "cat", stdin="piped\n").stdout, "piped\n")

    def test_script_without_a_shebang_runs_in_the_shell(self):
        self.serve(secrets_reply())
        self.program("plain", 'echo "$1"\n')
        self.assertEqual(self.dopblood("run", "--", "plain", "arg").stdout, "arg\n")

    def test_first_runnable_file_on_path_wins(self):
        self.serve(secrets_reply())
        blocked = os.path.join(self.tmp, "blocked")
        self.program("tool", "#!/bin/sh\necho blocked\n", folder=blocked, mode=0o644)
        self.program("tool", "#!/bin/sh\necho right\n")
        self.env["PATH"] = f"{blocked}:{self.env['PATH']}"
        self.assertEqual(self.dopblood("run", "--", "tool").stdout, "right\n")

    def test_relative_path_runs_from_the_working_directory(self):
        self.serve(secrets_reply())
        self.program("here", "#!/bin/sh\necho here\n", folder=os.path.join(self.tmp, "sub"))
        self.assertEqual(self.dopblood("run", "--", "./here", cwd=os.path.join(self.tmp, "sub")).stdout, "here\n")

    def test_non_utf8_variable_reaches_the_command_unchanged(self):
        self.serve(secrets_reply())
        env = {**{k.encode(): v.encode() for k, v in self.env.items()}, b"RAW": b"a\xffb"}
        done = subprocess.run([BINARY, "run", "--", "printenv", "RAW"], env=env, capture_output=True)
        self.assertEqual(done.stdout, b"a\xffb\n")


class NothingStarts(DopbloodTest):
    """A failure before the command starts ends with exit code 1 and never starts it."""

    def refuse(self, expected, *replies, requests=1, **options):
        server = self.serve(*replies, **options)
        report = self.report_program()
        result = self.dopblood("run", "--", "report")
        self.assertEqual(result.code, 1, result.stderr)
        self.assertIn(expected, result.stderr)
        self.assertEqual(result.stdout, "")
        self.assertIsNone(report(), "the command started")
        self.assertEqual(len(server.requests), requests)
        return result

    def test_missing_command_is_named_before_any_request(self):
        server = self.serve(secrets_reply())
        result = self.dopblood("run", "--", "no-such-command", CANARY)
        self.assertEqual(result.code, 1)
        self.assertIn("Can't find the command no-such-command", result.stderr)
        self.assertEqual(server.requests, [])

    def test_file_without_execute_permission_is_named(self):
        self.serve(secrets_reply())
        self.program("data", "text", mode=0o644)
        result = self.dopblood("run", "--", "data")
        self.assertEqual(result.code, 1)
        self.assertIn("Can't run data: it isn't an executable file", result.stderr)

    def test_missing_interpreter_is_explained(self):
        self.serve(secrets_reply())
        self.program("broken", "#!/no/such/interpreter\n")
        result = self.dopblood("run", "--", "broken")
        self.assertEqual(result.code, 1)
        self.assertIn("the program named in its #! line is missing", result.stderr)

    def test_too_large_secrets_are_explained(self):
        self.serve(secrets_reply(*[entry(f"BIG_{i}", "v" * 1_000_000) for i in range(4)]))
        result = self.dopblood("run", "--", "true")
        self.assertEqual(result.code, 1)
        self.assertIn("too large for this system", result.stderr)

    def test_401(self):
        self.refuse("refused the token", Reply(401, {"error": {"TOKEN_INVALID": "x"}}))

    def test_403_for_another_environment(self):
        self.refuse("another environment", Reply(403, {"error": {"TOKEN_SCOPE_INVALID": "x"}}))

    def test_403_for_another_kind_of_token(self):
        self.refuse("needs a runner token", Reply(403, {"error": {"RUNNER_TOKEN_REQUIRED": "x"}}))

    def test_403_without_a_known_code(self):
        self.refuse("doesn't allow this token", Reply(403, b"<html>"))

    def test_404(self):
        self.refuse("Update the Dopbase server", Reply(404, b"nope"))

    def test_429_is_not_retried(self):
        self.refuse("too many requests", Reply(429, b""))

    def test_redirect_is_not_followed(self):
        other = Server(secrets_reply())
        self.addCleanup(other.close)
        self.refuse("answered with a redirect", Reply(302, headers={"Location": f"http://127.0.0.1:{other.port}/"}))
        self.assertEqual(other.requests, [])

    def test_success_status_other_than_200_is_refused(self):
        self.refuse("unexpected answer (204)", Reply(204))

    def test_body_over_4_mib(self):
        self.refuse("more than 4 MiB", Reply(body=b" " * (4 * 1024 * 1024 + 1)))

    def test_invalid_response_does_not_quote_the_body(self):
        self.refuse("isn't the JSON", Reply(body=f'{{"success":true,"data":"{CANARY}"}}'.encode()))

    def test_server_that_fails_twice(self):
        self.refuse("had an error (503), twice", Reply(503, b"x"), requests=2)

    def test_server_that_hangs_up_twice(self):
        self.refuse("closed the connection", Reply(hang_up=True), requests=2)


class Retry(DopbloodTest):
    def assert_recovers(self, first):
        server = self.serve(first, secrets_reply(entry("A")))
        result = self.dopblood("run", "--", "true")
        self.assertEqual((result.code, result.stderr), (0, "Dopblood: 1 secret loaded\n"))
        self.assertEqual(len(server.requests), 2)
        self.assertGreaterEqual(result.seconds, 0.5)

    def test_after_a_5xx(self):
        self.assert_recovers(Reply(500, b"x"))

    def test_after_a_dropped_connection(self):
        self.assert_recovers(Reply(hang_up=True))

    def test_after_a_body_that_stops_halfway(self):
        self.assert_recovers(Reply(body=envelope([entry("A")]), cut_short=True))


class Request(DopbloodTest):
    def test_sends_the_token_and_version_to_the_runtime_endpoint(self):
        server = self.serve(secrets_reply())
        self.dopblood("run", "--", "true")
        request = server.requests[0]
        headers = {name.lower(): value for name, value in request["headers"].items()}
        version = self.dopblood("--version").stdout.split()[1]
        self.assertEqual(request["path"], "/api/v1/runtime/secrets")
        self.assertEqual(headers["authorization"], f"Bearer {TOKEN}")
        self.assertEqual(headers["accept"], "application/json")
        self.assertEqual(headers["user-agent"], f"dopblood/{version}")

    def test_base_path_and_environment_are_part_of_the_address(self):
        server = self.serve(secrets_reply())
        self.env["DOPBASE_SERVER"] += "/team/"
        self.env["DOPBASE_ENV"] = "acme/prod & more"
        self.dopblood("run", "--", "true")
        self.assertEqual(server.requests[0]["path"], "/team/api/v1/runtime/secrets?reference=acme%2Fprod%20%26%20more")

    def test_local_host_without_a_scheme_uses_plain_http(self):
        server = self.serve(secrets_reply())
        self.env["DOPBASE_SERVER"] = f"localhost:{server.port}"
        self.assertEqual(self.dopblood("run", "--", "true").code, 0)

    def test_ipv6_loopback(self):
        try:
            server = self.serve(secrets_reply(), host="::1")
        except OSError:
            self.skipTest("this system has no IPv6 loopback")
        self.env["DOPBASE_SERVER"] = f"http://[::1]:{server.port}"
        self.assertEqual(self.dopblood("run", "--", "true").code, 0)

    def test_spaces_around_settings_are_ignored(self):
        self.serve(secrets_reply())
        self.env["DOPBASE_SERVER"] = f" {self.env['DOPBASE_SERVER']}\n"
        self.env["DOPBASE_TOKEN"] = f"{TOKEN}\n"
        self.assertEqual(self.dopblood("run", "--", "true").code, 0)


class Settings(DopbloodTest):
    def assert_refused(self, expected, **env):
        server = self.serve(secrets_reply())
        self.env.update(env)
        self.env = {name: value for name, value in self.env.items() if value is not None}
        result = self.dopblood("run", "--", "true")
        self.assertEqual(result.code, 1)
        self.assertIn(expected, result.stderr)
        self.assertEqual(server.requests, [])
        return result

    def test_missing_server_points_at_the_old_name(self):
        result = self.assert_refused("DOPBASE_SERVER isn't set", DOPBASE_SERVER=None, DOPBASE_URL="https://old.example")
        self.assertIn("DOPBASE_URL is set, but", result.stderr)

    def test_missing_token(self):
        result = self.assert_refused("DOPBASE_TOKEN isn't set", DOPBASE_TOKEN=None)
        self.assertNotIn("DOPBASE_SERVER", result.stderr)

    def test_malformed_token(self):
        self.assert_refused("isn't a runner token", DOPBASE_TOKEN=TOKEN + "x")

    def test_empty_environment(self):
        self.assert_refused("DOPBASE_ENV is set but empty", DOPBASE_ENV="")

    def test_plain_http_to_the_local_network(self):
        self.assert_refused("would send the token unencrypted", DOPBASE_SERVER="http://192.168.1.10:8840")

    def test_password_in_the_server_is_not_repeated(self):
        self.assert_refused("user name or password", DOPBASE_SERVER=f"https://me:{CANARY}@acme.dopbase.dev")


class Local(DopbloodTest):
    def test_version_needs_no_settings(self):
        self.assertRegex(self.dopblood("--version").stdout, r"^dopblood \d+\.\d+\.\d+\n$")

    def test_run_without_a_command_is_a_usage_error(self):
        for args in (["run"], ["run", "--"]):
            with self.subTest(args=args):
                result = self.dopblood(*args)
                self.assertEqual((result.code, result.stdout), (2, ""))
                self.assertIn("run needs a command", result.stderr)

    def test_argument_that_is_not_utf8_is_refused(self):
        self.serve(secrets_reply())
        done = subprocess.run([BINARY.encode(), b"run", b"--", b"echo", b"a\xff"], env=self.env, capture_output=True)
        self.assertEqual((done.returncode, done.stdout), (2, b""))
