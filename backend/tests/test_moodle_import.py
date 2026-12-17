"""Import contract tests with no live credentials or Moodle requests."""
from threading import Event
from unittest.mock import patch
import unittest
from app import moodle_import as moodle
from app.moodle_client import MoodleConnectionError


COURSES = [{'id': 1, 'fullname': 'Course', 'shortname': 'C'}]


def test_import_extension_unknown_and_no_due():
    def reply(token, function, **params):
        if function == 'mod_assign_get_assignments':
            return {'courses': [{'id': 1, 'assignments': [
                {'id': 10, 'name': 'A', 'duedate': 100, 'cmid': 20},
                {'id': 11, 'name': 'B', 'duedate': 0}]}]}
        if params['assignid'] == 10:
            return {'lastattempt': {'submission': {'status': 'submitted'}, 'extensionduedate': 200}}
        raise MoodleConnectionError(502, 'unavailable')

    with patch.object(moodle, 'courses', return_value=COURSES), patch.object(moodle, 'call', side_effect=reply):
        result = moodle.import_assignments('secret', [1])
    a, b = result['assignments']
    assert a['due'] == 200 and a['status'] == 'submitted'
    assert a['url'].endswith('id=20')
    assert b['due'] is None and b['status'] == 'unknown'
    assert not result['partial']
    assert 'secret' not in str(result)


def test_reject_unenrolled_course_before_import():
    with patch.object(moodle, 'courses', return_value=COURSES), patch.object(moodle, 'call') as call:
        with unittest.TestCase().assertRaises(MoodleConnectionError):
            moodle.import_assignments('secret', [2])
        call.assert_not_called()


def test_partial_and_status_limit():
    data = {'courses': [{'id': 1, 'assignments': [{'id': i, 'duedate': 0} for i in range(90)]}], 'warnings': [{}]}
    with patch.object(moodle, 'courses', return_value=COURSES), patch.object(moodle, 'call', side_effect=[data] + [{}] * 80) as call:
        result = moodle.import_assignments('secret', [1])
    assert call.call_count == 81
    assert len(result['assignments']) == 90
    assert result['partial']


def test_rejected_token_aborts_status_checks():
    data = {'courses': [{'id': 1, 'assignments': [{'id': 1}]}]}
    with patch.object(moodle, 'courses', return_value=COURSES), patch.object(moodle, 'call', side_effect=[data, MoodleConnectionError(400, 'denied')]):
        with unittest.TestCase().assertRaises(MoodleConnectionError):
            moodle.import_assignments('secret', [1])


def test_slow_status_check_does_not_hold_back_import():
    started = Event()
    release = Event()
    finished = Event()

    def reply(token, function, **params):
        if function == 'mod_assign_get_assignments':
            return {'courses': [{'id': 1, 'assignments': [{'id': 20}]}]}
        assert params['attempts'] == 1
        started.set()
        try:
            assert release.wait(timeout=5), 'Import waited for a submission status check'
            return {'lastattempt': {'submission': {'status': 'submitted'}}}
        finally:
            finished.set()

    try:
        with patch.object(moodle, 'STATUS_BUDGET_SECONDS', 0.05), \
             patch.object(moodle, 'courses', return_value=COURSES), \
             patch.object(moodle, 'call', side_effect=reply):
            result = moodle.import_assignments('secret', [1])
        assert started.is_set()
        assert not finished.is_set()
        assert result['assignments'][0]['status'] == 'unknown'
    finally:
        release.set()
    assert finished.wait(timeout=1)
    assert result['assignments'][0]['status'] == 'unknown'


def load_tests(loader, tests, pattern):
    return unittest.TestSuite(unittest.FunctionTestCase(value) for name, value in globals().items() if name.startswith('test_') and callable(value))
