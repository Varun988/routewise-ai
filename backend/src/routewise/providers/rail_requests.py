"""Requests-based HTTP transport for railway providers."""

from urllib.error import HTTPError, URLError

import requests


class RequestsResponse:
    """Adapt requests responses to the existing urllib interface."""

    def __init__(self, response):
        self.response = response
        self.status = response.status_code

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.response.close()

    def read(self, size):
        self.response.raw.decode_content = True
        return self.response.raw.read(size)


def requests_opener(request, timeout=6):
    """Execute one HTTP request without automatic retries."""

    response = None

    try:
        response = requests.get(
            request.full_url,
            headers=dict(request.header_items()),
            timeout=timeout,
            stream=True,
            allow_redirects=False,
        )

        if response.status_code != 200:
            raise HTTPError(
                request.full_url,
                response.status_code,
                "HTTP request unsuccessful",
                {},
                None,
            )

        return RequestsResponse(response)

    except requests.exceptions.Timeout:
        raise TimeoutError("Request timed out") from None

    except requests.exceptions.RequestException:
        raise URLError("Network request failed") from None

    finally:
        if response is not None and response.status_code != 200:
            response.close()
