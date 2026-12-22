"""AB#231: hidden preferences are personal and independent of moodle imports."""
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from google.cloud import firestore

from app import firebase
from app.main import app
from app.routers import moodle_preferences as preferences

client = TestClient(app)
URL = '/api/moodle/preferences/hidden'


@pytest.fixture
def database(monkeypatch):
    profiles = {'alice': {'name': 'Alice'}, 'bob': {'name': 'Bob'}}

    class Document:
        def __init__(self, uid):
            self.uid = uid

        def get(self):
            value = profiles.get(self.uid)
            return SimpleNamespace(exists=value is not None, to_dict=lambda: dict(value))

        def set(self, fields, merge):
            assert merge is True
            profile = profiles.setdefault(self.uid, {})
            for key, transform in fields.items():
                values = set(profile.get(key, []))
                if isinstance(transform, firestore.ArrayUnion):
                    values.update(transform.values)
                elif isinstance(transform, firestore.ArrayRemove):
                    values.difference_update(transform.values)
                else:
                    pytest.fail('expected an atomic array update')
                profile[key] = sorted(values)

    db = Mock()
    db.collection.return_value.document.side_effect = Document
    monkeypatch.setattr(preferences, 'get_db', lambda: db)

    def verify(token):
        if token not in profiles:
            raise HTTPException(401, 'Login required')
        return firebase.User(uid=token, email=None, name=None)

    monkeypatch.setattr(firebase, 'verify_id_token', verify)
    return profiles


def headers(user):
    return {'Authorization': f'Bearer {user}'}


def change(user, assignment_id, hidden):
    return client.post(URL, headers=headers(user), json={
        'assignment_id': assignment_id, 'hidden': hidden, 'uid': 'bob',
    })


def test_personal_hiding_and_restoring_are_idempotent(database):
    assert client.get(URL, headers=headers('alice')).json() == {'hidden_ids': []}
    assert change('alice', 42, True).json() == {'hidden_ids': [42]}
    assert change('alice', 42, True).json() == {'hidden_ids': [42]}
    assert change('alice', 43, True).json() == {'hidden_ids': [42, 43]}
    assert change('bob', 42, True).json() == {'hidden_ids': [42]}
    assert change('alice', 42, False).json() == {'hidden_ids': [43]}
    assert change('alice', 42, False).json() == {'hidden_ids': [43]}
    assert client.get(URL, headers=headers('bob')).json() == {'hidden_ids': [42]}
    assert database['alice']['name'] == 'Alice'
    assert client.get(URL, headers=headers('alice')).headers['cache-control'] == 'no-store'


def test_authentication_and_validation(database):
    assert client.get(URL).status_code == 401
    assert client.post(URL, json={'assignment_id': 42, 'hidden': True}).status_code == 401
    assert change('alice', 0, True).status_code == 422
    assert change('alice', '42', True).status_code == 422
    assert change('alice', 42, 'true').status_code == 422
    assert preferences.HIDDEN_FIELD not in database['alice']


def test_restoring_many_changes_only_the_given_ids_of_this_user(database):
    for assignment_id in (42, 43, 44):
        change('alice', assignment_id, True)
    change('bob', 42, True)

    def restore(ids, **kwargs):
        return client.post(f'{URL}/restore', json={'assignment_ids': ids}, **kwargs)

    answer = restore([42, 44, 99], headers=headers('alice'))
    assert answer.json() == {'hidden_ids': [43]}
    assert answer.headers['cache-control'] == 'no-store'
    assert client.get(URL, headers=headers('bob')).json() == {'hidden_ids': [42]}
    assert restore([43]).status_code == 401
    for invalid in ([], [0], ['43']):
        assert restore(invalid, headers=headers('alice')).status_code == 422
    assert client.get(URL, headers=headers('alice')).json() == {'hidden_ids': [43]}
