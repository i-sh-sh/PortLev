// Opens Moodle's own sign-in for the mobile app. Moodle then shows a moodlemobile:// link
// that holds the student's personal token, and the student pastes it into PortLev.
// PortLev never sees the Moodle password. One popup at a time, shared by the login,
// register and Moodle pages, so whichever page finishes the connection can close it.
export const MOODLE_SITE = 'https://moodle.jct.ac.il';

let popup = null;

export function moodleLoginUrl(passport = crypto.getRandomValues(new Uint32Array(1))[0]) {
  return `${MOODLE_SITE}/admin/tool/mobile/launch.php?service=moodle_mobile_app`
    + `&passport=${passport}&urlscheme=moodlemobile&confirmed=1`;
}

export function openMoodleLogin() {
  const url = moodleLoginUrl();
  popup = window.open(url, 'portlev-moodle', 'width=600,height=750') || window.open(url, '_blank');
  return popup;
}

export function closeMoodleLogin() {
  popup?.close();
  popup = null;
}
