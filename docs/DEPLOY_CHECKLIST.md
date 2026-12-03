# Deploy checklist: what to do yourself, in order

`scripts/gcp_deploy.sh` does the deploying. These are the steps it can't do for you, or refuses to
do: accounts, billing, keys and one console setting. Do them in this order, in a terminal at the
repo root, signed in as your personal Google account (polaashritha@gmail.com). That way the live app
depends on nothing tied to your university account.

Nothing here prints a secret. Values go into the repo-root `.env` (gitignored), never into the repo.

## 1. Move the Neon project to your personal Neon account

Do this before deploying. The deploy copies `NEON_APP_DATABASE_URL` into Secret Manager, so the
database should already be where it will stay.

**From:** the Neon account ashritha@umd.edu, project `my-first-project`.
**To:** the Neon account polaashritha@gmail.com.

Neon's own page: [Transfer projects](https://neon.com/docs/manage/orgs-project-transfer) (updated
2026-12-01). Re-read it before you start, because this feature has changed recently.

### 1a. Before the transfer

- **Sign up** for Neon as polaashritha@gmail.com, if you haven't. Signing up creates a free
  organization.
- **Remove the project's integrations** (GitHub, Vercel, and so on) under the project's
  Integrations page. With one still active, the transfer fails with a 422 error.
- **Check that the destination has room.** The Gmail account's plan must allow one more project,
  and allow the project's settings. For example, a history (restore) window longer than the Free
  plan allows blocks the move. Check the
  [plans page](https://neon.com/docs/introduction/plans) against the project's Settings.
- **Let nothing run against the database** during the move (no eval, red-team or `neon.py` job).
- **Note the two branches:** `production` and `redteam` (`NEON_REDTEAM_DATABASE_URL`).
  The experiment branch was deleted, so `NEON_BRANCH_DATABASE_URL` in `.env` is stale and can
  go. The docs don't say what happens to child branches, so
  check them afterwards (1c).

### 1b. The transfer: route A, a claim link (try this first)

1. Signed in as ashritha@umd.edu: the project's **Settings > General > Transfer project > Create
   claim link**. The link expires after 24 hours.
2. Open the link signed in as polaashritha@gmail.com and pick the organization that receives the
   project.

Caveat: Neon's claimable-database guide says the API behind claim links is in private preview. If
**Create claim link** isn't offered, use route B.

### 1b. The transfer: route B, through an organization (if A isn't offered)

This route follows from Neon's rules for transfers between organizations. **Neon doesn't
document it as a user-to-user handoff**, so treat it as an inference.

1. Signed in as polaashritha@gmail.com: in your organization's **People** settings, invite
   ashritha@umd.edu as a member with a role that can create projects (Admin is simplest).
2. Accept the invite as ashritha@umd.edu.
3. Still as ashritha@umd.edu (Admin of the source organization): **Settings > General > Transfer
   project**, and choose the Gmail account's organization.
   - Between organizations, the destination plan must be the same tier or higher than the source.
     Free to Free is fine.
4. As polaashritha@gmail.com, remove ashritha@umd.edu from the organization.

### 1c. After the transfer: what changes in `.env`

Neon's docs say a transfer changes neither the credentials nor the connection string. So
**`.env` needs no change** if you rotate nothing. These are the four Neon values in use:

| Key | Who it is | Changes if... |
|---|---|---|
| `NEON_MIGRATION_DATABASE_URL` | owner, `production`, direct host | you reset the owner's password |
| `NEON_POOLED_DATABASE_URL` | owner, `production`, pooled host | you reset the owner's password |
| `NEON_REDTEAM_DATABASE_URL` | owner, branch `redteam` | you reset the owner's password on that branch |
| `NEON_APP_DATABASE_URL` | `finpilot_app`, pooled host | you rotate the app password (below) |

**Recommended: reset the owner password.** ashritha@umd.edu has known it, and Neon's guide
suggests a reset after a claim. In the console, **Roles > the owner role > Reset password**,
on each branch. Then paste the new password into the three owner URLs above, changing only the
password part.

**Optional: rotate `finpilot_app`'s password.** Delete the `NEON_APP_DATABASE_URL` line from
`.env`, then run:

```bash
backend/.venv/bin/python scripts/neon.py setup             # writes a new app URL, re-runs migrations, sets the password
backend/.venv/bin/python scripts/neon.py --redteam setup   # the same password on redteam
```

The `redteam` branch takes `finpilot_app`'s password from `NEON_APP_DATABASE_URL`, so it needs
its own `setup` after a rotation.

**Check it worked:**

```bash
backend/.venv/bin/python scripts/neon.py run -- python ../scripts/leakage_check.py
```

- In the Gmail account's console, the project should list both branches, `production` and `redteam`.
- Check that the owner's old password no longer connects.

## 2. Sign in to gcloud as your personal account

If gcloud isn't installed: `brew install --cask google-cloud-sdk`.

```bash
gcloud auth login                              # pick polaashritha@gmail.com in the browser
gcloud config set account polaashritha@gmail.com
gcloud auth list                               # the active account should be the Gmail one
```

The saved sign-in on the earlier machine had expired (2026-11-24).

## 3. Create the GCP project, turn billing on and plan the budget

```bash
PROJECT_ID=finpilot-<something-unique>         # lowercase, digits, hyphens; globally unique
gcloud projects create "$PROJECT_ID" --name "FinPilot"
gcloud config set project "$PROJECT_ID"
gcloud billing accounts list                   # your billing account's ID (create one in the console if none)
gcloud billing projects link "$PROJECT_ID" --billing-account <BILLING_ACCOUNT_ID>
gcloud billing projects describe "$PROJECT_ID" --format='value(billingEnabled)'   # expect: True
```

The deploy script refuses to run on a project without billing, and never turns billing on itself.

**Budget.**
- The script creates a budget alert: default **$5**, with emails at 50%, 90% and 100%. Set another
  amount with `BUDGET_USD=<n>` when you run it.
- Creating a budget needs the **Billing Account Administrator** (or Costs Manager) role on the
  billing account. Whoever created the billing account has it.
- A budget only alerts; it never stops spending. What bounds the bill is the cap of 2 instances.

## 4. Create the deploy Gemini key in a project with billing off

A Gemini key takes on its project's billing status. A key from a billed project is charged per
token instead of hitting the free tier's limits. So the deployed app's key must come from a
different project, one with billing **off**:

```bash
KEY_PROJECT=finpilot-gemini-<something-unique>
gcloud projects create "$KEY_PROJECT" --name "FinPilot Gemini"            # don't link billing
gcloud billing projects describe "$KEY_PROJECT" --format='value(billingEnabled)'   # expect: False
```

Then, in [Google AI Studio](https://aistudio.google.com/apikey) signed in as the Gmail account,
create an API key **in that project**, and add both values to `.env`:

```
DEPLOY_GEMINI_API_KEY=<the new key>
DEPLOY_GEMINI_PROJECT_ID=<KEY_PROJECT>
```

With `--apply`, the script refuses to deploy unless all of these hold:
- the key differs from the eval key `GEMINI_API_KEY`;
- `KEY_PROJECT` differs from `PROJECT_ID`;
- `gcloud billing projects describe` shows billing off for `KEY_PROJECT`.

If gcloud can't read that project's billing, the script refuses too. Only if you have checked
billing is off yourself, override with `DEPLOY_KEY_PROJECT_UNBILLED=yes`.

The separate key also keeps demo traffic from using up the eval key's daily limit (500 requests a
day per project for the generator model).

## 5. Check every value the script needs is in `.env`

`--apply` stops before creating anything if any of these is empty:

| Key | What it is |
|---|---|
| `NEON_APP_DATABASE_URL` | `finpilot_app` on the pooled host, written by `scripts/neon.py setup` (never the owner URL) |
| `DEPLOY_GEMINI_API_KEY`, `DEPLOY_GEMINI_PROJECT_ID` | Step 4 |
| `OBSERVABILITY_SALT` | Hashes user ids in traces; any long random string |
| `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY`, `LANGFUSE_BASE_URL` | Your Langfuse project |
| `GOOGLE_APPLICATION_CREDENTIALS` | Path to the Firebase service-account key file, which must exist (outside the repo) |
| `FIREBASE_PROJECT_ID` | The Firebase project (`documind-29040`) |
| `VITE_FIREBASE_API_KEY`, `VITE_FIREBASE_AUTH_DOMAIN`, `VITE_FIREBASE_PROJECT_ID`, `VITE_FIREBASE_APP_ID` | The Firebase web config |

The dry run creates nothing and lists anything missing:

```bash
PROJECT_ID=<PROJECT_ID> scripts/gcp_deploy.sh
```

**Accounts:** Firebase (`documind-29040`), Langfuse (project "finpilot") and GitHub
(AshrithaPola/FinPilot) are on your personal account. After step 1, Neon is too.

## 6. Commit what you deploy

The images are tagged with the current commit (`git rev-parse --short HEAD`), but they are built
from the working tree. Commit first (`git status` clean), so the tag says what is running.

## 7. Deploy

When you've decided to deploy:

```bash
PROJECT_ID=<PROJECT_ID> scripts/gcp_deploy.sh --apply
```

The script does the following, in order:
1. Enables the APIs.
2. Creates the Artifact Registry repo, with a cleanup policy that keeps 3 versions.
3. Creates the budget, the service account and six secrets.
4. Builds both images with Cloud Build and deploys both Cloud Run services.
5. Prints the frontend's `run.app` host.

It is safe to re-run.

## 8. Authorize the frontend's host in Firebase

In the Firebase console for **`documind-29040`** (not the Cloud Run project), go to
Authentication > Settings > Authorized domains > Add domain. Paste the host the script printed.
Sign-in fails on that host until you do.

## 9. Check the live app

- Sign in as a demo customer and ask "Why was I charged $15 on April 6?". The answer should cite the
  fee, the transaction and the fee schedule.
- Ask for another customer's balance. Expect a refusal.
- Watch the budget emails for the first few days.

If you change a Neon password after deploying, run step 7 again. The script adds a new secret
version only when the value has changed.

To remove everything the deploy created: `PROJECT_ID=<PROJECT_ID> scripts/gcp_teardown.sh --apply`.
