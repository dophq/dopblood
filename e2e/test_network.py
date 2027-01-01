"""Failures below HTTP. The timeouts are real, so these are the slow tests."""

import os
import socket
import ssl
import subprocess
import threading

from harness import DopbloodTest, Reply, entry, secrets_reply


class Network(DopbloodTest):
    def assert_fails(self, expected):
        report = self.report_program()
        result = self.dopblood("run", "--", "report")
        self.assertEqual(result.code, 1, result.stderr)
        self.assertIn(expected, result.stderr)
        self.assertIsNone(report(), "the command started")
        return result

    def test_host_that_does_not_exist(self):
        self.serve(secrets_reply())
        self.env["DOPBASE_SERVER"] = "dopblood-test.invalid"
        self.assert_fails("Can't find dopblood-test.invalid")

    def test_refused_connection_is_tried_twice(self):
        server = self.serve(secrets_reply())
        server.close()
        result = self.assert_fails("Can't connect to 127.0.0.1")
        self.assertGreaterEqual(result.seconds, 0.5)

    def test_untrusted_certificate_gets_no_token(self):
        key, cert = os.path.join(self.tmp, "k.pem"), os.path.join(self.tmp, "c.pem")
        subprocess.run(
            ["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-keyout", key, "-out", cert, "-days", "2",
             "-subj", "/CN=localhost", "-addext", "subjectAltName=DNS:localhost"],
            check=True, capture_output=True,
        )
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(cert, key)
        server = self.serve(secrets_reply(), tls=context)
        self.env["DOPBASE_SERVER"] = f"https://localhost:{server.port}"
        self.assert_fails("doesn't trust the certificate of localhost")
        self.assertEqual(server.requests, [])

    def test_silent_server_ends_after_15_seconds_without_a_retry(self):
        server = self.serve(Reply(delay=60))
        result = self.assert_fails("took too long")
        self.assertEqual(len(server.requests), 1)
        self.assertTrue(14 <= result.seconds <= 17, result.seconds)

    def test_both_attempts_share_the_15_seconds(self):
        server = self.serve(Reply(503, b"x", delay=8), Reply(delay=60))
        result = self.assert_fails("took too long")
        self.assertEqual(len(server.requests), 2)
        self.assertTrue(14 <= result.seconds <= 17, result.seconds)

    def test_connecting_ends_after_5_seconds(self):
        # It accepts the connection and never starts TLS, which still counts as connecting.
        listener = socket.create_server(("127.0.0.1", 0))
        self.addCleanup(listener.close)
        accepted = []
        threading.Thread(target=lambda: accepted.append(listener.accept()), daemon=True).start()
        self.serve(secrets_reply())
        self.env["DOPBASE_SERVER"] = f"https://127.0.0.1:{listener.getsockname()[1]}"
        result = self.assert_fails("took too long")
        self.assertTrue(4 <= result.seconds <= 7, result.seconds)
