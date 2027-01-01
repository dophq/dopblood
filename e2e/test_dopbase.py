"""Handing commands over to `dopbase`, and offering to install it."""

import os

from harness import BINARY, CANARY, INSTALL_COMMAND, PERSONAL_TOKEN, TOKEN, DopbloodTest, read_text, secrets_reply

QUESTION = (
    "This runs the official installer:\n"
    f"  {INSTALL_COMMAND}\n"
    "\n"
    "It reports the version, system and result to Dopbase.\n"
    "Set DO_NOT_TRACK=1 to turn that off.\n"
    "Continue? [y/N] "
)


class HandOver(DopbloodTest):
    def setUp(self):
        super().setUp()
        self.env["DOPBASE_SERVER"] = "acme.dopbase.dev"
        self.env["DOPBASE_TOKEN"] = TOKEN

    def handed_over(self, *args):
        report = self.report_program("dopbase")
        result = self.dopblood(*args)
        self.assertEqual((result.code, result.stdout, result.stderr), (0, "", ""))
        self.assertIsNotNone(report(), "dopbase didn't start")
        self.assertEqual(report()["argv"], list(args))
        return report()

    def test_other_commands_go_to_dopbase_unchanged(self):
        for args in (["env", "list"], ["env", "--help"], ["--json", "env"], ["server", "start"], ["--help", "run"]):
            with self.subTest(args=args):
                self.handed_over(*args)

    def test_run_forms_that_dopblood_lacks(self):
        for args in (["run", "--only", "A", "--", "true"], ["run", "acme/prod", "--", "true"], ["run", "true"]):
            with self.subTest(args=args):
                self.handed_over(*args)

    def test_personal_token(self):
        self.env["DOPBASE_TOKEN"] = PERSONAL_TOKEN
        self.assertEqual(self.handed_over("run", "--", "true")["env"]["DOPBASE_TOKEN"], PERSONAL_TOKEN)

    def test_missing_token_or_server_can_use_a_saved_login(self):
        for name in ("DOPBASE_TOKEN", "DOPBASE_SERVER"):
            with self.subTest(missing=name):
                saved = self.env.pop(name)
                self.handed_over("run", "--", "true")
                self.env[name] = saved

    def test_dopbase_gets_the_token_and_a_full_server_address(self):
        env = self.handed_over("env", "list")["env"]
        self.assertEqual(env["DOPBASE_TOKEN"], TOKEN)
        self.assertEqual(env["DOPBASE_SERVER"], "https://acme.dopbase.dev")

    def test_server_that_dopblood_refuses_is_passed_on_as_it_is(self):
        self.env["DOPBASE_SERVER"] = "http://192.168.1.10:8840"
        self.assertEqual(self.handed_over("env", "list")["env"]["DOPBASE_SERVER"], "http://192.168.1.10:8840")

    def test_output_input_and_exit_code_are_dopbases_own(self):
        self.program("dopbase", "#!/bin/sh\ncat\necho problem >&2\nexit 9\n")
        result = self.dopblood("env", "list", stdin='{"a":1}')
        self.assertEqual((result.code, result.stdout, result.stderr), (9, '{"a":1}', "problem\n"))

    def test_installers_folder_is_searched_after_path(self):
        report = self.report_program("dopbase", folder=os.path.join(self.home, ".local", "bin"))
        self.assertEqual(self.dopblood("env").code, 0)
        self.assertIsNotNone(report())
        self.program("dopbase", "#!/bin/sh\nexit 5\n")
        self.assertEqual(self.dopblood("env").code, 5)

    def test_custom_install_folder_is_searched(self):
        self.env["DOPBASE_INSTALL_DIR"] = os.path.join(self.tmp, "custom")
        report = self.report_program("dopbase", folder=self.env["DOPBASE_INSTALL_DIR"])
        self.dopblood("env")
        self.assertIsNotNone(report())

    def test_never_hands_over_to_itself(self):
        os.symlink(BINARY, os.path.join(self.bin, "dopbase"))
        result = self.dopblood("env", "list", timeout=10)
        self.assertEqual(result.code, 2)
        self.assertIn("isn't installed", result.stderr)

    def test_no_hand_over_after_a_failed_fetch(self):
        server = self.serve(secrets_reply())
        server.close()
        report = self.report_program("dopbase")
        self.assertEqual(self.dopblood("run", "--", "true").code, 1)
        self.assertIsNone(report())


class Help(DopbloodTest):
    def test_shows_what_the_installed_dopbase_prints(self):
        self.program("dopbase", '#!/bin/sh\n[ "$*" = --help ] && echo "Commands: from-this-version"\n')
        result = self.dopblood("--help")
        self.assertEqual((result.code, result.stderr), (0, ""))
        self.assertIn("dopblood run -- COMMAND", result.stdout)
        self.assertTrue(result.stdout.endswith("From dopbase --help:\n\nCommands: from-this-version\n"), result.stdout)

    def test_lists_dopbase_commands_when_it_is_missing(self):
        result = self.dopblood("--help")
        self.assertEqual((result.code, result.stderr), (0, ""))
        self.assertIn("Dopbase isn't installed. Dopblood offers to install it", result.stdout)
        self.assertRegex(result.stdout, r"\n  server +Set up")

    def test_lists_dopbase_commands_when_its_help_fails(self):
        self.program("dopbase", "#!/bin/sh\nexit 1\n")
        result = self.dopblood("--help")
        self.assertEqual(result.code, 0)
        self.assertNotIn("isn't installed", result.stdout)
        self.assertRegex(result.stdout, r"\n  server +Set up")

    def test_no_arguments_shows_the_help_as_a_usage_error(self):
        result = self.dopblood()
        self.assertEqual((result.code, result.stdout), (2, ""))
        self.assertIn("dopblood run -- COMMAND", result.stderr)


class NotInstalled(DopbloodTest):
    """`dopbase` is missing. A fake curl stands in for the download."""

    def fake_curl(self, installer="", code=0):
        log = os.path.join(self.tmp, "curl.log")
        self.program("curl", f'#!/bin/sh\necho "$@ token=$DOPBASE_TOKEN dnt=$DO_NOT_TRACK" >> {log}\ncat <<\'EOF\'\n{installer}\nEOF\nexit {code}\n')
        return lambda: read_text(log)

    def working_installer(self):
        return (
            "echo installing\n"
            'echo "token=$DOPBASE_TOKEN" > "$HOME/installer-env"\n'
            'mkdir -p "$HOME/.local/bin"\n'
            'printf \'#!/bin/sh\\necho "{\\\\"args\\\\":\\\\"$*\\\\"}"\\n\' > "$HOME/.local/bin/dopbase"\n'
            'chmod +x "$HOME/.local/bin/dopbase"\n'
        )

    def test_without_a_terminal_it_stops_with_2_and_installs_nothing(self):
        curl = self.fake_curl(self.working_installer())
        self.env["DOPBASE_TOKEN"] = TOKEN
        for args, named in (
            (["env", "list", CANARY], '"env"'),
            (["typo"], "\"typo\" isn't a Dopblood command"),
            (["--only=" + CANARY], '"--only"'),
            ([CANARY], "That isn't a Dopblood command"),
            ([TOKEN], "That isn't a Dopblood command"),
            (["run", "--only=" + CANARY, "--", "true"], '"--only"'),
            (["run", CANARY, "--", "true"], "Naming an environment"),
        ):
            with self.subTest(args=args):
                result = self.dopblood(*args, stdin="y\n")
                self.assertEqual((result.code, result.stdout), (2, ""))
                self.assertIn(named, result.stderr)
                self.assertIn(INSTALL_COMMAND, result.stderr)
        self.assertEqual(curl(), "")

    def test_personal_token_without_dopbase(self):
        self.env.update(DOPBASE_SERVER="acme.dopbase.dev", DOPBASE_TOKEN=PERSONAL_TOKEN)
        result = self.dopblood("run", "--", "true")
        self.assertEqual(result.code, 2)
        self.assertIn("personal token", result.stderr)

    def test_missing_setting_is_reported_without_an_offer(self):
        curl = self.fake_curl()
        result = self.at_terminal("run", "--", "true")
        self.assertEqual(result.code, 1)
        self.assertIn("DOPBASE_SERVER isn't set", result.stderr)
        self.assertNotIn("Continue?", result.stderr)
        self.assertEqual(curl(), "")

    def test_question_for_a_dopbase_command(self):
        self.fake_curl()
        result = self.at_terminal("env", "list", answer="\n")
        offer = '"env" is a Dopbase command, and Dopbase isn\'t installed.\n\n'
        self.assertTrue(result.stderr.startswith(offer + QUESTION), result.stderr)

    def test_only_yes_installs(self):
        for answer in ("\n", "n\n", "yep\n", "yy\n", "\x04"):
            with self.subTest(answer=answer):
                curl = self.fake_curl(self.working_installer())
                result = self.at_terminal("server", "start", answer=answer)
                self.assertEqual(result.code, 130)
                self.assertEqual(curl(), "")

    def test_yes_installs_then_runs_the_original_command(self):
        curl = self.fake_curl(self.working_installer())
        self.env.update(DOPBASE_TOKEN=TOKEN, DO_NOT_TRACK="1")
        result = self.at_terminal("env", "list", "--json", answer="Y\n")
        # The installer's "installing" line must not end up in the JSON.
        self.assertEqual((result.code, result.stdout), (0, '{"args":"env list --json"}\n'))
        self.assertIn("installing", result.stderr)
        self.assertEqual(curl(), "-fsSL https://dopbase.com/install.sh token= dnt=1\n")
        self.assertEqual(read_text(os.path.join(self.home, "installer-env")), "token=\n")

    def test_input_after_the_answer_is_left_for_dopbase(self):
        self.fake_curl('mkdir -p "$HOME/.local/bin"; printf \'#!/bin/sh\\nread line; echo "got $line"\\n\' > "$HOME/.local/bin/dopbase"; chmod +x "$HOME/.local/bin/dopbase"')
        result = self.at_terminal("env", answer="yes\n", more_input="second\n")
        self.assertEqual((result.code, result.stdout), (0, "got second\n"))

    def test_failed_download_is_a_failure(self):
        self.fake_curl(code=22)
        result = self.at_terminal("server", "start", answer="y\n")
        self.assertEqual(result.code, 1)
        self.assertIn("Can't download https://dopbase.com/install.sh", result.stderr)

    def test_failed_installer_is_a_failure(self):
        self.fake_curl("exit 3")
        result = self.at_terminal("server", "start", answer="y\n")
        self.assertEqual(result.code, 1)
        self.assertIn("The Dopbase installer failed", result.stderr)

    def test_missing_curl_is_explained(self):
        self.env["PATH"] = os.path.join(self.tmp, "empty")
        result = self.at_terminal("server", "start", answer="y\n")
        self.assertEqual(result.code, 1)
        self.assertIn("needs curl", result.stderr)
