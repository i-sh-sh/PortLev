"""Firebase Admin SDK setup (Firestore + verifying Firebase Auth ID tokens).

Owner: עמית — Firebase setup.
TODO:
  - initialize firebase_admin with the service-account file from config.FIREBASE_CREDENTIALS
  - expose get_db() -> Firestore client
  - expose verify_id_token(token) for routes that require a logged-in user
"""
