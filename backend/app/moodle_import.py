"""Read-only, ephemeral Moodle import operations. No credentials are persisted."""
import json
import time
import urllib.parse
import urllib.request
from concurrent.futures import FIRST_EXCEPTION, ThreadPoolExecutor, wait
from app.moodle_client import (MOODLE_ENDPOINT, MoodleConnectionError, _send_request,
                               _parse_site_info, check_moodle_token)


STATUS_WORKERS = 8
STATUS_BUDGET_SECONDS = 3


def call(token, function, *, timeout=None, attempts=3, **params):
    body = urllib.parse.urlencode(dict(wstoken=token, wsfunction=function,
        moodlewsrestformat='json', **params)).encode()
    request = urllib.request.Request(MOODLE_ENDPOINT, data=body,
        headers={'Content-Type': 'application/x-www-form-urlencoded'}, method='POST')
    raw = (_send_request(request) if timeout is None
           else _send_request(request, timeout=timeout, attempts=attempts))
    # Reuse bounded parsing and sanitized Moodle error handling for arrays too.
    if len(raw) > 2_000_000:
        raise MoodleConnectionError(502, 'תשובת Moodle גדולה מדי')
    try:
        result = json.loads(raw)
    except (ValueError, UnicodeError):
        raise MoodleConnectionError(502, 'תשובת Moodle אינה תקינה') from None
    if isinstance(result, list):
        return result
    return _parse_site_info(raw)


def courses(token):
    uid = check_moodle_token(token)
    result = call(token, 'core_enrol_get_users_courses', userid=uid)
    if not isinstance(result, list):
        raise MoodleConnectionError(502, 'רשימת הקורסים אינה תקינה')
    return [{'id': c['id'], 'fullname': c.get('fullname', ''),
             'shortname': c.get('shortname', '')} for c in result]


def import_assignments(token, selected):
    enrolled = courses(token)
    allowed = {c['id'] for c in enrolled}
    if not set(selected) <= allowed:
        raise MoodleConnectionError(400, 'יש לבחור רק קורסים הרשומים לחשבון שלך')
    result = call(token, 'mod_assign_get_assignments',
                  **{f'courseids[{i}]': cid for i, cid in enumerate(selected)})
    received = set()
    assignments = {}
    for course in result.get('courses', []):
        cid = course['id']
        if cid not in selected:
            continue
        received.add(cid)
        for a in course.get('assignments', []):
            aid = a['id']
            cmid = a.get('cmid')
            assignments[aid] = dict(id=aid, courseId=cid, name=a.get('name', ''),
                due=a.get('duedate') or None, status='unknown',
                url=f'https://moodle.jct.ac.il/mod/assign/view.php?id={cmid}' if cmid
                else f'https://moodle.jct.ac.il/course/view.php?id={cid}')
    now = time.time()
    ordered = sorted(assignments.values(), key=lambda a:
                     abs(a['due'] - now) if a['due'] else float('inf'))
    _enrich_statuses(token, ordered[:80])
    return dict(courses=[c for c in enrolled if c['id'] in selected],
                assignments=list(assignments.values()),
                partial=bool(result.get('warnings')) or received != set(selected))



def _submission_status(token, assignment_id):
    try:
        return call(token, 'mod_assign_get_submission_status', assignid=assignment_id,
                    timeout=STATUS_BUDGET_SECONDS, attempts=1)
    except MoodleConnectionError as exc:
        if exc.status_code == 400:
            raise
        return None


def _enrich_statuses(token, assignments):
    if not assignments:
        return
    executor = ThreadPoolExecutor(max_workers=STATUS_WORKERS)
    try:
        checks = {executor.submit(_submission_status, token, a['id']): a for a in assignments}
        done, _ = wait(checks, timeout=STATUS_BUDGET_SECONDS, return_when=FIRST_EXCEPTION)
        for check in done:
            status = check.result()
            if not isinstance(status, dict):
                continue
            assignment = checks[check]
            attempt = status.get('lastattempt') or {}
            submission = attempt.get('submission') or attempt.get('teamsubmission') or {}
            value = submission.get('status')
            if value in ('submitted', 'draft', 'new', 'reopened'):
                assignment['status'] = value
            extension = attempt.get('extensionduedate') or 0
            if extension > (assignment['due'] or 0):
                assignment['due'] = extension
    finally:
        # The response only uses results collected above. Cancel queued checks and
        # let the few already in flight finish without blocking the import.
        executor.shutdown(wait=False, cancel_futures=True)
