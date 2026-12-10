# Pharmacy pilot plan: KPIs, outreach, pricing structure (L2.4)

**Status: DRAFT. No pharmacy has been contacted and no pilot has run.** Nothing below is a result. The two CSV files in this folder are empty templates; keep the filled copies outside git (they hold contacts and prices).

## 1. KPI definitions (what is counted, exactly)

All KPIs come from `CounterCheck` (numbers only). Period = a stated number of days, always printed with the KPI.

| KPI | Definition | Source field | Note |
|---|---|---|---|
| Check count | number of `CounterCheck` rows in the period | `checks` in `GET /api/counter/summary/` (admin) | the number of presses of Check, not of customers |
| Active days | days with at least one check | `by_day` | |
| Checks per active day | check count / active days | derived | |
| Active staff | distinct staff accounts that ran a check | `distinct_users` | one account per person; shared logins make it meaningless |
| **Flagged rate** | checks with **(at least one interaction record found) OR (a repeated generic)** / check count | `checks_flagged` (`n_pairs > 0` or `duplicate = true`) | see 1.1 |
| Interaction rate | checks with at least one record found / check count | `checks_with_pairs_found` | |
| Repeat rate | checks with a repeated generic / check count | `checks_with_duplicate` | |
| No-record rate | checks where no pair had a record / check count | `by_severity.no_record` | "no record" is not "safe" |
| Server time | average and maximum milliseconds of the computation | `avg_ms`, `max_ms` | server side only, not what the pharmacist experiences |
| Medicines per check | average `n_meds` | `avg_medicines` | |

### 1.1 "Flagged"
The summary endpoints now return `checks_flagged` (counted once per check). The interaction count and the repeat count overlap, so their sum is **not** "flagged". The same number from a read-only query:

```python
from datetime import timedelta
from django.db.models import Count, Q
from django.utils import timezone
from apps.counter.models import CounterCheck

since = timezone.now() - timedelta(days=30)   # use the real pilot period
qs = CounterCheck.objects.filter(created_at__gte=since)
print(qs.aggregate(checks=Count("id"), flagged=Count("id", filter=Q(n_pairs__gt=0) | Q(duplicate=True))))
```

### 1.2 What these KPIs do NOT show
Accuracy, clinical benefit, errors prevented, time saved, or whether anyone changed what they did. A high flagged rate can mean good coverage or noisy output; read it next to the pharmacist user test (`counter-user-test-protocol.md`) and pharmacist comments. Time saved and errors found come only from that test and from a short pharmacist survey, never from these counters.
Always print n (check count) with every rate. With a small n, show the counts, not only the percentage.

## 2. Outreach to 2 or 3 pharmacies

Target: 2 to 3 pharmacies, as the task says. Not decided by this document: which pharmacies, how long the pilot runs, who inside each pharmacy takes part (`<FILL>`).

Steps:
1. Pick candidates (a pharmacist the team can reach). Log each in `pharmacy-outreach-tracker.csv` (use a pharmacy code, not a real name, in anything that goes to git).
2. First contact with the draft below. Record the date and the reply as it is.
3. Before any use: the pharmacist reads the limits (section 2.2) and agrees to take part. Record yes/no.
4. One staff account per person (`seed`-style demo accounts are not for a real pharmacy).
5. Weekly check: counts only. No medicine names are kept by the tool; do not ask staff to send customer lists.

### 2.1 Draft first message (for the team to adapt; PENDING review by the Lead)
EN: "We are students building PredictRx, a prototype that helps a pharmacist check a list of medicines against public interaction data and spot a medicine entered twice. It is a free prototype, not a certified medical product, and the final decision always stays with the pharmacist. It keeps no customer information. Could we show it to you for 15 minutes and, if you agree, try it at your counter for a few weeks?"

BN: "আমরা শিক্ষার্থী, PredictRx নামে একটি প্রোটোটাইপ বানাচ্ছি। এটি ফার্মাসিস্টকে ওষুধের তালিকা প্রকাশ্য ইন্টারঅ্যাকশন তথ্যের সঙ্গে মিলিয়ে দেখতে এবং একই ওষুধ দুইবার লেখা হলে ধরতে সাহায্য করে। এটি বিনামূল্যের প্রোটোটাইপ, প্রত্যয়িত চিকিৎসা-পণ্য নয়, আর চূড়ান্ত সিদ্ধান্ত সবসময় ফার্মাসিস্টের। এটি কোনো গ্রাহকের তথ্য রাখে না। আমরা কি ১৫ মিনিট আপনাকে এটি দেখাতে পারি, আর আপনি রাজি হলে কয়েক সপ্তাহ আপনার কাউন্টারে ব্যবহার করে দেখতে পারি?"

Do not say or imply: validated, approved, accurate, "safe", saves time, errors prevented, or that anyone endorsed it.

### 2.2 Limits the pharmacy must hear (all from the code and docs)
Public interaction data is incomplete and US/China-centric; "no record" does not mean safe; brand mappings are unverified drafts; combination products and other forms of one medicine may not be matched; no doses are assessed; decision support only.

## 3. Pricing sheet

`pricing-sheet-template.csv` lists cost lines with **empty prices**. The team fills them from its own real costs; this document invents no number.

**Gate before any price is quoted:** DDInter, a source of the interaction data, is non-commercial (CC BY-NC-SA 4.0 per its terms; `rule.md` §6, `model-card.md` §3). While it is in the data path, do not charge for the product and do not call it ready for sale. Options to decide with the supervisor (not decided here): run the pilot free and clearly as a prototype; get written permission or a licensed source; replace the source. Verify the current DDInter terms on its own site.

Cost facts that are true of the code: the counter check uses **no AI model** (database only), so it has no per-check model cost; the family alert e-mail costs e-mail sending; hosting is the server the team already runs.

## 4. Status

| Step | Done? |
|---|---|
| KPI definitions agreed with the Lead | PENDING |
| Pilot period and size decided | PENDING |
| Pharmacies contacted (real count) | PENDING |
| Data-licence question settled before any price | PENDING |
