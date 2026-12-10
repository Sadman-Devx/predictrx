# NRB Remote Guardian: alert policy, e-mail wording, consent wording (L3.1, L3.2, L3.3)

**Status: DRAFT for clinician sign-off.** Section 1 describes what the dev branch does today (read from `apps/notifications/services.py` and `emails.py`). The clinician decides what it *should* do (section 2). No clinician has signed anything yet.

## 1. Policy table: what alerts today (L3.1)

An alert e-mail goes to a family member only when **all** of these hold: the analysis run is `completed`; the policy below says so; the family link is on, the `family_view` consent is active, the account is active and its e-mail verified; and the person opted in for **that link** (`notify_enabled`, default **off**). Access is checked again when the e-mail is sent.

| Result of the finished analysis | Event | E-mail? | Why |
|---|---|---|---|
| a finding at **major** | `family_attention` | yes | needs review |
| a finding at **moderate** (and no major) | `family_attention` | yes | needs review (same rule as the family summary) |
| minor findings only | none | no | not worth an interruption |
| unknown / no record | none | no | "no record" is never turned into news, good or bad |
| no review-level finding, but the **same medicine appears more than once** | `family_notice` | yes | duplicate notice |
| a review-level finding **and** a duplicate | `family_attention` only | one e-mail | one event per run |
| analysis failed or not finished | none | no | only a `completed` run alerts |
| consent revoked, link off, e-mail unverified, person did not opt in | none | no | access rule |
| scan ready / scan failed / analysis ready | staff notifications only | never to family | |
| class overlap (Phase 2, not built) | none | no | Lead decision D6, clinician to confirm |

Alert-fatigue limits already in the code:
- **one alert per (run, link, event)**: a re-run of the task cannot send twice;
- **daily cap per recipient**: `FAMILY_EMAIL_DAILY_CAP`, default 3, counted in the recipient's own calendar day (`User.timezone`); `0` = no family e-mail at all; if the counter store fails, no mail is sent;
- **both events use the same e-mail text**, so the message itself does not say how serious it is;
- **no automatic retry** of a failed send (a retry could send twice).

### 2. Questions for the clinician (not decided, not assumed)

| # | Question | Today | Clinician's decision |
|---|---|---|---|
| Q1 | Should a **moderate** finding alert the family, or only major? | moderate and major | PENDING |
| Q2 | Should a **duplicate-only** list alert the family? | yes (`family_notice`) | PENDING |
| Q3 | Should a **possible duplicate** (unverified brand mapping, `duplicate-therapy-rule-spec.md` §5) alert? Today every brand row is unverified, so brand-based duplicates would alert often. Each duplicate group now carries `certainty`, so changing this is a small code change once decided; today the alert ignores it | alerts on any duplicate | PENDING |
| Q4 | Is a cap of 3 a day right? Should several events in a day be one digest instead? (a digest is not built) | 3 per day, no digest | PENDING |
| Q5 | Should a revoked or switched-off alert be confirmed to the person who turned it off? | no message | PENDING |

### 3. Sign-off (policy)

| Name | Role | Date | Decision on Q1 to Q5 |
|---|---|---|---|
| PENDING | clinician | | |

---

## 4. E-mail wording (L3.2)

Requirement: **no medicine name**, and "sign in to the app to see it". The text below is exactly what `emails.py` sends today; this update changes nothing in it. The mail also carries no patient code, no patient name, no severity and no count by construction; `test_family_alerts.py` checks that it contains no medicine name, patient code or severity word.

| | EN | BN |
|---|---|---|
| Subject | `PredictRx: there is an update` | `PredictRx: নতুন আপডেট আছে` |
| Body | `Hello{ name},` / `There is a new update on a family summary you can view on PredictRx. Please sign in to see it:` / `{link}` / `This email does not contain any health details. If you were not expecting it, you can ignore it.` | `হ্যালো{ name},` / `PredictRx-এ আপনি যে পারিবারিক সারসংক্ষেপ দেখতে পারেন, তাতে একটি নতুন আপডেট এসেছে। দেখতে সাইন ইন করুন:` / `{link}` / `এই ইমেইলে কোনো স্বাস্থ্য-তথ্য নেই। আপনি এটি আশা না করে থাকলে উপেক্ষা করুন।` |

`{ name}` is the **recipient's own** display name, if they set one. `{link}` is the family page of the web app. Language = the recipient's `preferred_language`.

Checklist for the clinician: no medicine name ✔ (by construction) · no condition · no severity · no count · no patient identifier · tells the reader to sign in ✔ · does not say what the update is ✔.

| Name | Role | Date | Decision (approved / changed / rejected) | Changed wording |
|---|---|---|---|---|
| PENDING | clinician | | | |

---

## 5. Consent wording update (L3.3)

Goal: the `family_view` consent text must tell the person that a short alert e-mail can also be sent, and that it is **off by default**. The switch itself already exists and already defaults to off: `FamilyLink.notify_enabled`, set per family member, with its own confirmation ("the person agreed", `family.links.notify.consent`).

Changed in this update (wording only; no new consent scope, no new field):

| Where | EN | BN |
|---|---|---|
| Consent form hint (`consent.scope.family_view.hint`, was "Lets a linked family member see a plain summary.") | Lets a linked family member see a plain read-only summary. It can also allow a short alert email without health details; that email is off by default and is turned on separately for each person. | যুক্ত করা পরিবারের সদস্যকে সহজ, শুধু-পড়ার সারসংক্ষেপ দেখার অনুমতি দেয়। স্বাস্থ্য-তথ্য ছাড়া একটি ছোট অ্যালার্ট ইমেইলও পাঠানো যেতে পারে; এটি ডিফল্টে বন্ধ থাকে এবং প্রতিটি ব্যক্তির জন্য আলাদাভাবে চালু করতে হয়। |
| Consent banner purpose (`consent_banner.py`, `family_view`) | Lets linked family members see a read-only summary. A short alert email without health details can also be sent to them; it is off by default. | লিঙ্ক করা পরিবারের সদস্যকে শুধু-পড়ার সারসংক্ষেপ দেখতে দেয়। স্বাস্থ্য-তথ্য ছাড়া একটি ছোট অ্যালার্ট ইমেইলও পাঠানো যেতে পারে; এটি ডিফল্টে বন্ধ। |

Observation, not changed here: the per-link confirmation (`family.links.notify.consent`) and hint say the e-mail is sent "when a new analysis needs attention", but a duplicate-only result also sends one (`family_notice`, Q2). If the clinician keeps Q2 as "yes", that line should say so; if not, the policy changes instead.

What this does **not** do: it does not turn any alert on, add any consent record or widen who can see what. Consents recorded earlier were given under the old wording. They stay valid, and **no alert e-mail is sent to anyone unless that link's own switch is on**, which needs its own confirmation. So the new wording does not reach back and widen an old consent.

| Name | Role | Date | Decision |
|---|---|---|---|
| PENDING | clinician / consent owner | | |
