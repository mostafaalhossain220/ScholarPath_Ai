# ScholarPath AI: User Guide

This guide is for students using ScholarPath AI to find fully funded Master's scholarships and funded PhD positions.

> ScholarPath AI is a decision-support tool. It does **not** predict admission or funding, and it does not apply on your behalf. Always confirm details on the official provider page before applying.

---

## 1. Create an account and log in

1. Open the site and click **Create account**.
2. Enter your name, email and a password (at least 8 characters, with at least one letter and one number), then confirm it.
3. Log in with the same email and password. Use the account menu (top right) to log out.

Your password is stored only as a secure hash.

**Forgot your password?** On the log-in screen click **Forgot Password?**, enter your email and open the link you receive. The link works for 30 minutes. This needs email to be set up on the server.

## 2. Fill in your academic profile

Open **My profile** from the account menu. The more fields you fill in, the better your matches and eligibility checks.

| Field | Example | Used for |
|---|---|---|
| Current / last degree | Bachelor's | Your background |
| Graduation status | Final year | Your background |
| Language test status | Test taken | Your background |
| CGPA (4.0 scale) | 3.60 | CGPA requirement check |
| IELTS | 7.0 | Language requirement check |
| Target degree | Master's / PhD | Degree-level check and matching |
| Field of study | Computer Science | Matching |
| Preferred countries | Germany, Netherlands | Matching |
| Funding need | Full funding | Matching |
| Research interests | machine learning, NLP | Matching and PhD research fit |
| Skills | Python, PyTorch | Matching and PhD research fit |

You can also use **CV upload** to fill in the profile from a PDF, DOCX or TXT CV. Always review the extracted values before saving them.

## 3. Dashboard

After logging in, the **Dashboard** shows:
- how complete your profile is,
- how many opportunities could match you,
- how many items you are tracking,
- deadlines in the next 60 days,
- your top picks.

## 4. Browse and search opportunities

Open **Opportunities**. Search by keyword and filter by degree, country, field, funding and deadline. The funding filter has three options: **Any**, **Fully funded**, and **Funding details listed** (only opportunities whose funding is described). Each card shows the provider, funding, deadline, source website and last-checked date.

## 5. AI matches

Open **Find matches** to see opportunities ranked for your profile. Each result shows:
- a match score (how relevant the opportunity is, **not** your chance of admission),
- the main reasons it was recommended,
- supporting evidence sentences from the official text, with a source link,
- for PhD positions, a **research fit** summary.

### AI Evidence Assistant

At the bottom of the matches page you can ask a question, for example *What are the IELTS and CGPA requirements?* You can limit it to one opportunity. The answer cites numbered source passages with links. If it says **Manual Review Required**, some numbers could not be confirmed in the sources. Always check the official page.

## 6. Opportunity details: eligibility and evidence

Click an opportunity to open its detail page. You will see:

- **Eligibility check:** each requirement (degree level, CGPA, IELTS) is marked as:
  - ✅ **Satisfied:** your profile meets it.
  - ❌ **Not satisfied:** your profile does not meet it.
  - ❔ **Unclear:** your profile is missing this information.
  - ➖ **Not provided:** the opportunity does not state this requirement.
- **Official requirements (evidence):** the requirement text collected from the official page, the source URL and the last-checked date.
- **PhD research fit** (PhD positions only): shared research words, your skills that appear in the project text and the most related project sentences.
- **Official page monitoring:** the last automatic check and any detected changes.

Other conditions, such as nationality, work experience and documents, appear only in the official text. Read it carefully.

## 7. Save and track opportunities

Click **Save to my tracker** on an opportunity to add it to **Tracker**. In the tracker you can:
- set the status (saved, preparing, applied, dropped),
- write notes,
- filter by status,
- remove items,
- switch **Tracking on / off** for each item. When it is off you get no change emails for that item; changes made while it was off are not emailed later. The changes are still listed on **Updates**.

Each tracked item also shows when its official page was last checked. If the monitoring found changes, it shows a **"N changes detected"** badge. Click the badge to see the changes on the detail page.

### Application checklist

Each opportunity page has an **Apply** section with a checklist of documents to prepare. Tick items as you finish them; your progress is saved. Use **Start my application** and **I have applied** to update the tracker status. You still apply on the official site.

## 8. Updates and email alerts

- **Updates** lists changes detected on the official pages of opportunities you saved, such as changes to the deadline, eligibility, funding or status.
- **Alerts** (in the navbar) lets you switch on email alerts:
  - **Changes on opportunities I saved:** choose which kinds of changes to hear about.
  - **New opportunities that match my profile:** only opportunities added after you switch this on. This needs a filled profile.
  - **Send a test email:** checks that email delivery works.

- **How often:** *as soon as changes are found* (after each check) or a **weekly digest** (at most one email every 7 days).

Alerts arrive as one digest email, and the same item is never sent twice. Detected changes are automatic, so always confirm them on the official page.

## University directory

**Universities** lists universities by country with their official websites. It is a directory, not a scholarship list.

## 9. Light and night mode

Use the theme toggle in the navbar to switch between light and night mode. Animations are reduced if your system has "reduce motion" turned on.

## 10. Privacy

Only the information needed for matching is collected. Your profile is never shown to other users. Your email is used only for your account and the alerts you choose.

## Troubleshooting

| Problem | What to do |
|---|---|
| "Find matches" is missing from the navbar | The matching module could not load on this server. Ask the administrator to install the requirements. |
| Eligibility shows "Unclear" | Fill in the missing field (CGPA, IELTS or target degree) in My profile. |
| No PhD research fit is shown | Add research interests to your profile. Some projects have no description to compare with. |
| The AI assistant says Ollama is not reachable | The local AI model is not running on the server. Matches and eligibility checks still work. |
| No test email arrives | Email alerts need SMTP settings on the server. Check your spam folder. |
