from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from time import sleep
from unittest.mock import Mock

from app import firebase


def test_concurrent_requests_initialize_firebase_once(monkeypatch):
    monkeypatch.setattr(firebase, '_app', None)
    monkeypatch.setattr(firebase.config, 'FIREBASE_CREDENTIALS', None)
    monkeypatch.setattr(firebase.credentials, 'ApplicationDefault', lambda: object())
    fake_app = object()

    def initialize(*args):
        sleep(0.05)  # allow simultaneous callers to reach initialization
        return fake_app

    init = Mock(side_effect=initialize)
    monkeypatch.setattr(firebase.firebase_admin, 'initialize_app', init)
    barrier = Barrier(8)

    def get_app(_):
        barrier.wait(timeout=5)
        return firebase.get_app()

    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(get_app, range(8)))

    assert all(result is fake_app for result in results)
    assert firebase.get_app() is fake_app
    init.assert_called_once()
