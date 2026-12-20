# NRB advisor / family pilot of the alert e-mail (L3.4)

**Not run. No participant has been recruited and no result exists.** This file is the protocol and the log template. A line about a pilot goes into any document, deck or portal answer **only after the real session happened** and the log holds it (`rule.md` §7: never fake a collaboration, never invent a metric).

## Goal
With 2 or 3 real, consenting families (or an NRB advisor acting as the family member), find out: (1) how long the alert takes to reach the family member, (2) whether they understand the e-mail and what they do next, (3) whether the number of e-mails is acceptable.

## Who
- 2 to 3 family members who agree, in writing or in a recorded message, after reading section 3. The target is 2 to 3; **write the real number**, even if it is 1 or 0.
- An NRB advisor takes part as a participant or adviser only if they actually agreed. Name them in the record as they wish (or by role). Do not describe any contribution they did not make.

## Decision needed before the first session (Lead / supervisor; not assumed here)
Which patient data does the pilot use? `rule.md` §3 says: synthetic or explicitly consented cases only. Choose one and write it down in the log header:
- **(a) A synthetic patient** created by the team (e.g. with `manage.py seed_demo`); the family member only tests the alert and the family page. Lowest risk.
- **(b) A real patient who consented**, with their own written consent for the family view and for the alert e-mail.

## What the participant is told (section 3 checklist)
- This is a student prototype, not a certified medical product, not clinically validated, decision support only.
- The alert e-mail says only that there is an update; it never says what it is. They must sign in to see details.
- The e-mail is off until they (and the patient) turn it on for their link; they can turn it off or revoke at any time.
- What the team records (the log columns below), where it is kept, and that it is reported without their name unless they agree.
- They may stop at any time.

## Procedure
1. Set up: family account, verified e-mail, `family_view` consent, link, alert e-mail **turned on only after the participant agrees** (the per-link confirmation). Set the participant's time zone in their profile (`User.timezone`; London for a London participant).
2. Run an analysis whose result triggers an alert (the policy is in `family-alerts.md`). Note: a list with only one distinct drug cannot be analysed; use a list with at least two distinct drugs.
3. Record the four times below, **all in UTC** (write the zone if the source shows local time). Use one clock for the team.
4. Ask the participant, right after: what did the e-mail tell you? what would you do? did you sign in? was it clear? Record the words they use.
5. Repeat on another day for a second alert (to see the daily cap and repeat behaviour), if they agree.

## Latency: what can be measured today
There is **no "sent at" field** in the database. The measurable points are:

| Point | Source |
|---|---|
| `T0` analysis finished | `AnalysisRun.finished_at` |
| `T1` alert created | `Notification.created_at` (event `family_attention` or `family_notice`) |
| `T2` e-mail received | the message's received time in the participant's mailbox (header), recorded by the participant or tester |
| `T3` family page opened | recorded by the participant or tester (no field stores it) |

Report `T1-T0`, `T2-T0` and `T3-T2` per alert, as a list with n. State that `T2`, `T3` are hand-recorded and depend on mail delivery and clocks. With 2 to 3 families this is a handful of observations: show them all, do not average them into a claim.

## Feedback questions (ask in the participant's language; record answers verbatim)
1. After reading the e-mail, what do you think it means?
2. What did you do next? (nothing / signed in / called someone / other)
3. Was anything unclear or worrying about the wording?
4. Was the number of e-mails right? (too few / right / too many)
5. Would you want it on for a real family member? Why?

## Claim register (fill only from real sessions)
| Claim we may want to make | Real basis (log row, date) | Allowed? |
|---|---|---|
| "N families tried the alert e-mail" | PENDING | only with the real N |
| "An NRB advisor took part" | PENDING | only if they did, in the role they had |

## Status
| Step | Done? |
|---|---|
| Data option (a or b) decided | PENDING |
| Participants agreed (real count) | PENDING |
| Sessions held | PENDING |
| Log checked | PENDING |
