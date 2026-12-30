# Unified People Data Portal

One searchable register for a district: students, faculty, employees, drivers and support staff
from many schools, colleges and companies. It has role-based access, bulk e-mail that does not send
twice, duplicate detection, exports, imports and an audit log.

**All data is invented.** 85,000 made-up people, e-mail addresses only on `example.com`, phone
numbers that start with 555, and no government IDs. E-mail goes to a local test inbox (Mailpit).
Nothing is sent to the internet.

To present it, read [DEMO.md](DEMO.md).

## Start it

You need [Docker Desktop](https://www.docker.com/products/docker-desktop/), running, and about 3 GB
of free disk space. The first start downloads and builds everything, so it needs internet and
several minutes. Later starts are quick.

**Windows** (PowerShell, in this folder):

```powershell
powershell -ExecutionPolicy Bypass -File .\setup.ps1
docker compose up --build -d
```

**Mac or Linux:**

```bash
./setup.sh
docker compose up --build -d
```

The setup script creates `.env` with random passwords and prints the four demo logins. Run it again
at any time to see them; it never overwrites an existing `.env`.

| Open | Address |
|---|---|
| Portal | http://localhost:8080 |
| Test inbox (Mailpit) | http://localhost:8025 |

### Demo accounts

| E-mail | Role | Sees | Can do |
|---|---|---|---|
| `superadmin@example.com` | Super admin | The whole district | Everything |
| `orgadmin@example.com` | Organisation admin | Velliangiri College of Engineering | Everything, inside the college |
| `deptstaff@example.com` | Department staff | Its CSE department only | Add, edit, e-mail, export |
| `viewer@example.com` | Viewer | The college, phone and birth date masked | Look and export (masked) |

The passwords are in `.env` (`DEMO_..._PASSWORD`). They are used when the database is first filled,
so changing them later needs a reset.

### Useful commands

| What | Command |
|---|---|
| Stop, keep the data | `docker compose down` |
| Start again | `docker compose up -d` |
| Fresh demo data (deletes all changes) | `docker compose run --rm setup python -m app.seed --reset` |
| Delete everything, including the database | `docker compose down -v` |
| Is it healthy? | `docker compose ps` |
| Logs | `docker compose logs api worker` |
| Run the tests | `docker compose exec api python -m pytest -q` |
| Measure search speed | `docker compose exec api python scripts/benchmark.py --compare-without-indexes` |

### If something goes wrong

| Problem | Fix |
|---|---|
| `Create .env first` | Run the setup script |
| `Set these in .env before starting` | A value is still `change-me`. Delete `.env` and run the setup script |
| Port 8080 or 8025 is in use | Change `WEB_PORT` or `MAILPIT_UI_PORT` in `.env`, then `docker compose up -d` |
| Password for the database is refused | `.env` was recreated but the old database is still there: `docker compose down -v`, then start |
| "Too many attempts" at login | Five wrong passwords lock that login for 15 minutes. A data reset also clears it |

## How it is built

```mermaid
flowchart LR
    B[Browser<br/>React, TypeScript, Tailwind] -->|port 8080| W[web<br/>nginx]
    W -->|/api| A[api<br/>FastAPI]
    A -->|every query is limited<br/>to the user's scope| D[(db<br/>PostgreSQL 16<br/>pg_trgm, JSONB)]
    A -.->|writes messages<br/>to the outbox table| D
    K[worker<br/>sends e-mail] -->|takes messages<br/>one batch at a time| D
    K -->|SMTP| M[mailpit<br/>test inbox, port 8025]
    S[setup<br/>runs once] -->|migrations and<br/>85,000 people| D
```

| Folder | Contents |
|---|---|
| `backend/app/scope.py` | The one place that decides which people a user may touch |
| `backend/app/routers/` | The API, one file per area |
| `backend/app/services/` | Search, smart search, export, e-mail, duplicates, import, audit |
| `backend/app/worker.py` | The e-mail sender |
| `backend/app/seed.py` | Generates the demo data |
| `backend/alembic/` | Database migrations |
| `backend/tests/` | Automated tests, against a real PostgreSQL |
| `frontend/src/` | The web app |
| `samples/import-example.csv` | A file with deliberate mistakes, to show the import |

### Main decisions

- **Different kinds of people, one table.** Common fields are normal columns. Fields that differ
  (CGPA for a student, licence for a driver) are in a JSONB column. Each person type lists its own
  fields as data, so a new field does not need a new table.
- **Access rules are on the server.** Every query starts from the user's scope, and a role that is
  not listed sees nothing. Asking for someone else's record returns "not found", so it does not even
  confirm that the record exists.
- **Search** uses PostgreSQL trigram indexes. Exact text is tried first; similar spellings are used
  only when a word has no exact match. Numbers and codes must match exactly.
- **Smart search uses rules, not AI.** "CSE students Coimbatore hackathon" becomes visible filters
  that the user can remove. Words it does not know stay ordinary keywords.
- **E-mail uses an outbox.** Messages are first saved in the database, with unique constraints on
  (campaign, address) and on the send request itself. A separate worker sends them and may crash and
  restart safely.
- **Duplicates.** Only people who share a phone number or birth date are compared. The score is
  0.45 × name similarity + 0.25 same phone + 0.20 same birth date + 0.10 same e-mail. Pairs from
  0.60 are shown. A person always decides; nothing is merged automatically.

### Security

- Passwords are hashed with Argon2id. The session cookie cannot be read by scripts, and the database
  stores only a hash of it.
- Requests that change data need an extra header, so other websites cannot trigger them (CSRF).
- Login attempts are limited: 5 failures in 15 minutes.
- The audit log cannot be changed or deleted through the app; a database trigger blocks it.
- Text that looks like a formula is escaped in CSV and Excel exports.
- The portal and the test inbox are reachable only from this computer. The database port is not
  published at all. To let others on a trusted network open the portal, set `WEB_BIND=0.0.0.0`.
- No secrets are in the code. The app refuses to start with the placeholder passwords.

## Measured results

Measured on 30 December 2026 in a Linux cloud container, **not on the presentation laptop**, with
85,000 people. Run the benchmark command above to get the numbers for your machine.

| Search (time for the count and one page of 25) | Matches | Median | Without indexes |
|---|---:|---:|---:|
| First page, no filter | 85,000 | 9 ms | 65 ms |
| Last page, no filter | 85,000 | 98 ms | 146 ms |
| Name: `karthik` | 441 | 8 ms | 83 ms |
| Misspelt name: `karthick` | 448 | 41 ms | 2,706 ms |
| Two misspelt words: `lavnya coimbatre` | 114 | 48 ms | 1,905 ms |
| Phone number | 1 | 5 ms | 89 ms |
| CSE students, Coimbatore, hackathon | 576 | 22 ms | 62 ms |

The slowest single search took 109 ms. The target was under 1,000 ms.

| Check | Result |
|---|---|
| Automated tests | 85 passed |
| Export 85,000 people | CSV 5 s, JSON 5 s, Excel 15 s |
| E-mail worker killed 3 times while sending 750 messages | 747 confirmed sent, 3 marked "Needs review", **no address received two copies** |
| Planted duplicates found | 850 of 850, plus 33 other pairs |

The duplicate result is on invented data whose spelling mistakes were generated by the same project.
Real data will be messier, so expect a lower rate.

## What is not included

- **No screens to manage users or organisations.** They are created by the seed.
- **A merge cannot be undone in the app.** The merged record is hidden, not deleted, and the audit
  log keeps its full contents, so a developer can restore it by hand.
- **No password reset, no single sign-on, no two-factor login.**
- **Import** takes up to 5,000 rows or 10 MB per file, and only adds people; it does not update them.
- **PDF export** takes up to 2,000 people and 10 columns. Use Excel or CSV for more.
- **An unclear e-mail needs a person.** If the worker stops at the exact moment of sending, the app
  cannot know whether the message arrived. It marks it "Needs review" instead of guessing.
- **The interface components** follow the shadcn/ui approach (Radix and Tailwind) but were written by
  hand, not generated by the shadcn tool.
- **Before real personal data is used**, it needs HTTPS (then set `COOKIE_SECURE=true`), a real mail
  provider with unsubscribe handling, backups, a security review, and a privacy review under India's
  DPDP Act.
