"""Personal edits persist independently of imports and belong to a verified user."""
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from pydantic import SecretStr

from app import firebase
from app.main import app
from app.moodle_client import MoodleConnectionError
from app.routers import moodle_overrides as overrides

client = TestClient(app)
URL = '/api/moodle/preferences/overrides'


def headers(uid='alice'):
    return {'Authorization': f'Bearer {uid}'}


@pytest.fixture
def database(monkeypatch):
    records = {}

    class Document:
        def __init__(self, uid, key):
            self.uid, self.key = uid, key

        def set(self, fields):
            records[(self.uid, self.key)] = dict(fields)

        def delete(self):
            records.pop((self.uid, self.key), None)

    class Collection:
        def __init__(self, uid):
            self.uid = uid

        def document(self, key):
            return Document(self.uid, key)

        def stream(self):
            return [SimpleNamespace(id=key, to_dict=lambda value=dict(value): value)
                    for (uid, key), value in records.items() if uid == self.uid]

    db = Mock()
    db.collection.return_value.document.side_effect = lambda uid: SimpleNamespace(
        collection=lambda name: Collection(uid))
    monkeypatch.setattr(overrides, 'get_db', lambda: db)
    monkeypatch.setattr(overrides, 'load_moodle_token', lambda user: SecretStr('synthetic-token'))

    def verify(uid):
        if uid not in ('alice', 'bob'):
            raise HTTPException(401, 'Login required')
        return firebase.User(uid=uid, email=None, name=None)

    monkeypatch.setattr(firebase, 'verify_id_token', verify)
    return records


def test_save_reload_replace_and_user_isolation(database):
    edit = {'name': '  שם אישי  ', 'due': None}
    assert client.post(f'{URL}/42', json=edit, headers=headers()).status_code == 200
    assert client.post(f'{URL}/43', json={'due': 200}, headers=headers()).status_code == 200
    assert client.post(f'{URL}/42', json={'name': 'Bob'}, headers=headers('bob')).status_code == 200
    response = client.get(URL, headers=headers())
    assert response.json()['overrides'] == {'42': edit, '43': {'due': 200}}
    assert response.headers['cache-control'] == 'no-store'
    assert client.post(f'{URL}/42', json={'name': 'Only name'}, headers=headers()).status_code == 200
    assert database[('alice', '42')] == {'name': 'Only name'}
    assert database[('bob', '42')] == {'name': 'Bob'}
    assert client.post(f'{URL}/42', json={}, headers=headers()).status_code == 200
    assert ('alice', '42') not in database


@pytest.mark.parametrize('body', [{'name': ''}, {'name': '  '}, {'name': None}, {'name': 3},
                                 {'due': -1}, {'due': '100'}, {'due': True}, {'due': 0},
                                 {'status': 'submitted'}, {'name': 'x' * 501}])
def test_invalid_edits_do_not_write(database, body):
    assert client.post(f'{URL}/42', json=body, headers=headers()).status_code == 422
    assert not database


def test_authentication_and_invalid_id(database):
    assert client.get(URL).status_code == 401
    assert client.post(f'{URL}/42', json={'name': 'Test'}).status_code == 401
    assert client.post(f'{URL}/42/reset', json={'course_id': 1}).status_code == 401
    assert client.post(f'{URL}/0', json={'name': 'Test'}, headers=headers()).status_code == 422


def test_reset_uses_fresh_moodle_result_and_preserves_other_users(database, monkeypatch):
    database[('alice', '42')] = {'name': 'Personal', 'due': None}
    database[('bob', '42')] = {'name': 'Bob'}
    source = {'id': 42, 'courseId': 1, 'name': 'Updated Moodle name', 'due': 123, 'status': 'unknown'}
    importer = Mock(return_value={'assignments': [source]})
    monkeypatch.setattr(overrides, 'import_assignments', importer)
    result = client.post(f'{URL}/42/reset', json={'course_id': 1}, headers=headers())
    assert result.status_code == 200
    assert result.json()['assignment'] == source
    assert ('alice', '42') not in database
    assert database[('bob', '42')] == {'name': 'Bob'}
    importer.assert_called_once_with('synthetic-token', [1])


def test_reset_network_or_missing_assignment_keeps_edit(database, monkeypatch):
    database[('alice', '42')] = {'name': 'Personal'}
    importer = Mock(side_effect=MoodleConnectionError(502, 'Unavailable'))
    monkeypatch.setattr(overrides, 'import_assignments', importer)
    assert client.post(f'{URL}/42/reset', json={'course_id': 1}, headers=headers()).status_code == 502
    importer.side_effect = None
    importer.return_value = {'assignments': []}
    assert client.post(f'{URL}/42/reset', json={'course_id': 1}, headers=headers()).status_code == 404
    assert database[('alice', '42')] == {'name': 'Personal'}


def test_storage_error_is_reported_safely(database, monkeypatch):
    monkeypatch.setattr(overrides, 'get_db', Mock(side_effect=RuntimeError('private database details')))
    result = client.post(f'{URL}/42', json={'name': 'Personal'}, headers=headers())
    assert result.status_code == 503
    assert 'private database details' not in result.text
