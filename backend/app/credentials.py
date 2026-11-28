"""Secrets stay server-side and are excluded from portable data exports."""
import base64
import hashlib
from cryptography.fernet import Fernet, InvalidToken
from . import config
from .models import IntegrationCredential


def cipher():
    return Fernet(base64.urlsafe_b64encode(hashlib.sha256(config.SECRET.encode()).digest()))


def fingerprint(key):
    return hashlib.sha256(key.encode()).hexdigest()


def garmin_key(db):
    credential = db.get(IntegrationCredential, 'garmin')
    if credential and credential.encrypted_value:
        try:
            return cipher().decrypt(credential.encrypted_value.encode()).decode().strip()
        except InvalidToken:
            raise ValueError('Saved Garmin key cannot be decrypted; re-enter it using the current app secret')
    return config.secret('GARMIN_API_KEY').strip()


def garmin_status(db):
    credential = db.get(IntegrationCredential, 'garmin')
    source = 'web' if credential and credential.encrypted_value else 'environment'
    try:
        key = garmin_key(db)
    except ValueError as error:
        return {'configured': True, 'source': source, 'authenticated': False,
                'verified_at': None, 'error': str(error)}
    verified = bool(key and credential and credential.fingerprint == fingerprint(key) and credential.verified_at)
    return {'configured': bool(key), 'source': source if key else None,
            'authenticated': verified and not bool(credential.last_error),
            'verified_at': credential.verified_at if verified else None,
            'error': credential.last_error if verified else ''}
