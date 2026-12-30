import io
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

import requests

from routewise.providers.rail_http import (
    RailHttpClient,
    RailTransportError,
)


class FakeResponse:
    def __init__(self, status=200, body=b'{"success":true}'):
        self.status_code = status
        self.raw = io.BytesIO(body)
        self.closed = False

    def close(self):
        self.closed = True


class RequestsTransportTests(unittest.TestCase):

    def client(self):
        return RailHttpClient(
            enabled=True,
            api_key="test-secret",
            timeout_seconds=6,
        )

    @patch("routewise.providers.rail_requests.requests.get")
    def test_success(self, mock_get):
        mock_get.return_value = FakeResponse()

        result = self.client().schedule("26502")

        self.assertTrue(result["success"])

        args, kwargs = mock_get.call_args

        self.assertEqual(
            args[0],
            "https://api.irctc.dev/api/v1/trains/26502",
        )

        self.assertEqual(kwargs["timeout"], 6)
        self.assertFalse(kwargs["allow_redirects"])
        self.assertTrue(kwargs["stream"])
        self.assertEqual(
            kwargs["headers"]["X-api-key"],
            "test-secret",
        )

    @patch("routewise.providers.rail_requests.requests.get")
    def test_http_errors(self, mock_get):
        for status, category in [
            (400, "HTTP_400"),
            (401, "HTTP_401"),
            (403, "HTTP_403"),
            (404, "HTTP_404"),
            (429, "HTTP_429"),
            (503, "HTTP_5XX"),
        ]:
            with self.subTest(status=status):
                mock_get.return_value = FakeResponse(status)

                with self.assertRaises(RailTransportError) as cm:
                    self.client().schedule("26502")

                self.assertEqual(
                    cm.exception.category,
                    category,
                )

    @patch("routewise.providers.rail_requests.requests.get")
    def test_timeout(self, mock_get):
        mock_get.side_effect = requests.exceptions.Timeout()

        with self.assertRaises(RailTransportError) as cm:
            self.client().schedule("26502")

        self.assertEqual(cm.exception.category, "TIMEOUT")

    @patch("routewise.providers.rail_requests.requests.get")
    def test_network_error(self, mock_get):
        mock_get.side_effect = (
            requests.exceptions.ConnectionError()
        )

        with self.assertRaises(RailTransportError) as cm:
            self.client().schedule("26502")

        self.assertEqual(cm.exception.category, "NETWORK")

    @patch("routewise.providers.rail_requests.requests.get")
    def test_invalid_json(self, mock_get):
        mock_get.return_value = FakeResponse(
            body=b"invalid-json"
        )

        with self.assertRaises(RailTransportError) as cm:
            self.client().schedule("26502")

        self.assertEqual(cm.exception.category, "BAD_JSON")

    @patch("routewise.providers.rail_requests.requests.get")
    def test_oversized_response(self, mock_get):
        mock_get.return_value = FakeResponse(
            body=b"x" * 1048577
        )

        with self.assertRaises(RailTransportError) as cm:
            self.client().schedule("26502")

        self.assertEqual(cm.exception.category, "TOO_LARGE")

    @patch("routewise.providers.rail_requests.requests.get")
    def test_disabled_client_makes_no_request(self, mock_get):
        client = RailHttpClient(
            enabled=False,
            api_key="test-secret",
        )

        with self.assertRaises(RailTransportError) as cm:
            client.schedule("26502")

        self.assertEqual(cm.exception.category, "DISABLED")
        mock_get.assert_not_called()


if __name__ == "__main__":
    unittest.main()
