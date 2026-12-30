# Demo guide

## Before the client arrives

1. Start the app at least 30 minutes early: `docker compose up -d`, then `docker compose ps`. The
   services `api`, `db` and `mailpit` should say "healthy". `setup` stops by itself; that is correct.
2. Reset the data, so that counts match this guide:
   `docker compose run --rm setup python -m app.seed --reset`
3. Empty the test inbox: open http://localhost:8025 and choose **Delete all**.
4. Run the setup script again to see the passwords. **Do this before you share your screen.**
5. Sign in to two windows, because one browser window holds one login:
   - normal window: `superadmin@example.com`
   - private window: `orgadmin@example.com`
6. Keep http://localhost:8025 open in a third tab.

Some counts depend on the date the data was created, so yours may differ slightly. If you rehearse,
reset again (step 2): the app remembers who already received a message.

## Five-minute walkthrough

### 0:00 – The problem and the dashboard (super admin)

> "Every school, college and company keeps its own list. This is one register for the whole
> district: 85,000 people. All of it is invented data."

Show the total, people by type, and activities per month.

### 0:40 – Search (super admin, **People**)

1. Search `karthick coimbatore`. The data has *Karthik*, without the c.
   > "No exact match, so it shows similar spellings, and it says so. 121 people, in a few hundredths
   > of a second."
2. Search `CSE students Coimbatore hackathon`.
   > "It understood department, person type, city and activity. Each one is a filter that I can remove.
   > These are fixed rules, not AI, so the same words always give the same result."

   About 576 people. Click a name to show the profile and activity timeline.

### 1:40 – Access control (organisation admin, private window)

1. Open **People**. Only one college is there: about 2,054 people, not 85,000.
2. Search `CSE students Coimbatore hackathon` again: about 20 people instead of 576.
   > "Same search, different person, different result. The server enforces this, not only the screen."

### 2:20 – E-mail that does not send twice (organisation admin)

1. With those 20 people on screen, click **E-mail**. Subject: `Hackathon finals on Friday`.
2. Click **Preview**: 20 selected, 1 without an address, 19 will be sent.
3. Click **Send**. Double-click it on purpose. There is still one campaign: 19 of 19 sent.
4. Show the 19 messages in Mailpit.
5. Go back to **People**, repeat the search, and preview the same subject and message again.
   > "19 already received this message, so it will send to zero."

### 3:20 – Duplicates (organisation admin, **Duplicates**)

1. Click **Compare** on the first pair: *Prakash Mohanraj* and *Prakas Mohanraj*.
   > "Same phone, same birth date, same e-mail, one letter missing. A person decides; the system never
   > merges by itself."
2. Click the values to keep, then **Merge**.

### 4:00 – Import and export (organisation admin)

1. **Import**: choose `samples/import-example.csv`.
   > "2 of 5 rows are good. For the others it gives the row, the column and the reason. Nothing is
   > saved until I confirm."
2. **People** → **Export**: show Excel, CSV, PDF and JSON, and the choice of columns.

### 4:40 – Audit log (organisation admin, **Audit log**)

> "The merge, the e-mail and the sign-ins are all here, with who and when. Nobody can edit this list
> in the app, not even the super admin."

**If you have only three minutes**, skip import and export.
**If you have extra time**, sign in as `viewer@example.com`: phone numbers and birth dates are masked,
and there is no menu for e-mail, duplicates or import.

## Likely questions

**Is this real people's data?**
No. A program invented all of it. E-mail addresses use `example.com`, a domain reserved for examples,
and phone numbers start with 555. There are no Aadhaar or PAN numbers.

**Can one college see another college's data?**
No. Every query on the server is limited to the user's scope. Even if someone types another person's
address into the browser, the answer is "not found". Automated tests check this for each role.

**How fast is it with more people?**
With 85,000 people the slowest search we measured took about a tenth of a second on our test machine.
We have not tested a million. The indexes should help there too, but we would measure before promising.

**What if the server crashes while sending e-mail?**
We tested it: we killed the sender three times during 750 messages. No one received two copies. Three
messages were interrupted at the moment of sending, so the app marked them "Needs review" and did not
guess.

**So can you guarantee that nobody ever gets a message twice?**
The system never sends a second copy by itself. For a "Needs review" message, a person can choose
"Send again", and that one could arrive twice. No e-mail system can remove that last doubt completely.

**Did it really send e-mails?**
No. They go to a test inbox on this computer. For real use we would connect a mail provider and add
unsubscribe handling.

**Does it use AI?**
No. Search uses fixed rules, and duplicates use a formula that we can show you. So results can be
explained, and no data goes to an outside company.

**How accurate is the duplicate detection?**
It found all 850 duplicates that we planted in the test data. Real data is messier, so expect a lower
rate. It misses people whose phone number and birth date both differ, because only people who share
one of them are compared.

**What if someone merges two people by mistake?**
There is no undo button yet. The other record is hidden, not deleted, and the audit log keeps its full
contents and every value that changed. So a technician can restore it by hand. An undo button would be
a sensible next step.

**Can we load our existing Excel files?**
Yes, `.xlsx` and `.csv`, up to 5,000 rows per file, using the template on the Import page. It adds new
people; it does not update existing ones.

**Can we add our own fields or person types?**
The database is designed for it: fields are stored as data for each person type. There is no screen
for it yet, so today a developer does it.

**How do we add users?**
There is no user screen yet; the demo has four fixed accounts. It would be one of the first things to
build next.

**Is it ready for real use?**
It is a working demo, not a finished product. Before real data it needs HTTPS, user management,
backups, a real mail provider, a security review and a privacy review (DPDP Act).

**Where would it run?**
Anywhere that runs Docker: your own server or a cloud in India. The data stays in your database.

**Two people edit the same record. Who wins?**
Nobody silently. The second person sees what the first one changed and chooses.

## If something fails during the demo

| Problem | Do this |
|---|---|
| Page does not load | `docker compose ps`, then `docker compose up -d` |
| Message says "0 will send" on the first try | It was sent in a rehearsal. Change the subject |
| "Too many attempts" at login | Use another demo account, or reset the data |
| E-mails stay in "Queued" | `docker compose restart worker`. This is also a good demo: it continues without duplicates |
