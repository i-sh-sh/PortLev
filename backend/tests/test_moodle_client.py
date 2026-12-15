"""Credential-free connection tests; runnable with Python's unittest."""
import io
import json
import unittest
import urllib.error
import urllib.parse
from unittest.mock import Mock, patch

from app import moodle_client as moodle


class MoodleClientTests(unittest.TestCase):
    """Replace urllib's opener to exercise parsing and failures without a network."""

    def setUp(self):
        """Create an isolated fake transport for each test."""
        self.patch = patch.object(moodle.urllib.request, "build_opener")
        self.factory = self.patch.start()
        self.addCleanup(self.patch.stop)
        self.opener = self.factory.return_value

    def reply(self, data):
        """Make the fake transport return an HTTP-body-like JSON byte stream."""
        self.opener.open.return_value = io.BytesIO(json.dumps(data).encode())

    def test_success_uses_fixed_post_endpoint_and_timeout(self):
        self.reply({"userid": 123, "privatetoken": "private"})
        self.assertEqual(moodle.check_moodle_token("secret"), 123)
        request = self.opener.open.call_args.args[0]
        self.assertEqual(request.full_url, moodle.MOODLE_ENDPOINT)
        self.assertEqual(request.get_method(), "POST")
        self.assertNotIn("secret", request.full_url)
        fields = urllib.parse.parse_qs(request.data.decode())
        self.assertEqual(fields["wstoken"], ["secret"])
        self.assertEqual(fields["wsfunction"], ["core_webservice_get_site_info"])
        self.assertEqual(self.opener.open.call_args.kwargs["timeout"], 20)
        self.assertIsInstance(self.factory.call_args.args[0], moodle.NoRedirect)

    def test_moodle_errors_do_not_expose_server_message(self):
        for code, expected in [("invalidtoken", 400), ("accessexception", 400), ("generalexceptionmessage", 502)]:
            with self.subTest(code=code):
                self.reply({"exception": "error", "errorcode": code, "message": "secret"})
                with self.assertRaises(moodle.MoodleConnectionError) as caught:
                    moodle.check_moodle_token("secret")
                self.assertEqual(caught.exception.status_code, expected)
                self.assertNotIn("secret", str(caught.exception))

    def test_invalid_response_shapes(self):
        for data in [[], None, {}, {"userid": True}, {"userid": "123"}, {"userid": 0}]:
            with self.subTest(data=data):
                self.reply(data)
                with self.assertRaises(moodle.MoodleConnectionError) as caught:
                    moodle.check_moodle_token("secret")
                self.assertEqual(caught.exception.status_code, 502)

    def test_invalid_json_and_size_limit(self):
        for raw in [b'<html>secret</html>', b'\xff', b' ' * (moodle.MAX_RESPONSE_BYTES + 1)]:
            self.opener.open.return_value = io.BytesIO(raw)
            with self.assertRaises(moodle.MoodleConnectionError) as caught:
                moodle.check_moodle_token("secret")
            self.assertEqual(caught.exception.status_code, 502)
            self.assertNotIn("secret", str(caught.exception))

    def test_transport_errors(self):
        cases = [(TimeoutError("secret"), 504),
                 (urllib.error.URLError(TimeoutError("secret")), 504),
                 (urllib.error.URLError("secret"), 502), (OSError("secret"), 502)]
        for error, expected in cases:
            with self.subTest(error=type(error).__name__):
                self.opener.open.side_effect = error
                with self.assertRaises(moodle.MoodleConnectionError) as caught:
                    moodle.check_moodle_token("secret")
                self.assertEqual(caught.exception.status_code, expected)
                self.assertNotIn("secret", str(caught.exception))

    def test_http_error_and_redirect_handling(self):
        for code, expected in [(302, 502), (307, 502), (401, 400), (403, 400), (500, 502)]:
            self.opener.open.side_effect = urllib.error.HTTPError(
                moodle.MOODLE_ENDPOINT, code, "secret", {}, io.BytesIO(b'secret'))
            with self.assertRaises(moodle.MoodleConnectionError) as caught:
                moodle.check_moodle_token("secret")
            self.assertEqual(caught.exception.status_code, expected)
            self.assertNotIn("secret", str(caught.exception))
        self.assertIsNone(moodle.NoRedirect().redirect_request(
            Mock(), None, 307, "redirect", {}, "https://other.example"))


if __name__ == "__main__":
    unittest.main()

class MoodleRetryTests(unittest.TestCase):
    def test_tls_disconnect_recovers_without_changing_request(self):
        import ssl
        opener = Mock()
        opener.open.side_effect = [
            urllib.error.URLError(ssl.SSLEOFError('closed')),
            io.BytesIO(b'{"userid": 123}'),
        ]
        with patch.object(moodle.urllib.request, 'build_opener', return_value=opener):
            self.assertEqual(moodle.check_moodle_token('secret'), 123)
        self.assertEqual(opener.open.call_count, 2)
        self.assertIs(opener.open.call_args_list[0].args[0], opener.open.call_args_list[1].args[0])

    def test_timeout_retries_are_bounded(self):
        with patch.object(moodle.urllib.request, 'build_opener') as factory:
            factory.return_value.open.side_effect = TimeoutError('secret')
            with self.assertRaises(moodle.MoodleConnectionError):
                moodle.check_moodle_token('secret')
            self.assertEqual(factory.return_value.open.call_count, 3)

    def test_certificate_error_is_not_retried(self):
        import ssl
        with patch.object(moodle.urllib.request, 'build_opener') as factory:
            factory.return_value.open.side_effect = urllib.error.URLError(ssl.SSLCertVerificationError('secret'))
            with self.assertRaises(moodle.MoodleConnectionError):
                moodle.check_moodle_token('secret')
            self.assertEqual(factory.return_value.open.call_count, 1)
