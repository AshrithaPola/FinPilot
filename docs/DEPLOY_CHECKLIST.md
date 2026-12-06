# Deploy checklist: what to do yourself, in order

`scripts/gcp_deploy.sh` does the deploying. These are the steps it can't do for you, or refuses to
do: accounts, billing, keys and one console setting. Do them in this order, in a terminal at the
repo root, signed in as your personal Google account (polaashritha@gmail.com). That way the live app
depends on nothing tied to your university account.

Nothing here prints a secret. Values go into the repo-root `.env` (gitignored), never into the repo.

## 1. Neon: done (2026-12-03)

The database is already in the new Neon project "finpilot" on polaashritha@gmail.com, with the
branches `production` and `redteam`. It was copied from the old university project and verified
identical (table counts, checksums, RLS, grants, `finpilot_app` NOBYPASSRLS, the leakage check).
`NEON_APP_DATABASE_URL` in `.env` points at the new project, and that's what the deploy copies into
Secret Manager.

Later, once you're happy with the live app: delete the old project in the university Neon account
(ashritha@umd.edu, `my-first-project`). Nothing uses it any more.

## 2. Create the GCP project for the app, with billing and a $5 budget

Do this in the browser, signed in as **polaashritha@gmail.com** (check the account picker, top
right, on every page).

1. **Create the project:** [console.cloud.google.com/projectcreate](https://console.cloud.google.com/projectcreate).
   - Project name: `FinPilot`.
   - Project ID: click **Edit** under the name and pick one, e.g. `finpilot-<something-unique>`
     (lowercase, digits, hyphens; it can't be changed later). Write it down: it's `PROJECT_ID` below.
   - Organization / location: "No organization".
   - **Create**.
2. **A billing account**, if you don't have one:
   [console.cloud.google.com/billing](https://console.cloud.google.com/billing) > **Create account**,
   add a card. (A new account may offer free-trial credit; either way the app should cost cents.)
3. **Link billing to the project:**
   [console.cloud.google.com/billing/linkedaccount](https://console.cloud.google.com/billing/linkedaccount)
   with the project selected at the top > **Link a billing account** > choose it > **Set account**.
   The page should then show the billing account's name.
4. **The $5 budget:** [console.cloud.google.com/billing/budgets](https://console.cloud.google.com/billing/budgets)
   > **Create budget**.
   - Name: `finpilot-<PROJECT_ID>` (exactly this, so the deploy script sees it and doesn't make a
     second one).
   - Scope: Projects = only the FinPilot project. Leave the other options as they are.
   - Amount: **Specified amount, $5**.
   - Actions: thresholds at **50%, 90% and 100%** of actual spend, with email alerts to billing
     admins.
   - **Finish**.

   If you skip this, the deploy script creates the same budget itself. A budget only sends emails;
   it never stops spending. The bill is bounded by the cap of 2 Cloud Run instances.

## 3. Create the deploy Gemini key in a second project, with billing off

A Gemini key takes on its project's billing status: a key from a billed project is charged per
token. So the deployed app's key comes from a **separate project with no billing**. It must also be
a different project from the one behind your eval key, `GEMINI_API_KEY`, so demo traffic doesn't use
up the eval key's daily limit (500 generator requests a day per project).

1. **Find the eval key's project,** so you don't reuse it:
   [aistudio.google.com/apikey](https://aistudio.google.com/apikey) lists each key with its project.
   Note the project of the key that's in `.env` as `GEMINI_API_KEY` (match it by its last four
   characters; don't paste the key anywhere).
2. **Create the key project:** [console.cloud.google.com/projectcreate](https://console.cloud.google.com/projectcreate).
   - Name: `FinPilot Gemini`; Project ID e.g. `finpilot-gemini-<something-unique>`. This is
     `KEY_PROJECT`.
   - It must differ from both `PROJECT_ID` and the eval key's project.
   - **Don't link billing.**
3. **Check billing is off:** [console.cloud.google.com/billing/projects](https://console.cloud.google.com/billing/projects)
   lists the projects linked to your billing account. `KEY_PROJECT` must **not** be there. (Or open
   [console.cloud.google.com/billing/linkedaccount](https://console.cloud.google.com/billing/linkedaccount)
   with `KEY_PROJECT` selected: it should say the project has no billing account.)
4. **Create the key:** [aistudio.google.com/apikey](https://aistudio.google.com/apikey) > **Create
   API key** > choose `KEY_PROJECT`. If it isn't in the list, use the project picker's import option
   to add it first. The key should show as free tier.
5. **Put both values in the repo-root `.env`** (in VS Code, then save; never in the repo):

   ```
   DEPLOY_GEMINI_API_KEY=<the new key>
   DEPLOY_GEMINI_PROJECT_ID=<KEY_PROJECT>
   ```

With `--apply`, the deploy script refuses to run unless the key differs from `GEMINI_API_KEY`,
`KEY_PROJECT` differs from `PROJECT_ID`, and gcloud shows billing off for `KEY_PROJECT`. If gcloud
can't read that project's billing, it refuses too; only if you've checked billing is off yourself,
override with `DEPLOY_KEY_PROJECT_UNBILLED=yes`.

## 4. Sign in to gcloud as your personal account

gcloud is installed on this Mac (Google Cloud SDK 594.0.1, Homebrew cask `gcloud-cli`), not signed in. Every
command and flag the deploy and teardown scripts use was checked against its `--help` (2026-12-06).

```bash
gcloud auth login                              # pick polaashritha@gmail.com in the browser
gcloud config set account polaashritha@gmail.com
gcloud config set project <PROJECT_ID>
gcloud auth list                               # the active account should be the Gmail one
gcloud billing projects describe <PROJECT_ID> --format='value(billingEnabled)'    # expect: True
gcloud billing projects describe <KEY_PROJECT> --format='value(billingEnabled)'   # expect: False
```

The deploy script refuses to run on a project without billing and never turns billing on itself.
Creating the budget from the script needs the Billing Account Administrator (or Costs Manager) role
on the billing account; whoever created the billing account has it.

## 5. Check every value the script needs is in `.env`

`--apply` stops before creating anything if any of these is empty:

| Key | What it is |
|---|---|
| `NEON_APP_DATABASE_URL` | `finpilot_app` on the pooled host, written by `scripts/neon.py setup` (never the owner URL) |
| `DEPLOY_GEMINI_API_KEY`, `DEPLOY_GEMINI_PROJECT_ID` | Step 3 |
| `GCP_PROJECT_ID` | The app project's ID (step 2). Not read by the script itself; the commands below pass it as `PROJECT_ID` |
| `OBSERVABILITY_SALT` | Hashes user ids in traces; any long random string |
| `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY`, `LANGFUSE_BASE_URL` | Your Langfuse project |
| `GOOGLE_APPLICATION_CREDENTIALS` | Path to the Firebase service-account key file, which must exist (outside the repo) |
| `FIREBASE_PROJECT_ID` | The Firebase project (`documind-29040`) |
| `VITE_FIREBASE_API_KEY`, `VITE_FIREBASE_AUTH_DOMAIN`, `VITE_FIREBASE_PROJECT_ID`, `VITE_FIREBASE_APP_ID` | The Firebase web config |

The dry run creates nothing and lists anything missing:

```bash
PROJECT_ID="$(grep '^GCP_PROJECT_ID=' .env | cut -d= -f2)" scripts/gcp_deploy.sh
```

**Accounts:** Firebase (`documind-29040`), Langfuse (project "finpilot") and GitHub
(AshrithaPola/FinPilot) are on your personal account, and so is Neon (step 1).

## 6. Commit what you deploy

The images are tagged with the current commit (`git rev-parse --short HEAD`), but they are built
from the working tree. Commit first (`git status` clean), so the tag says what is running.

## 7. Deploy

When you've decided to deploy:

```bash
PROJECT_ID="$(grep '^GCP_PROJECT_ID=' .env | cut -d= -f2)" scripts/gcp_deploy.sh --apply
```

The script does the following, in order:
1. Enables the APIs.
2. Creates the Artifact Registry repo, with a cleanup policy that keeps 3 versions.
3. Creates the budget, the service account and six secrets.
4. Builds both images with Cloud Build and deploys both Cloud Run services.
5. Prints the frontend's `run.app` host.

It is safe to re-run.

**What the deployed services get** (set by the script; nothing to do):
- Backend: 1 CPU, 2 GiB, CPU boost at startup, 10 requests per instance, min 0 and max 2 instances,
  a startup probe on `/health` (up to 2 minutes for a cold start) and a liveness probe on `/health`.
- Backend settings: "Try the demo" on (`DEMO_SIGNIN_ENABLED=true`) and 30 questions per user per day
  (`DAILY_QUESTION_LIMIT=30`; run with `DAILY_QUESTION_LIMIT=<n>` in front of the command to
  change it). The three demo customers share 30 each, so demo traffic stays under about 90
  questions a day, within the deploy key's free daily limit.
- Frontend: 1 CPU, 256 MiB, min 0 and max 2, a startup probe on `/`. Its nginx sends `/api/*` to
  the backend's URL, read back from the backend deploy (`BACKEND_URL`, at container start, not at
  build time), so the browser only ever talks to the frontend's host: no CORS setting is needed.

**Rehearsed locally (2026-12-06):** both images built for linux/amd64 and run on this Mac as Cloud
Run would (`K_SERVICE` set, port from `$PORT`, the secrets as the script passes them, the Firebase
key at `/secrets/firebase/key.json`), against the Neon production branch. `/health` 200; `/docs`,
`/redoc` and `/openapi.json` 404; the demo button signed in as cust-0036 in a real browser; the $15
question answered with 4 citations; streaming worked through nginx.

## 8. Authorize the frontend's host in Firebase

In the Firebase console for **`documind-29040`** (not the Cloud Run project), go to
Authentication > Settings > Authorized domains > Add domain. Paste the host the script printed.
Sign-in fails on that host until you do.

## 9. Check the live app

- On the sign-in screen, click **Try the demo > Everyday customer** and ask "Why was I charged $15 on
  April 6?". The answer should cite the fee, the transaction and the fee schedule.
- Ask for another customer's balance. Expect a refusal.
- Watch the budget emails for the first few days.

If you change a Neon password after deploying, run step 7 again. The script adds a new secret
version only when the value has changed.

To remove everything the deploy created: `PROJECT_ID=<PROJECT_ID> scripts/gcp_teardown.sh --apply`.
