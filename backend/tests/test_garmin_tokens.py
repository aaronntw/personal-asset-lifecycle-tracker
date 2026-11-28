import time
import httpx
import pytest
from backend.app.garmin import GarminClient, GarminError, HOST, TOKEN_PATH
from backend.tests.garmin_fixtures import token


def response_client(body, status=200):
    def handle(request):
        assert str(request.url) == HOST + TOKEN_PATH
        assert request.headers['Accept'] == '*/*'
        assert request.headers['Authorization'] == 'ApiKey fixture-key'
        return httpx.Response(status, text=body, headers={'Content-Type':'text/plain'})
    return GarminClient(httpx.MockTransport(handle))


def test_official_plain_text_token_and_jwt_expiry():
    bearer = token(time.time() + 900)
    client = response_client('  ' + bearer + '\n')
    before = time.monotonic()
    assert client.access_token('fixture-key') == bearer
    assert before + 750 < client.expires < before + 900


@pytest.mark.parametrize('body', [
    '', 'not-a-token', '<html>Garmin error</html>',
    '{"access_token":"incorrect-json-contract"}',
    'head.invalid-base64!.signature', 'head.e30.signature',
    token('not-a-numeric-expiry'), token(float('nan')), token(True),
])
def test_malformed_tokens_fail_without_exposing_response(body):
    client = response_client(body)
    with pytest.raises(GarminError, match='valid plain-text access token') as error:
        client.access_token('fixture-key')
    assert body not in str(error.value) if body else True
    assert client.token is None


def test_expired_token_is_not_accepted():
    with pytest.raises(GarminError, match='expired token'):
        response_client(token(time.time() - 60)).access_token('fixture-key')


def test_invalid_key_is_distinct_from_missing_key():
    with pytest.raises(GarminError, match='HTTP 401'):
        response_client('sensitive-response', 401).access_token('fixture-key')
    with pytest.raises(GarminError, match='not configured'):
        response_client('').access_token('')
