# Version 0.2.2 · 29 November 2026

Corrects the Garmin Personal API token parser to match [Garmin's official reference authenticator](https://github.com/garmin/connect-personal-api-python/blob/958ef5883ba3b74f1b27a5c00dafc4e96351e723/src/garmin_personal_api/auth.py). The token endpoint returns a plain-text JWT, not a JSON object. The application now reads that token and its expiry, uses Accept: */* for authentication, and rejects malformed or expired responses without exposing the token. Previous JSON-based test fixtures hid this contract mismatch; they now exercise the official response format.

The key-entry form also reads the current password-field value at submission, including values supplied by a password manager without a React change event.

53 backend tests and the frontend build pass locally. Tests cover API key saving/authentication with synthetic plain-text JWT responses, expiry, invalid responses, secret protection and the existing application workflows. No real Garmin key was used for live integration testing. See GitHub Actions for cloud validation and image publication.

If the running UI still shows v0.1.0 and has no Add / replace key button, pull the new image and redeploy/recreate the app, then refresh the browser. The image reference latest does not automatically update a running container. Preserve /data and APP_SECRET_KEY. No new database migration is introduced in this patch; upgrades from 0.1.0 still apply the existing 0.2.0 migration automatically.
