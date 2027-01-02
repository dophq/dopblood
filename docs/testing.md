# How Dopblood is built and tested

You need `make`, Python 3, Clang (16 or later, or 18 on Linux arm64) and Blood 0.0.30. If you don't
have Blood yet, this downloads it and adds it to `PATH` for the current shell:

```sh
export PATH="$(scripts/install-blood.sh "$HOME/.cache/dopblood-toolchain"):$PATH"
```

`make build` builds `dist/dopblood` and its release archive. The end-to-end commands build it first if
the code has changed. `make e2e-real` also needs Docker and `dopbase`.

| Where | What it covers | Run it with |
|---|---|---|
| `src/*_tests.blood` | Parsing and checks: server addresses, tokens, responses, names | `make test` |
| `e2e/test_*.py` | The built binary, a scripted server, and fake `dopbase` and `curl` programs | `make e2e` |
| `e2e/real_server.py` | The built binary, a real Dopbase server in Docker, and the real `dopbase` | `make e2e-real` |

`make check` runs lint and the first two. To run only some tests, add part of their name:
`make e2e T=test_401`. The harness also checks Dopblood's output for the token and the secret values
(E3), in every test that goes through its `dopblood`, `at_terminal` or `environment_from` helpers.

To fuzz the response reader for longer, run `blood test -k 'damaged responses' --fuzz 60s`.

## Requirements

The IDs are from [requirements.md](requirements.md). Tests written as sentences are in `src`, and the others in `e2e`.

| ID | Checked by |
|---|---|
| C1 | `test_command_gets_secrets_and_its_own_arguments` |
| C2 | `test_version_needs_no_settings`, `Help` |
| C3, C5 | `test_other_commands_go_to_dopbase_unchanged` |
| C4 | `test_without_a_terminal_it_stops_with_2_and_installs_nothing` shows that no option takes a value |
| S1, S2 | "a bare host means HTTPS", "a bare local address means HTTP", `test_base_path_and_environment_are_part_of_the_address`, `test_ipv6_loopback`, "localhost is this machine, whatever the system's lookup says". By hand, in a container: a hosts file that points `localhost` at another address |
| S3 | "credentials, queries and fragments are refused, even behind a local-looking name" |
| S4 | "a runner token is dbs_ and exactly 43 base64url characters", `test_malformed_token` |
| S5 | `test_token_of_another_environment_is_refused`, `test_empty_environment` |
| S6 | `test_missing_server_points_at_the_old_name` |
| S7 | `test_plain_http_to_the_local_network`, "a host that only starts like a local one can't use plain HTTP" |
| F1 | `test_silent_server_ends_after_15_seconds_without_a_retry`, `test_both_attempts_share_the_15_seconds`, `test_connecting_ends_after_5_seconds`. By hand: dead DNS servers |
| F2 | `Retry`, `test_server_that_fails_twice`, `test_server_that_hangs_up_twice`, `test_one_run_is_one_read_in_the_audit_log` |
| F3 | `test_redirect_is_not_followed` |
| F4 | `test_body_over_4_mib`, "1,000 secrets are the limit" |
| F5 | "a name that can't be a variable is refused", "the same name twice is refused", "a value with NUL is refused without showing it" |
| F6 | `test_sends_the_token_and_version_to_the_runtime_endpoint` |
| F7 | `test_untrusted_certificate_gets_no_token`, "each certificate problem has its own error" |
| R1 | `NothingStarts` |
| R2 | `test_secret_replaces_a_variable_that_is_already_set`, `test_environment_is_the_same_as_with_dopbase_run` |
| R3, R4, R5 | `names_tests.blood`, `test_skipped_names_are_listed_and_not_set` |
| R6 | `test_command_keeps_other_variables_but_not_the_token` |
| R7 | `test_file_secret_arrives_as_a_variable` |
| R8 | `test_missing_command_is_named_before_any_request`, `test_file_without_execute_permission_is_named`, `test_first_runnable_file_on_path_wins` |
| I1 | By hand, in a clean Debian 12 container |
| I2, I7 | `test_question_for_a_dopbase_command`, `test_only_yes_installs` |
| I3, D7 | `test_without_a_terminal_it_stops_with_2_and_installs_nothing` |
| I5, I7 | `test_yes_installs_then_runs_the_original_command` |
| I6 | `test_failed_download_is_a_failure`, `test_failed_installer_is_a_failure` |
| D1, D4 | `test_handed_over_command_gives_the_same_result_as_dopbase`, `test_output_input_and_exit_code_are_dopbases_own` |
| D2 | `test_run_forms_that_dopblood_lacks`, `test_personal_token`, `test_missing_token_or_server_can_use_a_saved_login` |
| D3 | `test_no_hand_over_after_a_failed_fetch` |
| D5 | `test_dopbase_gets_the_token_and_a_full_server_address` |
| D6 | `test_yes_installs_then_runs_the_original_command`, `test_missing_setting_is_reported_without_an_offer` |
| D8 | `test_installers_folder_is_searched_after_path`, `test_never_hands_over_to_itself` |
| D9 | "a word that could be a secret is never named", "an option is named without its value" |
| D10 | `Help`, `test_help_list_matches_dopbase` |
| E1, E2 | `test_prints_only_the_count_on_stderr` |
| E4 | `NothingStarts`, `Network` and `Settings` check the message for each failure |
| E5 | `test_exit_code_is_the_commands_own`, `test_run_without_a_command_is_a_usage_error`, `test_only_yes_installs` |
