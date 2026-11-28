"""Synthetic JWTs; never real credentials or signed authentication tokens."""
import base64
import json
import time


def token(expiration=None):
    expires = time.time() + 3600 if expiration is None else expiration
    payload = base64.urlsafe_b64encode(json.dumps({'exp': expires}).encode()).decode().rstrip('=')
    return 'eyJhbGciOiJub25lIn0.' + payload + '.fixture-signature'


TOKEN = token()
