/**
 * Firebase Admin helper strictly for E2E test fixture setup and teardown:
 * - Seeds `moodleSelectedCourses` on ephemeral test users so Schedule CRUD tests run against real Firestore.
 * - Deletes ephemeral test users (`e2e-*@test.portlev.local`) and their Firestore subcollections after each test.
 */
import fs from 'node:fs';
import admin from 'firebase-admin';

let initialized = false;

function ensureAdmin() {
  if (initialized) return;
  const credPath = process.env.GOOGLE_APPLICATION_CREDENTIALS || '/secrets/firebase-service-account.json';
  if (!fs.existsSync(credPath)) {
    throw new Error(`Firebase service account not found at ${credPath}`);
  }
  if (!admin.apps.length) {
    const serviceAccount = JSON.parse(fs.readFileSync(credPath, 'utf-8'));
    admin.initializeApp({
      credential: admin.credential.cert(serviceAccount),
      projectId: process.env.FIREBASE_PROJECT_ID || serviceAccount.project_id,
    });
  }
  initialized = true;
}

export function getAdminAuth() {
  ensureAdmin();
  return admin.auth();
}

export function getAdminDb() {
  ensureAdmin();
  return admin.firestore();
}

/**
 * Look up a test user's UID by email.
 */
export async function getUidByEmail(email) {
  const user = await getAdminAuth().getUserByEmail(email);
  return user.uid;
}

/**
 * Seed `moodleSelectedCourses` in Firestore so the real Schedule endpoints accept lessons for those courses.
 */
export async function seedSelectedCourses(uid, courses) {
  const db = getAdminDb();
  await db.collection('users').doc(uid).set(
    {
      moodleSelectedCourses: courses.map((c) => ({ id: c.id, fullname: c.fullname })),
    },
    { merge: true },
  );
}

/**
 * Seed a real weekly lesson directly in Firestore for tests that depend on an existing schedule (TC04, TC09).
 */
export async function seedWeeklyLesson(uid, {
  courseId,
  courseName,
  weekday,
  startTime = '10:00',
  endTime = '12:00',
  room = 'לב 204',
  lessonType = 'lecture',
  color = '#E4EDF9',
}) {
  const db = getAdminDb();
  // Compute current Sunday in Asia/Jerusalem
  const nowStr = new Intl.DateTimeFormat('en-CA', {
    timeZone: 'Asia/Jerusalem',
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
  }).format(new Date());
  const [y, m, d] = nowStr.split('-').map(Number);
  const todayUtc = new Date(Date.UTC(y, m - 1, d));
  const sundayUtc = new Date(todayUtc.getTime() - todayUtc.getUTCDay() * 86_400_000);
  const firstUtc = new Date(sundayUtc.getTime() + weekday * 86_400_000);
  const firstDate = firstUtc.toISOString().slice(0, 10);

  const userRef = db.collection('users').doc(uid);
  const docRef = userRef.collection('scheduleLessons').doc();
  await docRef.set({
    course_name: courseName,
    start_time: startTime,
    end_time: endTime,
    recurrence: 'weekly',
    first_date: firstDate,
    until_date: '9999-12-31',
    room,
    color,
    course_id: courseId,
    lesson_type: lessonType,
  });
  await userRef.collection('scheduleMeta').doc('current').set(
    { schedule_version: `e2e-${Date.now()}` },
    { merge: true },
  );
  return docRef.id;
}

/**
 * Seed personal assignment overrides and/or server-side hidden assignment IDs in Firestore.
 */
export async function seedAssignmentPreferences(uid, { overrides = {}, hiddenIds = [] } = {}) {
  const db = getAdminDb();
  const userRef = db.collection('users').doc(uid);
  if (hiddenIds.length) {
    await userRef.set({ moodleHiddenAssignmentIds: hiddenIds }, { merge: true });
  }
  for (const [assignmentId, fields] of Object.entries(overrides)) {
    await userRef.collection('moodleAssignmentOverrides').doc(String(assignmentId)).set(fields);
  }
}

/**
 * Safely delete an ephemeral test user from Firebase Auth and recursively remove its Firestore document.
 */
export async function cleanupTestUser(email) {
  if (!email || !email.endsWith('@test.portlev.local')) {
    throw new Error(`Refusing to delete non-test account: ${email}`);
  }
  const auth = getAdminAuth();
  const db = getAdminDb();
  let uid = null;
  try {
    const user = await auth.getUserByEmail(email);
    uid = user.uid;
  } catch {
    return;
  }
  if (uid) {
    try {
      await db.recursiveDelete(db.collection('users').doc(uid));
    } catch {
      // Best-effort Firestore cleanup.
    }
    try {
      await auth.deleteUser(uid);
    } catch {
      // Already deleted.
    }
  }
}
