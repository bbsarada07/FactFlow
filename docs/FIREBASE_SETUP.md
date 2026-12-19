# Firebase setup

FactFlow signs people in with Firebase project `factflow-757ec` (web app "FactFlow web"). Three ways in, one account per
email address: **Google**, **email and password** (the address must be verified), and a **6-digit code by email**.

How it fits together: the website signs in with Firebase and sends the ID token once to `POST /api/auth/firebase`. The
backend checks its signature, project, expiry and verified email, then starts the usual FactFlow session cookie. Checks,
mail, files and the audit log stay in the backend's SQL database. Firestore holds only each person's own profile
(`users/{uid}`: email, name, interface language), and `firestore.rules` lets nobody else read it.

## Settings

| Where | Variable | Value |
|---|---|---|
| backend | `FIREBASE_PROJECT_ID` | `factflow-757ec` |
| frontend (build time) | `NEXT_PUBLIC_FIREBASE_API_KEY`, `_AUTH_DOMAIN`, `_PROJECT_ID`, `_APP_ID` | from `firebase apps:sdkconfig WEB`; public by design |
| backend | `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_FROM` | the mailbox that sends codes; for Gmail, an app password |

Without the Firebase values the site falls back to Google sign-in through the backend. Without the SMTP values the
"Email me a code" option is hidden.

## Email codes with Gmail

1. Turn on 2-Step Verification for the sending Google account.
2. Open https://myaccount.google.com/apppasswords and create an app password named FactFlow.
3. Put the address in `SMTP_USER` and the 16 characters in `SMTP_PASSWORD`, then restart the backend.

## Changing Firebase itself

Providers, allowed web addresses, rules and indexes are in `firebase.json`, `firestore.rules` and
`firestore.indexes.json`. Add a new website address (no port) to `authorizedRedirectUris` before signing in from it:

```bash
npx -y firebase-tools@15 deploy --only auth,firestore
```

Connecting Gmail in Settings is separate and still uses `GOOGLE_CLIENT_ID` (docs/GMAIL_SETUP.md).
