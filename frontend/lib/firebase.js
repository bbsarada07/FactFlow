// Firebase: sign-in (Google, email and password) and each person's own profile in Firestore.
//
// Firebase proves who the person is; the backend then checks that proof and starts the FactFlow session
// (POST /api/auth/firebase), so every other page works the same however they signed in. Import this file with
// import("@/lib/firebase") so pages that do not need it stay small.
import { getApp, getApps, initializeApp } from "firebase/app";
import {
  createUserWithEmailAndPassword,
  deleteUser,
  getAuth,
  GoogleAuthProvider,
  sendEmailVerification,
  sendPasswordResetEmail,
  signInWithEmailAndPassword,
  signInWithPopup,
  signOut,
  updateProfile,
} from "firebase/auth";
import { deleteDoc, doc, getDoc, getFirestore, serverTimestamp, setDoc } from "firebase/firestore/lite";

import { FIREBASE_CONFIG } from "@/lib/config";

const app = getApps().length ? getApp() : initializeApp(FIREBASE_CONFIG);
const auth = getAuth(app);
const db = getFirestore(app);

const MESSAGES = {
  "auth/invalid-credential": "That email and password do not match. Try again, or reset the password.",
  "auth/wrong-password": "That email and password do not match. Try again, or reset the password.",
  "auth/user-not-found": "That email and password do not match. Try again, or reset the password.",
  "auth/email-already-in-use": "This email already has an account. Sign in instead, or reset the password.",
  "auth/invalid-email": "Enter a valid email address.",
  "auth/weak-password": "Choose a longer password: at least 8 characters.",
  "auth/too-many-requests": "Too many tries. Wait a few minutes and try again.",
  "auth/network-request-failed": "Can't reach the sign-in service. Check your connection and try again.",
  "auth/popup-blocked": "Your browser blocked the Google window. Allow pop-ups for this site and try again.",
  "auth/user-disabled": "This account has been disabled.",
  "auth/unauthorized-domain": "Google sign-in is not enabled for this web address yet.",
};
const CANCELLED = new Set(["auth/popup-closed-by-user", "auth/cancelled-popup-request", "auth/user-cancelled"]);

/** A plain-language message for a Firebase error; null when the person simply closed the window. */
export function firebaseMessage(err) {
  if (CANCELLED.has(err?.code)) return null;
  return MESSAGES[err?.code] || (err?.code ? "Sign-in did not complete. Please try again." : err?.message);
}

/** Open Google's account chooser. Returns the ID token. */
export async function googleIdToken() {
  const provider = new GoogleAuthProvider();
  provider.setCustomParameters({ prompt: "select_account" });
  const { user } = await signInWithPopup(auth, provider);
  return user.getIdToken();
}

const verifyLink = () => ({ url: `${window.location.origin}/login?verified=1` });

/** Sign in with a password. Returns the ID token, or null when the address still has to be verified. */
export async function passwordIdToken(email, password) {
  const { user } = await signInWithEmailAndPassword(auth, email, password);
  return user.emailVerified ? user.getIdToken(true) : null;
}

/** Create a password account and send the verification link. */
export async function createAccount(email, password, name) {
  const { user } = await createUserWithEmailAndPassword(auth, email, password);
  if (name) await updateProfile(user, { displayName: name.slice(0, 200) });
  await sendEmailVerification(user, verifyLink());
}

export async function resendVerification() {
  if (!auth.currentUser) throw new Error("Sign in again to get a new link.");
  await sendEmailVerification(auth.currentUser, verifyLink());
}

/** After opening the link: the ID token, or null when the address is still unverified. */
export async function verifiedIdToken() {
  if (!auth.currentUser) throw new Error("Sign in with your email and password to continue.");
  await auth.currentUser.reload();
  return auth.currentUser.emailVerified ? auth.currentUser.getIdToken(true) : null;
}

export const resetPassword = (email) => sendPasswordResetEmail(auth, email);

export async function firebaseSignOut() {
  await auth.authStateReady();
  if (auth.currentUser) await signOut(auth);
}

// ------------------------------------------------------------------ profile (Firestore: users/{uid})

async function me() {
  await auth.authStateReady();
  const user = auth.currentUser;
  return user?.emailVerified ? user : null;
}

/** Save the person's own profile. Does nothing for people who are not signed in with Firebase. */
export async function saveProfile(fields = {}) {
  const user = await me();
  if (!user) return;
  const profile = { email: user.email, provider: user.providerData[0]?.providerId || "password", updatedAt: serverTimestamp(), ...fields };
  if (user.displayName) profile.name = user.displayName.slice(0, 200);
  await setDoc(doc(db, "users", user.uid), profile, { merge: true });
}

export async function loadProfile() {
  const user = await me();
  if (!user) return null;
  const snap = await getDoc(doc(db, "users", user.uid));
  return snap.exists() ? snap.data() : null;
}

/** Remove the profile and the Firebase account (used when someone deletes their FactFlow account). */
export async function deleteFirebaseAccount() {
  const user = await me();
  if (!user) return;
  await deleteDoc(doc(db, "users", user.uid));
  await deleteUser(user);
}
