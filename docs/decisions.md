# Decisions Log

A running record of decisions made during the build, with attribution and date.
Future-Claude and future-Henry should read this before changing anything in `deluge/config.dg`.

---

## 2026-05-15 — Dustin (Service Desk)

### Forecast vs Actuals must stay on separate systems

> "When calculating the forecast, you would use Forecast Scheduled, which is not hard data. It is an estimation of how long they SHOULD be clocked in based on what they've been scheduled for at that time. The Lagging Utilization report uses actual hard data from the time card. They are two different systems, and should remain that way for accurate data."

**Implication:** Forecast pulls scheduled hours from Zoho CRM Events. Actuals pull clocked hours from iSolved. No shared "hours" source. Encoded as a code-level separation in `config.dg` — distinct FORECAST and ACTUALS sections.

### iSolved is the timecard source

> "It is done in the same way as the forecast, with minor exceptions: we filter the dates differently because it's reading from different weeks. iSolved provides hours worked, and we don't estimate drive times."

**Implication:** iSolved API is the Hours Worked source for the lagging report. Three deltas vs the forecast:
1. Date window: 2 weeks back, not 1 week forward
2. Hours Worked source: iSolved API, not CRM-derived scheduled hours
3. No 30-min drive-time adder (forecast estimates, actuals doesn't)

Dominion Payroll has no known public API per Dustin; McKenzie is investigating broader timecard automation but it's not required — iSolved (the HCM behind Dominion's Manager View) has its own API.

### Actual Utilization formula

> "That formula is this `=SUM(Hours Billed/Hours Paid)`. It's essentially taking the value of hours billed and dividing by hours paid. So in the spreadsheet it may look like `=SUM(H6/K6)` for example."

**Implication:** `actual_utilization = hours_billed / actual_hours_paid`.

### OT paid at time-and-a-half — verified from spreadsheet

Read of the live spreadsheet on 2026-05-15 confirmed: `actual_hours_paid = hours_worked + (ot * 1.5)`.

Verified examples:
- Grant: Hours Worked 40, OT 2.88, Actual Hours Paid 44.32 → 40 + 2.88 × 1.5 = 44.32 ✓
- Stephen: Hours Worked 40, OT 3.92, Actual Hours Paid 45.88 → 40 + 3.92 × 1.5 = 45.88 ✓
- Josh (no OT): Hours Worked 35.57, OT blank, Actual Hours Paid 35.57 ✓

Earlier draft used `actual_hours_paid = hours_worked + ot` (no multiplier), which would have under-stated paid hours and over-stated utilization for any tech with OT. Corrected before any code was written. Encoded as `OT_PAY_MULTIPLIER = 1.5` in config so a future change (e.g., double-time on holidays) is a one-file edit.

### Company utilization target = 62.5%

From Dustin's spreadsheet email lead-in: "Congrats to ... for hitting our 62.5% utilization goal." Encoded as `COMPANY_UTILIZATION_TARGET = 0.625` and used to drive the congrats-list in the email template.

### Per-tech sort order = descending by Actual Utilization

Matches Dustin's spreadsheet convention. Encoded as the default sort in both forecast and actuals email templates.

---

## 2026-05-13 — Stacy (COO) and Dustin

### Trip-charge math handled upstream by `Duration_Hours_per_tech`

`Duration (Man Hrs)` is a computed CRM field that pre-splits hours per technician on multi-tech jobs. The SOP's "trip charge × 2 for solo / × 1 per tech for paired" rule is irrelevant — we sum the field directly. Field display name confirmed as "Duration (Man Hrs)"; API name likely `Duration_Man_Hrs` (TODO verify with inspector script).

### `Technician_2` field exists for paired-tech jobs

Use `Technician_1` (= Owner) OR `Technician_2` as the filter when summing per-tech hours. No reconstruction of pairings needed.

### Active technician filtering required

Terminated techs linger in Zoho for ~a few days post-termination so their future events can be rescheduled. Filter on an explicit `Active` flag, not roster presence. If the field doesn't exist yet, Stacy will add it before go-live.

### PTO is fully excluded from forecast

> "Time off (PTO and otherwise) is not factored into the forecast at all. The forecast is based purely on scheduled jobs and clocked time."

Training counts as worked hours. Training-driven OT gets flagged in the email.

---

## 2026-05-15 — Henry (Sponsor)

### Build approach

- **Repo role:** Deluge source mirror + Python test harness + fixtures + docs (this repo).
- **Verification gaps:** Build with assumed field names behind `config.dg` constants; swap at deploy.
- **Zoho access:** Production read-only credentials coming separately from Henry.
- **Session scope:** Forecast Phases 1–3 (math → output → scheduled parallel run), then lagging Phase 4 (iSolved-integrated).
- **Parallel-run TO list:** `henry@getlivewire.com` only, until math matches Dustin's for 2 consecutive weeks.
- **Failure alert TO:** `henry@getlivewire.com`.
- **Sender:** `henry@getlivewire.com` (placeholder — swap to dedicated bot address at cutover).
- **Brand styling:** brand guide URL at `claude.ai/design/p/9c200e29-8f70-4513-82bc-21936e70fd35`; restyle email template before Phase 2 ships.
- **Test harness:** Python 3 + pytest, stdlib only.

### Email and prose conventions

- No em dashes.
- No Oxford commas.
- Unicode bold for emphasis in email body (not Markdown asterisks).
- Whitelist event types — never blacklist.

---

## 2026-05-18 — CRM Inspector Run

First successful read of live CRM. Confirmed field shape; documented in
`docs/field_mapping.md`. Highlights of what changed vs. assumption:

### Confirmed
- `Duration_Man_Hrs` API name ✓ (matches assumption)
- Active flag exists ✓ (`users.status == "active"`)
- No custom Technicians module — built-in users endpoint is the only roster source

### Changed from spec assumptions
- **Technician 2 field's API name is `Helper1`**, not `Technician_2`. It's a free
  picklist of name strings, not a user lookup — paired-tech filtering compares
  by name, not ID.
- **Event_Status, not Status.** And the picklist has no "Cancelled" value —
  spec's `Status != Cancelled` rule has no direct map. See open items below.
- **Event_Type has 22 used values, not 3.** "Billable / Non-Billable / Training"
  was a simplification. Real categorization tracked in `config.dg` EVENT_TYPES_*
  lists, with TODOs for Dustin to confirm the ambiguous ones.
- **Trip_Charge is a numeric picklist** (`1`/`2`/`3`/`4`), not boolean. `null` or
  `"-None-"` means no trip charge.

### Open items surfaced by the inspector
1. **Event_Type categorization** — RESOLVED, see Dustin 2026-05-18 below.
2. **Cancellation tracking** — RESOLVED, see Dustin 2026-05-18 below.
3. **Technician identification** — still open, pending Stacy.

## 2026-05-18 — Dustin (Event_Type categorization + rules)

### Cancellation tracking — no status filter needed

> "Cancelled events are usually just set to 'incomplete - Job not ready' and we
> change the time to be 1 minute. We can't just delete them because zoho starts
> being weird on reporting so we leave them there, adjust their times, and mark
> them incomplete - job not ready, then put in the 'ActionTaken (office only)'
> field that the job was cancelled or rescheduled."

**Implication:** the math needs NO status filter. A cancelled event has a
1-minute duration (~0.017 hr), so it self-neutralizes when Duration_Man_Hrs is
summed. "Incomplete - Job Not Ready" is also a valid status for genuinely-not-
ready jobs, so it must never be blanket-filtered. The auto-Notes feature can
detect cancellations heuristically: status "Incomplete - Job Not Ready" + a
duration under CANCELLED_EVENT_MAX_HOURS (0.1 hr).

### 30-minute drive-time adder — on-site, no trip charge

> "It applies to all events without trip charges, but is only counted when a
> technician goes to an actual customer site. If they have a meeting/training
> at the shop it isn't counted, so location matters."

**Implication:** the 0.5 hr adder applies per event where the event has no trip
charge AND its Event_Type is on-site (customer location). config.dg
EVENT_TYPES_ONSITE = billable jobs + warranty/punchout. Shop-based types
(Training, Meeting, Project Management) get no adder.

### Scheduled Off — excluded

> "Scheduled off just means the tech isn't working that day ... it probably
> doesn't need to consider it."

**Implication:** "Scheduled Off" is in EVENT_TYPES_EXCLUDED — contributes no
hours.

### Event types confirmed NOT in use

Dustin: Remote Support (Parasol), Sub Contractor Finish-Out, Discovery -
Prepaid, Remote Assistance — all unused. Removed from the billable whitelist.
If one appears it falls through to "unknown" and the email flags it.

**Retrofit** — Dustin says it "shouldn't be used" (work is really a Finish-Out
or Service) but Brian M used it this week. Kept billable so the hours are not
lost; the email flags it so Dustin can correct the source record.

**Service Location** — Dustin: an event type he uses to block online booking
and keep it off reports. "Not billable and shouldn't be considered in the
calculations at all." Added to EVENT_TYPES_EXCLUDED.

### In-House Electrical — RESOLVED 2026-05-19

Dustin: "In House Electrical works the same way as service payment required.
It is billable time." Added to EVENT_TYPES_BILLABLE and EVENT_TYPES_ONSITE.
All 22 used Event_Type values are now categorized.

## 2026-05-19 — Sheet-derived corrections

Read the live "Billable Hours Reporting (Utilization)" Google Sheet directly
(Henry has editor access, the Drive tools can read it). Two findings.

### Forecast utilization formula — spec was wrong

The spec (Section 5) said `forecast_utilization = hours_scheduled / 40`. The
sheet instead divides billable scheduled hours by a denominator. Dustin
confirmed 2026-05-19 the exact denominator:

    forecast_utilization = billable_hours_scheduled / forecast_hours

where `forecast_hours` is the within-40 portion of scheduled time
(hours_scheduled minus the OT overflow). For a tech under 40 hours,
forecast_hours equals hours_scheduled, so the under-40 sheet rows still check
out: David 17.5 / 20 = 87.50%, Grant 22.5 / 27.5 = 81.82%, Bill 30 / 32 =
93.75%, Jim 20 / 26.5 = 75.47%.

OPEN (non-blocking): no over-40 row in the new sheet format was captured
before Drive access dropped, so the exact definition of Forecast Hours when a
tech exceeds 40 is an assumption. Current code: forecast_hours =
min(hours_scheduled, 40). An alternative (forecast_hours = 40 + OT * 1.5,
mirroring Actual Hours Paid) is possible but less likely for a utilization
metric. The reference validation week has every tech under 40, so this does
not block Phase 1. Confirm with Dustin if a parallel-run week drifts.

**RESOLVED for the utilization denominator (2026-08, reconciled against
Dustin's 8/10-8/16 sheet):** dividing billable by the capped forecast_hours
put any tech at or over 40 billable hours at a false 100%+ (e.g. 50 / 40 =
125%). The live formula divides by the UNCAPPED hours_scheduled, which
bounds utilization at 100% and matches Dustin's sheet exactly — Patrick and
Thomas, the only two OT techs that week, land at 95.24%, not 100%. Under-40
rows are unchanged (hours_scheduled == forecast_hours when forecast_ot is
0), so the 2026-05-19 under-40 checks above still hold. forecast_hours
itself (= min(hours_scheduled, 40)) is unchanged and still reported as its
own column. Encoded in `generate_forecast.dg` and `forecast_math.py`
(2026-09-05: the Python mirror had kept the pre-fix denominator; now
re-synced).

Consequence: forecast utilization and actual utilization are BOTH billable-
fraction metrics, so they are directly comparable. The earlier worry about
non-comparability (capacity vs billing efficiency) was based on the spec's
wrong /40 formula. The derived worked_utilization column in actuals_math.py
is now redundant — left in place for now, candidate for removal.

### hours_scheduled is uncapped

Old tabs show "Hours Scheduled" values above 40 (45 is common), and the
utilization denominator uses that uncapped figure. So hours_scheduled is NOT
capped at 40. The 40-hour threshold only feeds forecast_ot (the overflow).
The spec's "cap hours_scheduled at 40" instruction was also wrong.

### Reference week for validation

The 10/15-10/21 tab was a stale older tab; the actual most recent forecast
is the 5/17-5/23 tab. fixtures/expected_forecast.json rebuilt from that
2026-05-21 paste, with 7 techs having usable forecast numbers (Josh B,
Jason, Patrick, Andre, Jeffrey, Thomas, Jim). Jordan excluded (0/0).

### Validation finding — Duration_Man_Hrs is TOTAL, not per-tech

The 2026-05-13 reading of Stacy's "Duration (Man Hrs) is a computed CRM
field that pre-splits hours per technician on multi-tech jobs" was
INCORRECT. Real-data evidence (2026-05-21 inspector pull):

- Event 322935002 Rough-In, Josh + Jason paired: Duration_Hrs=4.73,
  Duration_Man_Hrs=9.47 (= 4.73 × 2).
- Event 324464540 Finish-Out, Andre + Jeffrey paired: Duration_Hrs=9.63,
  Duration_Man_Hrs=19.27 (= 9.63 × 2).
- Event 319473201 Finish-Out, Patrick solo: Duration_Hrs=7.25,
  Duration_Man_Hrs=7.25 (= 7.25 × 1).

So `Duration_Man_Hrs = Duration_Hrs × tech_count`. The PER-TECH
contribution is `Duration_Hrs` (wall-clock); `Duration_Man_Hrs` is the
company-wide man-hours rollup. forecast_math.py and actuals_math.py now
sum `Duration_Hrs` per tech.

### Validation finding — "Hours Scheduled" is hand-entered

The Google Sheet shows "Coordinator to fill in green boxes" under both
the Billable Hours Scheduled and Hours Scheduled columns. Both are
hand-entered by Dustin / a coordinator each Thursday, not derived from
a formula. That explains the Patrick row (billable 10 > scheduled 9):
the manual process allows internal inconsistency. The automation will
be more rigorous (Hours Scheduled will always include Billable Hours
Scheduled + non-billable + training + adder).

### Validation finding — multi-day off-time markers

Some events are typed as Meeting / Training / Scheduled Off but span
24-120+ hours (e.g., a 24h "Meeting -Non Billable" from Sun 8pm to Mon
8pm). These are calendar blocks for unavailability that span beyond the
forecast week. The automation should pro-rate event duration to the
within-week slice rather than counting full Duration_Hrs. Open for the
next iteration.

### Validation result summary

With Duration_Hrs as the per-tech aggregator, utilization percentages
land within 3-30 points of Dustin's manual forecast for the 5/17-5/23
week. Closest: Josh B (Δ 2 pts), Jim (Δ 3 pts), Jeffrey (Δ 9 pts). The
remaining gap is the time-snapshot mismatch (Dustin forecast 5/14,
this pull was 5/21) and the multi-day-event issue above. The
methodology is sound; final tuning happens in parallel run.

### Technician identification — resolved by inference

Henry: office staff (CEO, sales, admin) do not own field events. So the
technician roster derives from the data: distinct Owner and Helper1 values on
events of real field-work types in the forecast week. No new CRM field, no
ask to Stacy. config.dg TECHNICIAN_FILTER_STRATEGY updated.

## 2026-05-26 — Phase 3 ship

Four Creator Standalone Functions live and verified end-to-end:
`generate_forecast`, `send_forecast_email`, `write_forecast_history`,
`scheduled_forecast`. Schedule "Weekly Utilization Forecast" wired in
Creator's scheduler, first run Thursday 2026-05-28 at 16:00 in IANA zone
`America/New_York`, recurring weekly, status Enabled. Schedule action is
a one-line Deluge that calls `thisapp.scheduled_forecast()`.

### `zoho.creator.createRecord` 6-arg incompatibility

Livewire's Creator tenant requires the 6-argument signature for
`zoho.creator.createRecord` (scope + connection in addition to the
owner/app/form/record args); the 4-arg form errors with
`mandatory params '6'`. Rewrote `write_forecast_history.dg` to use the
native Deluge `insert into Utilization_Forecast_History [ ... ]` syntax,
which runs in the calling function's own auth context and needs no
connection. Functionally equivalent, no scope coupling, fewer moving parts.

### Form field link name collision fix

`Training Drove OT` initially got link name `Training_Drove_OT1` (trailing
`1`) because Creator hit a collision with another field at form-creation
time. Renamed to `Training_Drove_OT` in the form designer and updated the
matching `insert into` field in `write_forecast_history.dg`. Repo doc
(`forecast_history_form_schema.md`) already used the clean name; no edit
needed.

### First successful manual run

Tuesday 2026-05-26 at 17:48:06 local. `Run_ID = 20260526174806-3066`. 7
techs scanned, 15 events consumed, 7 history records inserted (all 17
fields populated), one HTML email landed at `henry@getlivewire.com`. Used
inline OAuth in `generate_forecast.dg` (Self Client refresh token in
source), the deliberate stopgap.

### IANA timezone vs hardcoded offset — not the same thing

Creator's Schedule itself uses IANA `America/New_York`, which handles
EDT/EST automatically. The scheduler fires at 4pm local year-round
regardless of DST. Separate issue: `scheduled_forecast.dg` builds the
forecast-week ISO strings by string-concatenating `"-04:00"` directly
into the timestamps. That literal is correct in EDT (Mar-Nov) and wrong
in EST (Nov-Mar). Still a TODO; left in place this round.

## 2026-05-27 — Secret leak remediation

GitGuardian flagged the repo for two Zoho secret types (OAuth2 Keys and
Zoho API Key). Root cause: the inline-OAuth stopgap from Phase 3 left the
Self Client refresh token, client ID, and client secret hardcoded inside
the production Deluge functions and committed across many commits.

Two-part fix:

1. **Code refactor.** Both `generate_forecast.dg` and `generate_actuals.dg`
   now read OAuth credentials from Creator App Variables (Settings →
   Developer Tools → Variables) via `thisapp.Variables.ZOHO_CLIENT_ID`,
   `thisapp.Variables.ZOHO_CLIENT_SECRET`, `thisapp.Variables.ZOHO_REFRESH_TOKEN`.
   No secret in source. Henry must create those three Variables in Creator
   with the rotated values before pasting the updated functions.
2. **History scrub.** `git filter-repo --replace-text` rewrote every
   commit to redact the leaked strings, followed by force-push. Old commit
   SHAs no longer exist on the remote.

**Rotation is non-optional.** Even with the code refactor and history
scrub, anyone who pulled the repo (or saw any of the GitGuardian-style
public scanners) has the values. Old Self Client credentials must be
revoked at `api-console.zoho.com` and replaced with fresh values, which
then go into the Creator Variables.

Going forward: never inline OAuth in committed code. App Variables for
the stopgap, Custom Service Connection long-term.

## 2026-08-25 — Dustin (actuals parallel-run reconciliation, week of 8/10-8/16)

Dustin's review of the 8/24 actuals email ("I think you have this locked down
pretty well") surfaced two fixes and two accepted deltas.

### Trip charges now counted in actuals Hours Billed

> "Jason and Josh B also had trip charges that you didnt capture. Their trip
> charges were listed on their events though."

Root cause: `generate_actuals.dg` selected `Trip_Charge` but never used it —
Hours Billed only summed `Duration_Hrs` (wall-clock). The SOP says Hours
Billed comes from the Billable Report **including trip charges**. Encoded the
SOP rule directly: each trip charge is worth 2 billable hours on a solo event
and 1 billable hour per tech on a paired event ("trip charge x 2 for solo /
x 1 per tech for paired"); `Trip_Charge` is the count (picklist 1-4). Applies
to billable-type events only. Constants `TRIP_CHARGE_HOURS_SOLO` and
`TRIP_CHARGE_HOURS_PAIRED_PER_TECH` in `generate_actuals.dg` and
`event_types.py` (`trip_charge_hours()`).

Jim's missed trip charge that week was a scheduling data-entry gap (charge
not labeled on the event) — Dustin owns that process fix, not the automation.

**RESOLVED same day:** the forecast side had the same gap. The 2026-05-13
note that `Duration_Man_Hrs` "handles trip charge math upstream" was
invalidated on 2026-05-19 (`Duration_Man_Hrs = Duration_Hrs x tech_count`,
no trip math), and Dustin's 8/7 and 8/13 forecast reviews both flagged
missing trip charges. `trip_charge_hours()` is now applied in
`forecast_math.py` / `generate_forecast.dg` too; the drive-adder interplay
is unchanged (a trip charge still suppresses the 0.5 hr adder).

Guard added in the same pass: cancelled events are shrunk to a 1-minute
duration but KEEP their `Trip_Charge`, so trip hours are skipped for events
matching the cancellation heuristic (status "Incomplete - Job Not Ready"
and duration <= 0.1 hr) in both forecast and actuals. Without this a
cancelled out-of-town job would have billed its trip hours forever.

### Missing timecard is a flagged data gap, not 0% utilization

> "I think Josh Brown's time wasnt put in when your automation fired off
> because he's listed at 0% on yours which dropped your number."

Josh Brown billed 31.47 CRM hours but had no iSolved time when the run fired
(he doesn't clock in; David Hicks backfills his time to match Zoho events).
The math gave him 0% and averaged it into the company mean, dragging 64.52%
down from ~75%. New rule: billed hours > 0 with a zero timecard sets
`timecard_missing` — the row stays in the table and hour totals with
utilization rendered as a placeholder, is left out of the company mean and
congrats list (same treatment as ramp-up), gets a Notes entry and a banner
naming affected techs. Distinct from the whole-run iSolved-pending state.

### Accepted deltas (no code change)

- **Elijah in the table but out of the mean** — already matches Henry's
  2026-08-17 "let him burden the number" call combined with the ramp-up
  exclusion; Dustin excludes him entirely, which is presentation only.
- **Week boundary stays Mon-Sun** — Dustin's manual week runs Sun-Sat. Henry
  2026-08-25: keep Mon-Sun as is for now. Revisit if iSolved's payroll week
  (likely Sun-Sat) makes the OT split drift from payroll.
  **SUPERSEDED 2026-09-05** — see the week-boundary entry below.

## 2026-08-31 / 2026-09-04 — Dustin (8/17-8/23 actuals review + 9/7-9/13 forecast review)

Dustin's review of the 8/31 actuals email ("Everyone else's time looks
correct within a few tenths of a point") surfaced one bug and re-raised the
week boundary; his 9/4 forecast review pinned the same bug on the forecast
side ("Trip charges" was his entire diagnosis of the delta).

### Trip charge merged from BOTH the meeting and the potential

> "The billable report has two Trip charge fields. One is pulled from the
> meeting and one from the potential. ... Ultimately it should check both
> and if its the same, discard one result, but if its different then keep
> the positive result, because service potentials do not update the
> tripcharge field when automatically created from the meeting which is how
> Service calls are scheduled 98% of the time. Those potentials are created
> after the meeting is created, but finish out meetings are created after
> the potential is created."

This is what dropped Jim's trip charges from the 8/17-8/23 actuals: the
automation only read `Events.Trip_Charge`, and on finish-out meetings
created from a potential that field can sit blank while the potential holds
the real value (the mirror drift of the service case). Fix: both generators
now select `What_Id`, fetch `Trip_Charge` from the related Deals records,
and take the MAX of the two counts — equal values collapse to one, differing
values keep the positive one, never a sum. A trip charge from either source
also suppresses the forecast drive-time adder. Failure mode is conservative:
if the Deals query errors or the field name is wrong, the map stays empty
and the run behaves exactly as before (event-side only). Encoded in
`generate_actuals.dg`, `generate_forecast.dg`, and
`event_types.py` (`effective_trip_charge_count()`); the fetch layer merges
the potential-side value onto the event as `Potential_Trip_Charge` for the
Python mirror. The Deals-side API name `Trip_Charge` is an assumption —
verify with `deluge/inspectors/inspect_deal_trip_charge.dg` before deploy
(open item 8).

Dustin's "We may need to streamline that somehow" is the upstream fix: the
CRM automations that create service potentials from meetings (and finish-out
meetings from potentials) should copy the trip-charge field across. That
kills the drift at the source; the report-side max() stays as a safety net
(open item 9, Dustin owns the CRM automation side).

### Week boundary is now Sun-Sat (supersedes Henry 2026-08-25)

> "Also yours is still doing Monday to Sunday instead of Sunday to Saturday"

The 2026-08-25 revisit condition was effectively met: the actuals OT split
caps iSolved hours at 40 over OUR window, so a window offset from the
Sun-Sat payroll week skews OT and Actual Hours Paid, and every parallel-run
comparison against Dustin's Sun-Sat sheet carried Sunday-edge noise. Both
reports now use Sun-Sat: the Monday actuals run reports the Sun-Sat ending
9 days prior (`subDay(15)`/`subDay(9)`), the Friday forecast run targets the
upcoming Sun-Sat (`days_to_sunday = 2`). Email subjects and labels derive
from the dates, so they follow automatically. History rows keep their field
names (`Lag_Week_Start` etc.) — only the dates they carry shift.

## 2026-09-10 — Henry (distribution cutover + forecast day)

Henry: "forecast & utilization reports going to all@getlivewire.com
effective immediately" and "change delivery time of forecast to thursdays
at 4 p.m. et."

- **Distribution**: both `send_forecast_email.dg` and
  `send_actuals_email.dg` now send to `all@getlivewire.com`. Supersedes
  the Henry-only parallel-run address and Dustin's 8/28 group-list
  suggestion (PM/Leadership/Logistics, + Production for utilization).
  Failure alerts stay Henry-only.
- **Forecast day**: back to Thursday 4 PM ET (`days_to_sunday = 3`; the
  Creator schedule day flips Friday→Thursday in the schedule UI at the
  same moment). Supersedes Dustin's 2026-08-13 Friday preference; noted
  trade-off: PM scheduling may be slightly less complete on Thursdays.
- Actuals stay Monday 4 PM ET.

## 2026-09-11 — Multi-day scheduling blocks excluded and flagged

The first manual forecast for Sun 9/13-9/19 went to all@ showing 618
scheduled billable hours (Patrick 248, Thomas 270, "OT" 460). Root cause
via inspect_forecast_events: ONE event — a Rough-In ($$$) block from
9/15 8pm to 9/25 8pm, exactly 240 hours, Patrick + Thomas — a whole
project entered as a single calendar event. generate_forecast counts an
event's entire Duration_Hrs when it merely overlaps the window (pro-
rating was deliberately deferred; day-sized events never tripped it),
and helpers count too, so the block landed twice.

Rule: no real field event exceeds a double shift, so counted-type events
with Duration_Hrs > 16 (BLOCK_EVENT_MAX_HOURS) are treated as scheduling
blocks — excluded from every hour figure, trip charges, and the drive
adder, in BOTH generators and the Python mirror (is_block_event), and
listed in rollup.block_events. Both emails render a "Not counted" banner
naming each block (owner, type, span, hours) so the schedule gets fixed
at the source: these jobs need day-by-day events to count. Deliberately
NOT pro-rated or capped instead — any derived number would invent data;
under-reporting with a loud flag is honest and matches the repo's
whitelist-and-flag philosophy (Retrofit, unknown types).

Also of note: bad rows for the blown run are in Utilization Forecast
History under a run id containing "-manual-" dated 2026-09-11 — delete
them if the history feeds anything downstream.

## 2026-09-11 — Dustin (9/13-9/19 forecast review): trip credit out of Hours Scheduled

Dustin's review of the corrected 9/13-9/19 forecast: "Once that slight
bug is fixed the rest of it looks exactly the same as what I reported."
Only Jim's row diverged. Reconciliation against the window's events:
Jim's Billable 45.00 MATCHED Dustin (39 wall + 6 trip-charge credit —
the dual-field trip merge is confirmed working), but our Hours
Scheduled 53.5 / OT 13.5 vs his ~47.5-48 / 8 differed by exactly the
6 trip hours. Rule: trip charges are billable CREDIT, not time on the
schedule — they stay in Billable Hrs Sched and the utilization
numerator, and are excluded from Hours Scheduled / Forecast OT /
Forecast Hours (`billable_wall_hrs` in generate_forecast.dg,
`billable_wall_hours` in forecast_math.py). Consequence: utilization
can exceed 100% when trip credit outpaces clock time — real, not a
bug. Actuals are unaffected (Hours Worked comes from iSolved, not the
schedule; Hours Billed keeps trip credit per the SOP).

Accepted delta, no code change: Dustin's manual drive time for Jim was
5.5 vs our 6.0 — he called it rounding; our convention is a flat 0.5
per qualifying on-site no-trip event (12 events that week).

## 2026-09-18 — Henry (forecast time 4pm to 5pm; Thursday deploy gap found)

### Forecast run time moves to Thursday 5:00 PM ET

Henry's call. The day was already Thursday per his 2026-09-10 decision
above; this only shifts the hour from 4pm to 5pm. `days_to_sunday` stays
3 (the hour never affects the date math).

**Deploy gap found while making this change**: the 2026-09-18 forecast
email fired Friday 4:00 PM ET with a Mon-Sun subject, proving the
2026-09-10 Thursday + Sun-Sat changes to `scheduled_forecast.dg` and the
Creator schedule entry were never deployed. Production was still running
the pre-9/10 Friday code. Both must land together: paste current
`scheduled_forecast.dg` into Creator AND edit the schedule entry
(Settings > Schedules > "Weekly Utilization Forecast") to Thursday
17:00 ET in the same sitting, or the report covers the wrong week.

## 2026-10-05 — Actuals run hit Creator's statement-execution limit

The Monday 4pm actuals run failed: "Error at line : 394, Number of
statement execution limit exceed". Line 394 of `generate_actuals.dg` was
the rollup loop right after the per-tech hours loop, which re-scanned
every event for every tech (techs x events, ~30 statements per pass).
Fixes:
- `generate_actuals.dg`: per-tech totals now come from ONE pass over the
  events; each event's billed / non-billable hours are computed once and
  credited to its owner and helper. Same math, roughly 1/N the statements.
- `send_actuals_email.dg`: the Raving Fan block no longer splits and trims
  every cell of the whole sheet; it finds the header by line text and only
  splits the date-bearing lines below it.

Deploy: paste BOTH functions into Creator, then re-run `scheduled_actuals`
manually to send this week's report. `generate_forecast.dg` had the same
techs x events loop; it got the same single-pass rewrite in a follow-up
(paste it into Creator before the next Thursday run).

## 2026-10-05 — Raving Fan Snapshot redesign

`send_actuals_email.dg`: the Raving Fan block is now a compact card
(about 180px tall): one-line header, a stat row of Reviews / Mentions /
Referrals / Repeat with an "=" glyph into Fan Score in orange, and a
bulletproof table/td "Open the Scorecard" button beside the footer line.
Root cause of the old tall card and default-blue link: `RF_SANS_STACK`
and `RF_SERIF_STACK` contained single-quoted font names ('Montserrat',
'Segoe UI', 'Fraunces') inside single-quoted `style` attributes, which
closed the attribute early so clients dropped most of the block's
inline styling. The stack is now unquoted system fonts and the serif
stack is gone.

Fan Score still prefers the sheet's "Total Fan Score" cell and only
falls back to summing the four metrics when that cell is blank or 0, so
the "=" row can show a total that differs from the visible sum if the
sheet's formula disagrees.

Deploy: paste `send_actuals_email.dg` into Creator.

## 2026-10-06 — Dustin (9/20-9/26 actuals review)

Dustin: "This counted Josh M, Isaiah and Cameron, but shouldnt have.
Utilization is actually: 71.38%."

- **Josh McDonough — bug, fixed.** He was already meant to be excluded
  (Project Manager), but the list said "Josh McDonough" while the Helper1
  picklist says "Joshua McDonough". Both spellings are now excluded in
  both generators and `config.dg`.
- **Isaiah Luna, Cameron Lloyd — new hires, ramp-up rule.** Per Stacy's
  2026-08-18 rule they stay in the table but out of the company mean
  until hire + 3 months. Henry 2026-10-06: take the hire date from when
  they first appeared in iSolved. `inspectors/find_hire_dates.dg` pulls
  the iSolved hire-date fields and first week with hours; the dates go
  into `RAMP_UP_BILLABLE_FROM` (both generators) once it has been run.
  RAN 2026-10-07: Cameron's first iSolved hours were the week of
  2026-09-16 -> billable_from 2026-12-16. Isaiah has no iSolved hours in
  the last 20 weeks; Henry chose his first report week (2026-09-20) ->
  billable_from 2026-12-20. Control: Elijah's first iSolved hours were
  the week of 7/15, ~2 weeks after his recorded 7/1 start, so first-hours
  dates can trail the true hire date slightly. The employee-record hire
  fields came back empty (the /employees lookup matched no one) — not
  pursued since first-hours was the agreed source.
- **Expected delta vs Dustin.** His 71.38% averages the seven remaining
  techs INCLUDING Elijah Good (61.51%). Elijah's ramp-up runs to
  2026-10-01, after this 9/26 week, so the report leaves him out of the
  mean: 73.02% over the other six. From the 9/27-10/3 week on, Elijah
  counts and the two methods agree.

## 2026-10-29 — Dustin (11/1-11/7 forecast): exclude all sales reps

Dustin, forwarding the forecast: "You'll want to make a rule that excludes
all sales reps from this reading." New sales rep Morgan Johnston (CRM user
created 2026-10-26) owned 2 non-billable hours and entered the roster at
0%, pulling the company figure from 94.67% to 78.89%.

- **Rule, keyed on CRM role.** Both generators now add every active user
  whose `role.name` is `Sales` to `EXCLUDED_NON_TECH_NAMES` at runtime,
  so future reps drop out without a code change. `SALES_ROLE_NAME` in
  `config.dg`.
- **Role, not profile.** Checked the live users list 2026-10-30. Sales
  role: Josh McDonough (already excluded), Dillon McKay, Altus Venter,
  Jonathan Logan, Morgan Johnston, Engineering Livewire. No technician
  holds it. The Sales *profile* is broader (Marshall Lupejkis has it with
  the CEO role), so the role is the tighter test.
- **Not a positive Technician-role whitelist.** Jim Zimmerman and Patrick
  Jones are real techs whose CRM role is still `CEO`, so requiring the
  `Technician` role would drop them. Event-ownership inference plus
  exclusions stays the roster strategy.
- **Expected 11/1-11/7 figure without Morgan:** 6 techs, 32.33 billable
  hrs/tech, company utilization 94.67% (mean of the five non-ramp-up
  techs). Macro billable hours (194.00, yellow) are unchanged.

## Open verification items (not blocking, surface during build)

1. **30-min adder scope** — spec Section 5.2 is ambiguous whether it applies to all non-trip events or only non-billable. Ask Dustin during parallel-run reconciliation.
2. **iSolved tenant API access** — confirm Livewire's iSolved tenant has the REST API enabled. Dustin or McKenzie can verify.
3. **iSolved → Zoho employee mapping** — populate `iSolved_Employee_ID` on each Zoho User. One-time backfill, Stacy or Dustin.
4. **iSolved exclusion categories** — exact names for PTO / Holiday / Sick / Absence in iSolved's response payload.
5. **Event_Type categorization** (NEW) — see CRM Inspector Run above.
6. **Cancellation tracking** (NEW) — see CRM Inspector Run above.
7. **Technician identification** (NEW) — see CRM Inspector Run above.
8. **Deals-side trip-charge field API name** — ROUND 1 RUN (Henry,
   2026-09-05, week 8/30-9/5): `Deals.Trip_Charge` EXISTS (picklist) but
   holds travel bands, not counts — "Travel Band 1: 35-60 Miles from
   Livewire" through "Travel Band 4: 112-137" plus a typo variant "Travel
   Band4". Band parsing added to both generators and event_types.py (band
   N = N trip charges — CONFIRMED by Dustin 2026-09-13: "Travel band
   1-4 does equal trip charge 1-4", closing the last assumption).
   ROUNDS 2-3 (2026-09-07): `What_Id` DOES point at Deals ($se_module
   "Deals" on every sample; Events and Deals are the only modules with
   trip-charge fields), and the empty reads were OAUTH_SCOPE_MISMATCH —
   "user does not have a scope permission to access the module: Deals".
   The original refresh token was minted without a Deals read scope. Fix:
   mint a new refresh token via the existing Self Client with scopes
   ZohoCRM.modules.READ, ZohoCRM.users.READ, ZohoCRM.coql.READ,
   ZohoCRM.settings.READ (helper: inspectors/mint_refresh_token.dg) and
   update the ZOHO_REFRESH_TOKEN Creator variable; the generators are
   correct as written.
   RESOLVED 2026-09-07: Henry re-minted the token and swapped the
   variable; inspector round 3 re-run returns Deals records (names +
   Trip_Charge) through both the REST GET and the generators' COQL shape.
   Remaining assumption: Travel Band N = N trip charges — confirm with
   Dustin.
9. **Upstream trip-charge sync** — Dustin to make the CRM automations copy
   the trip-charge field when creating service potentials from meetings and
   finish-out meetings from potentials ("We may need to streamline that
   somehow", 2026-08-31).

## 2026-11-04 — Henry: Nailed It / Failed It card in the actuals email

Henry wanted a "nailed it" vs "failed it" image in the weekly utilization
email. Decisions:

- **Actuals email only.** The forecast is a projection, so a verdict there
  would be premature.
- **Team number only.** The card compares company utilization to
  `TEAM_VERDICT_TARGET`. No per-tech "failed it". Named techs still appear
  only in the congrats line.
- **Nailed It = a real job photo** from the asset-library Drive folder
  (`17vdHcT-3YYMsQ7o0zH0OGf_uht5XsgtJ`). A photo must be marked Finished,
  have the customer's OK to share, be from the last 30 days, and not have
  been used before.
- **Failed It = a staged gag image.** Never a real customer job.
- **Henry picks.** A picker email goes out Sunday 4pm, 24 hours before the
  send. If nothing is picked, the email uses the newest eligible photo.
- **Hosting.** The library is a private shared drive, so a photo is made
  public only once it's picked: an "anyone with the link" share (Plan A),
  or a copy into a public folder (Plan B). The email loads it through
  `drive.google.com/thumbnail`.
- **Target: 75%.** Henry set `TEAM_VERDICT_TARGET` to 0.75 for the
  team number. It is separate from the per-tech congrats targets (80% for
  techs, 67.5% for service techs).

Files: `nailed_it.py` (reference + tests), `deluge/nailed_it_candidates.dg`,
`deluge/nailed_it_share.dg`, `deluge/pick_nailed_photo.dg`,
`deluge/scheduled_photo_picker.dg`, `deluge/send_actuals_email.dg`, and the
`deluge/config.dg` constants. Setup: `docs/nailed_it_photos_form_schema.md`.

### Same day — vision scoring for Nailed It

Henry: "Nailed it has more to do with how the picture looks. So it requires
some discernment." Metadata alone (Finished, customer OK) can't tell a
great photo from a sideways, washed-out one. Decisions:

- **Claude scores the photos.** On Sunday, one Claude API call
  (`nailed_it_score.dg`, `claude-opus-5-5`, structured JSON output) scores
  up to 15 eligible photos 1-10. The rubric covers: the install is the
  subject, clean and level work, tidy cabling, in focus, well lit, upright,
  uncluttered, and crops well to a banner.
- **Disqualified photos are dropped.** That covers identifiable faces,
  house numbers, and screens showing personal info.
- **Score ranks, Henry picks.** The picker email is ranked and shows each
  score and reason. Photos under 7 sit in a "Below the bar" section that
  Henry can still pick from.
- **The no-pick fallback changed.** It is now this week's top photo only if
  it scores 7 or higher. Otherwise there is no photo, where before it was
  the newest photo. If scoring is unavailable (no key, API error), the
  newest photo is used as before.
- **Failed It stays staged.** Vision is never used to find "failed" real
  jobs (Henry).
- **Rubric check on the live library (2026-11-04):** the folder held two
  photos. A Block Party event collage of guests would be disqualified for
  faces. A sideways, overexposed work-in-progress ceiling light is already
  excluded as WIP and would also score low. Nothing qualifies today.

### Same day — website photos as the interim Nailed It source

Henry: "Just grab some finished photos from our website to use for now,
I'm building a deluge function to sync photos from Zoho CRM. Second Phase."

- **11 photos picked by eye** from getlivewire.com: boardrooms, conference
  rooms, the Common House screening room, a home theater, exterior and
  kitchen lighting, a labeled wiring closet, a meeting hall and a sanctuary
  array.
- **Left out:** stock photos, logos, photos of customers' products (bread,
  greenhouse), people's faces, and the 2026 MicroLED and man-cave images,
  which look like renders.
- **No Drive step.** The photos are listed as `WEBSITE_PHOTOS` in
  `nailed_it_candidates.dg` (mirrored in `nailed_it.py`). They are already
  public, so the URL is the photo id. `nailed_it_share` passes it through
  and the email uses it as the `<img src>`.
- **Order and limits.** Website photos come after any Drive library photos,
  are exempt from the 30-day age limit, go through the same vision scoring,
  and are retired once used.
- **No Drive connection needed yet.** If the library listing fails (for
  example before the `google_drive` connection exists), the website photos
  still run.
- **Phase 2:** Henry's Zoho CRM photo sync replaces this list. Only
  `nailed_it_candidates.dg` needs to change.

## 2026-11-05/06 — Creator setup done; photo card decoupled from utilization

Setup done in Zoho Creator "Forecast Utilization" (Creator 5 account, US
DC) by Claude in Chrome with Henry approving each step. Live and tested
end to end on 2026-11-06 (picker email, Suggested record, "Use this one",
Picked record).

- **No Custom API on this plan.** Custom APIs are Creator 6 only (plus a
  Premium or Enterprise support plan). `pick_nailed_photo` is instead
  called from a published Creator page **Nailed It Pick**
  (`Nailed_It_Pick`): a Text page variable `file_id` and an HTML snippet
  that runs `thisapp.pick_nailed_photo(input.file_id)` and shows the
  message. Its published perma link (carries the access key) is the value
  of `NAILED_IT_PICK_API_URL`; the picker email appends `?file_id=`.
  Henry 2026-11-06: keep the page, revisit Creator 6 only when something
  else needs it.
- **Two compile fixes** Creator required (commit b754a9b): a trailing
  `return fallback;` in `nailed_it_score`, and the loop variable `p`
  renamed `pk` in `send_actuals_email` (Deluge refuses to reuse a string
  variable as a record).
- **Connection `google_drive`** is the built-in Google Drive service
  (Actions list, all 13 checked; BYOC OAuth client; authorized as
  henry@getlivewire.com, who is an organizer on the Livewire Brand Library
  shared drive). Link sharing is allowed on that drive ("Anyone with the
  link" is selectable), so Plan A works. `NAILED_IT_EMAIL_ASSETS_FOLDER_ID`
  holds a single space because Creator refuses an empty value; the code
  treats it as empty in effect.
- **Photo folder path:** shared drive *Livewire Brand Library* > *Job
  Photos* > *2026* (`17vdHcT-3YYMsQ7o0zH0OGf_uht5XsgtJ`).

### Henry 2026-11-06 — the card is a showcase, not a verdict

"I want the photos. No matter what, it doesn't really have anything to do
with utilization. It's meant to show off our work and give kudos to our
team and praise individual installation crews." And: "The bar is more
about the quality of the photo than the team performance."

- **Every Monday shows the photo:** Henry's pick, else the week's
  Suggested photo (only written when it scored `NAILED_IT_MIN_SCORE` 7 or
  better), else no card. The quality bar stays; the 75%
  `TEAM_VERDICT_TARGET` gate is gone, and the card renders in iSolved
  pending mode too.
- **Failed It retired.** The six staged images stay in the library's
  Failed It folder, unused. `FAILED_IT_IMAGE_IDS` removed from the code.
- **Card copy:** headline "Nailed it.", line "Finished work from our crews
  this week. Nice job, team.", credit line unchanged (job, install, photo
  by). The pick page and picker email no longer say "only if the team hits
  target".
- **Crew credit:** today the credit is the uploader ("photo by ..."). To
  name the install crew, the upload form (or the CRM photo sync) needs to
  write a "Who installed it?" line into the photo description.
- **Open:** the 2026-11-06 test email had only website photos. The two
  real photos in the 2026 folder lack the Finished/consent description
  lines, or the Drive listing was skipped (check Creator Logs for
  "nailed_it_candidates: Drive library skipped"). The CRM photo sync
  targets a "Livewire Job Photos" folder, not this 2026 folder, and may not
  write the description lines the candidate filter needs.

### Henry 2026-11-06 — picker reads the sync folder; no folder restructure

"Redoing the directory structure right now doesn't matter because nobody
was using it to begin with, so let's just focus on getting it right now."
Plus: run the CRM photo sync once and run the picker as a final test.

- **Two root folders, one level deep.** `nailed_it_candidates` lists the
  direct subfolders of *Livewire Job Photos*
  (`1lKMpk79F3h69bODbW7bRR0WTvkFwp78L`, Henry's My Drive, the sync's
  YYYY-MM target) and of *Brand Library > Job Photos*
  (`1EgXWaKto9U39GNwNNS7mCkZR0LpBhTFO`) and queries images across all of
  them. The hardwired *2026* folder id is gone. Mirror:
  `PHOTO_ROOT_FOLDER_IDS` in `nailed_it.py`.
- **Sync files are eligible by name.** The CRM sync writes no Drive
  description, so a file named
  `YYYY-MM-DD_Deal####_Client_Crew_Job_xxxxxx.ext` is eligible as is.
  Client becomes `job_name` ("NickAbbate" to "Nick Abbate"), crew becomes
  `sent_by` ("AndreSmith-ThomasPayne" to "Andre Smith and Thomas Payne"),
  job becomes `installed` ("Frame-TV" to "Frame TV", else "Deal 32504").
  `UnknownClient` / `UnknownInstaller` / `DealUnknown` come through empty.
  The spec's original 5-segment name (no job) still parses. Upload-form
  photos still need Finished + consent.
- **Crew credit.** A `Sent_By` without "@" or "." renders as "crew: Andre
  Smith and Thomas Payne" in the email card and the picker email; an
  address or domain (website photos) still renders as "photo by ...". No
  form change.
- **Crew metadata (Henry's question).** The spec took the installer from
  the event title's third "-" segment, but live Events read
  "Andre and Thomas - Nick Abbate - #32504 - Frame TV", so that segment
  is the deal number. The repo copy of the sync
  (`deluge/crm/copyMeetingPhotosToDrive.dg`) now takes the crew from the
  event's `Owner` plus `Helper1` (both populated on real events), the
  client from segment 1, the deal number from the first 3-6 digit run, and
  the job from the deal's last segment. Check-in city, deal and event link
  still go to the Job Photo Log sheet. No Finished / consent flag exists in
  CRM; the crew attaching photos to a job meeting is taken as "finished
  enough" for an internal email.
- **Sync status 2026-11-06 10:30 ET:** not built in CRM. No
  `copyMeetingPhotosToDrive` function, no month subfolders in *Livewire
  Job Photos*, the Job Photo Log sheet has only its header row. The
  function is ready to paste from `deluge/crm/copyMeetingPhotosToDrive.dg`
  (folder, sheet and org ids filled in; the two CRM connection names are
  placeholders until the connections exist). It looks back 65 minutes with
  no backfill, so the first run should use `lookbackMinutes = 43200` (30
  days) once, then go back to 65. Building it in this session was blocked
  by another Chrome extension that breaks automation on crm.zoho.com.

### 2026-11-06 11:45 ET — CRM photo sync is live

- Built by hand in CRM (Claude in Chrome cannot act on crm.zoho.com in
  Henry's managed Chrome profile: every click, screenshot and script fails
  with "Cannot access a chrome-extension:// URL of different extension";
  Creator pages are fine). Function `copyMeetingPhotosToDrive` (category
  schedule, API name copymeetingphotostodrive), connections `zohocrm`
  (existing) and `google_drive_sync` (Zoho's built-in Google service,
  scopes drive.file + spreadsheets, tagged Deprecated by Zoho but working),
  CRM schedule "Copy meeting photos to Drive" every 2 hours (Zoho's floor),
  `lookbackMinutes = 130`.
- drive.file sees only app-created files, so the sync creates and reuses
  its own root folder *Livewire Job Photos (CRM Sync)*
  (`143dzFkXWASz9EI2awBfGEWNjdrhEAqP5`, Henry's My Drive) with YYYY-MM
  subfolders. The hand-made *Livewire Job Photos* folder is unused. The
  picker roots are that folder plus Brand Library > Job Photos.
- Backfill: the first run (30-day lookback) copied 40 photos with bad names
  (deal name starts with the client, and `\d` never matches in Deluge);
  those were trashed, the log cleared, and the parser fixed. Later runs
  copied 80+ correctly named photos (Drew Parker, Andy Stefanovich, Molly
  Dodd, VA Medical Center, Rob Alexander).
- Deluge lesson, now twice: never use `\d`, `\s` or `\.` in a regex
  string; use `[0-9]`, `[ ]`, `[.]`. CRM also requires literal connection
  link names in `invokeurl` and the function signature on line 1 with the
  lowercase API name (`void schedule.copymeetingphotostodrive()`).
- Final test 11:42 ET: picker email to Henry led with real synced photos
  and crew credits ("VA Medical Center Richmond · Brandy Williams Upgrades
  2026 · crew: Patrick Jones and Thomas Payne").

### Henry 2026-11-06 11:58 ET — Failed It is back, as a contrast, never a verdict

"There's supposed to be a Nailed It, Failed It contrast. Failed. That
should be funny but also true, but not call any of our folks out. There
should be failed images from around the internet."

- Every Monday the card shows two photos side by side: Failed It on the
  left (a found image of someone else's bad install, funny but real) and
  Nailed It on the right (our finished work from the CRM sync, with the
  crew credit). No tie to utilization in either direction.
- Failed It source: Drive folder *Failed It*
  (`1befbCvOuzb4bFO9u3sBzVmpxsaW0Lk8W`) under *Livewire Job Photos (CRM
  Sync)*, so it inherits "anyone with the link". Seeded with the six staged
  illustrations from assets/failed_it (not real photos; placeholders until
  real ones are dropped in). Henry or anyone can add found images there and
  they rotate in. Claude does not scrape photos off the web for this:
  rights are unclear, so the humans curate the folder.
- Never a Livewire crew's own work on the Failed It side.
- Not built yet (handed to Claude Code): send_actuals_email lists images in
  that folder, picks one by week of year, renders the two-column card;
  nailed_it.py mirror and tests; nailed_it_candidates must keep ignoring
  that subfolder (its files have no sync-style name and no description, so
  they are already ineligible).

### 2026-11-06 — Failed It / Nailed It contrast built (Claude Code)

- **Card.** One light card with two photos side by side. "Failed it." is
  on the left, with the line "Spotted in the wild. Not one of ours." and
  no credit. "Nailed it." is on the right, with the existing credit
  (client, job, crew). It is a two-column table with inline styles, 600px
  max (282px per photo).
- **Fallbacks.** No Failed It image (empty folder or a failed listing)
  means the Nailed It card alone, as before. No Nailed It photo means no
  card. Utilization plays no part.
- **Rotation.** `send_actuals_email` lists the Failed It folder
  (`NAILED_IT_FAILED_FOLDER_ID`) with the `google_drive` connection,
  `orderBy=name`, and uses index `ws.getWeekOfYear() % count`. The listing
  has its own try/catch inside the card's, so a Drive error only drops the
  left side.
- **Mirror.** `nailed_it.pick_failed_image(files, week_of_year)` and
  `render_contrast_block(photo, failed_id)`.
  `actuals_email_template.render_actuals_email(..., failed_image_id=)`.
  The mirror takes the week number as an input rather than imitating
  Deluge's week numbering.
- **Picker isolation.** Failed It files sit in a direct subfolder of the
  CRM Sync root, so the picker lists them. They never pass the filter,
  because they have no sync-style name and no description. There is a
  test for this.
- **TBD client fix.** An event with no deal and a title like "Livewire -
  #TBD - Leon and Sony" produced client "TBD". The CRM sync now uses the
  job segment as the client when the client is empty or TBD. The picker
  (`nailed_it_candidates`) and `parse_sync_filename` do the same for
  files already named `_TBD_`, so these show as "Leon and Sony".
- **`toList("\n")` open item.** No change needed. `send_actuals_email`'s
  Raving Fan block has split the published CSV with `rf_text.toList("\n")`
  in production since 2026-09, so the same call in `nailed_it_candidates`
  splits on real newlines.
- **Testing rule.** The setup doc's "temporarily point EMAIL_TO at Henry"
  advice is replaced: never run `send_actuals_email` or
  `scheduled_actuals`. Preview with the Python mirror instead.
- **Creator paste still needed:** `send_actuals_email` and
  `nailed_it_candidates`. The CRM paste of `copyMeetingPhotosToDrive` is
  by hand.
- **Deployed by hand 2026-11-06** (Henry, via Cowork):
  - **Creator:** `send_actuals_email` and `nailed_it_candidates` were
    replaced with the PR #56 versions and saved. After reload they match
    the repo with whitespace ignored, apart from two Creator formatter
    artifacts: it drops the `;` after the sendmail block's closing `]`,
    and it lowercases the `List` return type to `list`. Neither function
    was run. The Monday actuals and Thursday forecast schedules and
    `ANTHROPIC_API_KEY` are untouched.
  - **CRM:** `copyMeetingPhotosToDrive` was replaced and saved, not run.
    `lookbackMinutes = 130`, 2-hour schedule unchanged.
  - **CRM signature rule.** The signature line is fixed by Zoho CRM and
    must be line 1: `void schedule.copymeetingphotostodrive()`.
  - **Why the first paste failed.** CRM rejects anything before the
    signature ("Improper code format"). The repo file opened with a
    comment block and `void automation.copyMeetingPhotosToDrive()`.
  - **Repo fixed to match.** The file now starts with the CRM signature,
    and its header comments sit just inside the opening brace, so the
    whole file pastes as is.

### 2026-11-06 — Side-by-side photos cropped to 4:3 (Henry)

The first preview paired a portrait crew phone photo with a wide Failed It
image. The right half ran about three times taller than the left. Henry
chose to crop both to 4:3.

- **Crop at the source.** In the side-by-side card, both photos request
  `thumbnail?id=<id>&sz=w564-h423-c`: a 2x 282-wide box with Google's
  center crop. This is unverified from the sandbox, which cannot reach
  drive.google.com. Check once by opening a Drive id with that suffix.
  If it does not crop, drop `-c` and the box below still evens the halves.
- **Box in the markup.** Each photo sits in a 211px-tall `overflow:hidden`
  div with the img at `height:auto`. This keeps the halves even for
  website URLs, which Drive cannot crop, and never stretches an image.
  Outlook desktop ignores overflow and shows the full image.
- **Single Nailed It card unchanged:** `sz=w1200`, natural height.
- **Creator re-paste needed:** `send_actuals_email` only.

### 2026-11-06 — Crop from the top; the picker shows the crop (Henry)

The preview showed Google's center crop cutting the subject out of a
portrait phone photo: the gas detectors sat near the ceiling and the crop
kept the wall below. Henry: "crop from the top and show the crop in the
picker".

- **Google only crops from the center.** Drive's `-c` crop has no top
  anchor, so the code checks orientation from Drive's
  `imageMediaMetadata` (width, height, rotation; rotation 1 or 3 swaps
  the sides).
- **Portrait photos (taller than 4:3)** are fetched full width
  (`sz=w564`). The existing 211px `overflow:hidden` box then shows their
  top 4:3.
- **Wide photos, or unknown sizes,** keep the `sz=w564-h423-c` center
  crop, which only trims the sides.
- **Failed It side.** The folder listing now asks for the metadata.
- **Nailed It side.** `send_actuals_email` reads the picked photo's
  metadata with one Drive GET. Any failure there falls back to the center
  crop.
- **Picker.** `nailed_it_candidates` carries the metadata (`img_meta`).
  `scheduled_photo_picker` shows each thumbnail as a 200x150 box with
  the same rule (`=w400` for portrait, `=w400-h300-c` for wide), so
  Henry sees what Monday will show.
- **Mirror and Creator.** Python: `nailed_it.is_portrait`,
  `drive_crop_url(id, meta)`, `picker_thumb_url`. Creator needs three
  re-pastes: `send_actuals_email`, `nailed_it_candidates` and
  `scheduled_photo_picker`.

### 2026-11-06 — Deployed: crop from the top and the picker crop (Henry)

PR #58 is live in Creator ("Forecast Utilization", account hfsclifford).
Henry pasted the three functions from `main` (CodeMirror `setValue`,
Save), then reloaded and checked the markers:

| Function | Size after save (record only) | Markers after reload |
|---|---|---|
| send_actuals_email | 43,980 chars | `sz=w564-h423-c` x2, `height:211px;overflow:hidden;` x2, `nailed it photo size unknown` x1 |
| nailed_it_candidates | 15,058 chars | `c.put("img_meta"` x1 |
| scheduled_photo_picker | 10,018 chars | `height:150px;overflow:hidden;` x1 |

- **Nothing was run.** No schedule changed, no Creator variables
  (including `ANTHROPIC_API_KEY`) were touched, and nothing was deleted
  or renamed.
- **Formatter artifacts.** Creator normalized the code in ways the deploy
  guide now lists (step 4): lowercased `thisapp.variables`, an
  auto-added `Added_User = zoho.loginuser` in `insert into`, collapsed
  concatenations and more. These are not drift. The repo stays as written.
- **Status.** As of this deploy, every Nailed It function in Creator
  matches `main`. The first live runs are Sunday's picker (4pm ET) and
  Monday's actuals email.

### 2026-11-06 — Spread photos across deals, this week's pick only, no "TBD" credit (Henry)

Henry's read-only checks found three things:
- The Drive thumbnail endpoint serves rotated photos upright (`_992019`,
  rotation 1, comes back 564x752), so the rotation-adjusted portrait
  check stands.
- A test `Picked` record for Mon 2026-11-09 with Job_Name "TBD" would
  have beaten Sunday's pick and suggestion.
- The dry run showed 1 of 6 Deal32504 photos. That was the newest-first
  cut-off at `max_count` 6, not a dedupe: nothing grouped by deal.

Decisions:
- **Test pick:** Henry deletes the leftover record by hand in the report.
  It is not flipped to `Used`, because `Used` would bar that photo from
  every future pool. A Sunday pick also replaces it automatically.
- **Spread by deal:** `nailed_it_candidates` collects up to 4x
  `max_count` newest-first photos, then takes each deal's newest, then
  each deal's second newest, and so on. Deals are grouped by the deal
  number, else the job name, else the photo stands alone.
- **Picker:** the Sunday email shows at most 2 photos per deal, then
  fills any places left with the next best, still in score order.
- **This week's pick only:** `send_actuals_email` takes a `Picked` record
  only if its Send_Date is within the last 7 days, the same window
  `Suggested` already had. A pick that never went out cannot resurface.
- **No "TBD" in the credit.** A Job_Name of "TBD" is left out of the
  credit line. The source was fixed earlier; this covers old records.
- **Not added:** a send-time check that the picked photo is still a
  current candidate. It would make Monday's send depend on a full Drive
  scan. `pick_nailed_photo` already checks eligibility at pick time.
- **Mirror:** `nailed_it.photo_group`, `spread_by_group`,
  `select_candidates`, `picker_shown`, `monday_record` and `_credit_line`.
- **Deploy:** re-paste `nailed_it_candidates`, `scheduled_photo_picker`
  and `send_actuals_email` after the Mon 2026-11-09 send, so that
  Monday runs on the code already checked.

### 2026-11-07 — Failed It uses real, openly licensed photos (Henry)

Henry asked Claude to find real Failed It photos on the web instead of the
staged illustrations.

- **Source:** Wikimedia Commons only, and only CC0, CC BY or CC BY-SA
  photos, so no one's copyrighted photo is used without a license.
- **Credit:** burned into each photo along the bottom edge ("Photo: name,
  license, Wikimedia Commons"). No code change; the Failed It side still
  has no caption.
- **Set:** `assets/failed_it/found/`, with sources in `CREDITS.md`. Henry
  drags them into the Drive folder (this session cannot upload images to
  Drive reliably), then the six staged illustrations move to Drive trash.
- **Not used:** anything showing people, anything that isn't an install
  (a messy bedroom, a modular synthesizer) and public-domain photos from
  the FBI's Epstein file release.

## 2026-11-10 — Dustin: quarterly utilization report

Dustin (email, Stacy on the thread): "Can you create a secondary report
that stores this data for quarterly use, or does one already exist?
Normally I tally these up manually for the all hands meeting." On timing:
"set it to the first of the month at the start of each quarter. Since we
are currently in Q4, the next one should come out on Jan 1st or 2nd and
then every 90 days afterward."

- **The data is already stored.** Every Monday run writes one row per tech
  to `Utilization_Actuals_History`. The quarterly report reads those rows;
  it pulls nothing new from CRM or iSolved and adds no form.
- **New functions**: `generate_quarterly.dg` (rollup),
  `send_quarterly_email.dg`, `scheduled_quarterly.dg` and
  `run_quarterly_now.dg`. Python mirrors: `quarterly_math.py` and
  `quarterly_email_template.py`.
- **Schedule**: Jan 1, Apr 1, Jul 1 and Oct 1, not a literal 90 days (that
  would drift off the 1st). Creator has no quarterly repeat, so the
  schedule is monthly on day 1 and `scheduled_quarterly` returns without
  sending in the other eight months. First send: 2027-01-01, for Q4 2026.
- **Recipients**: Dustin, Stacy and Henry, not `all@getlivewire.com`. It is
  prep for the all-hands. ASSUMED, not stated by Dustin; one constant in
  `scheduled_quarterly.dg`.
- **Which weeks are in a quarter** (CONFIRMED by Dustin 2026-11-10: "That
  sounds right to me"): a week
  counts in the quarter its Monday actuals email went out. With the 9-day
  lag, Q4 2026 is the 13 weeks ending Sat Sep 26 through Sat Dec 19. That
  is the set of emails Dustin tallies, every week lands in exactly one
  quarter, and the report is complete on the 1st. Strict calendar-quarter
  weeks would always be missing the final week on the 1st (the week ending
  Dec 26 is not reported until Mon Jan 4).
- **Company number** (SUPERSEDED the same day, see "Dustin's reply"
  below): first built as the plain average of the weekly company
  utilization numbers, each recomputed with the weekly rules (mean of
  per-tech utilization, ramp-up and missing-timecard rows left out).
- **Per-tech number**: hours billed / actual hours paid over the quarter
  (hours-weighted), plus weeks at or above target out of weeks counted.
- **History hygiene**: the latest run per week wins, whole run at a time.
  Weeks that do not end on a Saturday are ignored (the 2026-10-07 re-run
  stored a Tue-Mon week). Names in `EXCLUDED_NON_TECH_NAMES` are dropped
  (Joshua McDonough is in the 9/20-9/26 rows).
- **Known gap**: the history form does not store the ramp-up flag, so
  `generate_quarterly.dg` carries its own copy of `RAMP_UP_BILLABLE_FROM`,
  the targets and `SERVICE_TECH_NAMES`. A new hire or a target change now
  has to be made in three files (both generators and this one).
- **Known gap**: Q4 2026 history starts with whatever the Monday runs
  stored. A week whose run failed and was never re-run shows in the
  "Weeks missing" banner and is left out of the average.

### 2026-11-10 — Deployed to Creator, not scheduled (Henry)

Status: **deployed, unscheduled, PR #62 not merged.**

The four functions were pasted unedited from branch
`claude/compassionate-fermi-9x141x` (commit `3ade179`) into the Creator app
"Forecast Utilization", Default namespace. All four saved with no errors.
The sha256 of each pasted function matches the file on the branch (checked
with `sha256sum deluge/<name>.dg`):

| Function | Signature | sha256 |
|---|---|---|
| `generate_quarterly` | map (string quarter_start, string as_of) | `ca241882aa677d62b6562491804b9c7a1a0d76950ec6df1e702e99db874ec243` |
| `send_quarterly_email` | void (map result, string email_to) | `ee05b14f841ed7c47d4ecef2ae1c922ca7a7536ceda91511b1efadcc43ba836c` |
| `scheduled_quarterly` | void () | `f0f2bc15b4eddd8d89befb601bfb07fe0e3b5556ebf703aa6b4a55af865adb93` |
| `run_quarterly_now` | void () | `d74f9b575a4a149adf320bf67e28170ba2505bd3cc3111715d56600475fe1b3d` |

**Any later change to one of these `.dg` files makes Creator stale: the
function must be re-pasted and this table updated.** A hash that no longer
matches the branch means Creator is behind.

`run_quarterly_now` was executed once: "Manual quarterly run complete for
Q4 2026: 6 of 6 weeks, 9 techs." No statement-execution-limit error. The
preview went to Henry only. No weeks were missing from the history.

**Preview review: one defect found, not yet fixed.** The weekly company
percentages are slightly off from the weekly emails:

| Week | Weekly email | Quarterly preview |
|---|---|---|
| Sep 27 to Oct 3 | 73.22% | 73.00% |
| Oct 25 to Oct 31 | 78.69% | 78.86% |

Cause: the history form's `Actual_Utilization` Decimal field keeps two
decimal places, so the stored fraction is rounded to a whole percent
(0.9663 is stored as 0.97). `generate_quarterly.dg` averages those stored
values. The Python tests fed unrounded values, so they did not catch it.
Hours Billed, Actual Hours Paid and the per-tech quarter utilization are
unaffected (they come from the hours fields, which are fine at two
decimals). The quarter headline of 71.90% carries the same error.

Proposed fix (made later the same day, see the next section): in
`generate_quarterly.dg`, keep using a null `Actual_Utilization` as the
missing-timecard flag but compute the week's utilization as
`Hours_Billed / Actual_Hours_Paid`. Same change in `quarterly_math.py`
plus a test with rounded stored values. Requires a re-paste of
`generate_quarterly` only.

### 2026-11-10 — Dustin's reply; rounding fixed (code changed after the deploy)

Dustin, 2026-11-10 1:00 PM, on the two questions:

1. Which weeks count: "That sounds right to me."
2. The company number: "I count the weekly utilizations for each month,
   add them, then divide by X (where X is the number of weeks in that
   month). Then, I take the three results for the quarter, add them, and
   divide by 3 to get the utilization average."

Changes:
- **Company number is now Dustin's tally**: weekly company numbers
  averaged within each month, then the mean of the monthly averages. The
  email has a new "By month" table showing the three averages and the
  quarter number.
- **Which month a week belongs to** (ASSUMED, Dustin did not say): the
  month its Monday email went out, the same rule that puts it in the
  quarter. Q4 2026 is 4 October weeks, 5 November weeks and 4 December
  weeks. A month whose weeks all lack a company number is left out of
  the quarter mean.
- **Rounding defect fixed**: a tech's weekly utilization is recomputed as
  `Hours_Billed / Actual_Hours_Paid`; the stored `Actual_Utilization` is
  read only for null. Tests now feed the rounded values Creator stores.
  Residual: the hours are stored to two decimals as well, so a week can
  still sit 0.01 of a point off its weekly email (Sep 27 to Oct 3
  recomputes to 73.21% against the email's 73.22%).

The Creator state after this change is in the next section.

### 2026-11-10 — Save rejected: undefined variable `mns` (fixed)

PR #62 was merged to `main`. Pasting `generate_quarterly.dg` from `main`
(sha256 `65042350...`) into Creator failed on save:

    Error at line number: 270
    Variable 'mns' is not defined.

Cause: a find-and-replace that renamed the loop variable `month_name` to
`mn` inside the monthly-average loop also hit the list name, turning
`month_names` into `mns`. The list is assigned as `month_names` (line
202) and filled where the weeks are walked; the loop at 270 reads
`m_weeks`, `m_sum` and `m_count`, all keyed by those names. Fixed to
`for each mn in month_names`. `quarterly_math.py` never had the slip.

Why nothing caught it: nothing in this repo runs Deluge. The tests
exercise the Python mirrors, which are separate hand-written files, so a
typo in a `.dg` file is invisible to them. The rename was made after the
last read-through of the file.

New check: `scripts/lint_deluge.py` flags any name in a `.dg` file that
is read but never assigned, or read before its first assignment, and
notes names assigned only inside a block they are read outside of.
`tests/test_deluge_lint.py` runs it over every file in `deluge/`, so
`pytest` now fails on this class of slip. It is a name tracker, not a
Deluge parser: it does not check types, method names or field names.
Both quarterly functions and every other `.dg` file pass.

Creator state after the rejected save (Henry, 2026-11-10):

| Function | In Creator | On `main` after this fix |
|---|---|---|
| `generate_quarterly` | first-paste version `ca241882...` (save was rejected) | `e825b90f51a7245d1ac2a02dd023044f45420189556beefe8a505929fda7f9a7` |
| `send_quarterly_email` | first-paste version `ee05b14f...` (not re-pasted) | `c9c294a148e348512c491f0edf3fd0524814280b6df88187873c39c100030100` |
| `scheduled_quarterly` | current | `f0f2bc15b4eddd8d89befb601bfb07fe0e3b5556ebf703aa6b4a55af865adb93` |
| `run_quarterly_now` | current | `d74f9b575a4a149adf320bf67e28170ba2505bd3cc3111715d56600475fe1b3d` |

**Creator is stale for `generate_quarterly` and `send_quarterly_email`.
Paste both together**: the old `send_quarterly_email` does not read the
new months data, and the new one needs it. `run_quarterly_now` was not
executed this round. No Quarterly Utilization schedule exists; the Monday
and Thursday schedules are untouched.

### 2026-11-10 — Quarterly report deployed and scheduled (Henry)

Status: **live in Creator, scheduled, code on `main`.** This section is
the current state; the three sections above are the history of how it
got here.

Functions in the Creator app "Forecast Utilization", pasted unedited:

| Function | Pasted from | sha256 (matches `main` at `2cfc8ff`) |
|---|---|---|
| `generate_quarterly` | `main`, after PR #63 | `e825b90f51a7245d1ac2a02dd023044f45420189556beefe8a505929fda7f9a7` |
| `send_quarterly_email` | `main`, after PR #63 | `c9c294a148e348512c491f0edf3fd0524814280b6df88187873c39c100030100` |
| `scheduled_quarterly` | PR #62 branch, first paste | `f0f2bc15b4eddd8d89befb601bfb07fe0e3b5556ebf703aa6b4a55af865adb93` |
| `run_quarterly_now` | PR #62 branch, first paste | `d74f9b575a4a149adf320bf67e28170ba2505bd3cc3111715d56600475fe1b3d` |

`scheduled_quarterly.dg` and `run_quarterly_now.dg` have not changed
since the first commit of PR #62 (`3ade179`), so the first paste is
still current. **Any later change to one of these four files makes
Creator stale: re-paste it and update this table.**

Preview after the deploy (`run_quarterly_now`, Henry only): "Manual
quarterly run complete for Q4 2026: 6 of 6 weeks, 9 techs." No
statement-execution-limit error. Henry reviewed the email and approved
scheduling. What it showed:

| Week | Weekly email | Quarterly preview |
|---|---|---|
| Sep 20 to Sep 26 | 73.02% expected (2026-10-06 entry) | 73.02% |
| Sep 27 to Oct 3 | 73.22% | 73.21% |
| Oct 25 to Oct 31 | 78.69% | 78.69% |

By month: October 71.27% over 4 weekly reports, November 73.32% over 2,
Q4 to date 72.30%. The rounding defect is gone; the 0.01 difference on
Sep 27 to Oct 3 is the known residual from hours stored to two decimals.

Schedule (Creator, Workflow > Schedules):

- Name: Quarterly Utilization
- On Date: 01-Dec-2026, At Time: 08:00:00
- Time zone: Eastern Standard Time (America/New_York)
- Run: Monthly
- Action: Deluge script, `thisapp.scheduled_quarterly();`
- Status: Enabled

It has not been run, and `scheduled_quarterly` has never been executed.
The Weekly Utilization Forecast, Weekly Utilization Actuals and Weekly
Nailed It Photo Picker schedules are unchanged.

Expected behavior:
- **2026-12-01 8:00 AM ET**: first fire. Sends nothing; December does
  not start a quarter. The run should log "Quarterly run skipped: month
  12 does not start a quarter."
- **2027-01-01 8:00 AM ET**: first real send, Q4 2026 (the 13 weeks
  ending Sep 26 through Dec 19), to Dustin, Stacy and Henry.
- Then Apr 1, Jul 1 and Oct 1, with silent fires in the other months.

Creator facts that differ from what the deploy steps assumed:
- There is no "next run" field. The schedule list's "When" column shows
  the start date and time.
- There is no day-of-month setting. Monthly repeats from the start date,
  so starting on the 1st is what makes it day 1. Moving the start date
  off the 1st would move every later run.
- A new schedule's time zone defaulted to an Indiana Eastern zone and
  had to be changed to America/New_York by hand in Workflow Properties.
- The time zone on the Weekly Utilization Actuals schedule was not
  checked, so "the same zone as Monday actuals" is unverified.
- **After a schedule action is saved, its script panel shows an Execute
  button. Never click it for this schedule**: in January, April, July or
  October it emails Dustin and Stacy. Use `run_quarterly_now` to
  preview; it goes to Henry only.

Still open:
1. The first real send (2027-01-01) is the first time
   `scheduled_quarterly` runs for real. Its date math and the
   three-person recipient list have only been read, never executed.
   The Dec 1 fire exercises the function but only its skip branch.
2. Which month a week belongs to is assumed (the month its Monday email
   went out). Dustin has not confirmed it.
3. Ramp-up dates, targets and the service-tech list live in three files
   (`generate_actuals.dg`, `generate_forecast.dg`,
   `generate_quarterly.dg`). A new hire or a target change must be made
   in all three and re-pasted.
4. A week whose Monday actuals run failed and was never re-run shows in
   the "Weeks missing" banner and is left out of that month's average.
5. The Weekly Utilization Actuals schedule's time zone is unverified.

## 2026-12-15: Nailed It picker reads every photo in the window

Zack asked why Andre's seven Kashouty photos (Deal 32629, synced to Drive
Dec 8) never showed up in the Dec 13 picker email. The CRM sync had copied
and logged them; the picker never saw them. `nailed_it_candidates` kept
only the newest `max_count * 4` (60) eligible photos before spreading by
deal, and 69 photos from 12 other jobs synced between Dec 8 and the Sunday
run, so Kashouty fell past the cutoff.

Henry 2026-12-15 (yes to the fix): score every job from the week, one per
job first.
- `nailed_it_candidates.dg`: no pool cap. Every eligible photo in the
  30-day window is read (page budget raised from 5 to 10 pages of 100)
  and then spread by deal, so the list starts with each job's newest
  photo, newest job first. Eligibility is unchanged.
- `scheduled_photo_picker.dg`: POOL_SIZE 15 to 20, so a week with up to
  20 jobs gets every job scored. `NAILED_IT_SCORING_POOL` in config.dg
  matches.
- Python mirror (`select_candidates`) never had the cap; a regression test
  covers the Dec 13 case.

To go live, paste `nailed_it_candidates` and `scheduled_photo_picker` into
Creator. Nothing else changes; the Monday and Thursday schedules stay as
they are.


Later the same day, before pasting into Creator: reading the whole window
means every photo in it (about 570) goes through the per-photo block, and
Creator caps the statements one run may execute (the 2026-10-05 actuals
failure). The block now only works out each CRM sync file's group (its
deal, or its client or job when there is no deal) and defers the full
name parse (client, crew, job, map building) to the photos the spread
actually picks. Brand Library files are still parsed in full, since they
need their description to be eligible and are few. Same candidates in the
same order; roughly a third of the statements per photo. The Python
mirror is unchanged because the behavior is unchanged.

## 2026-12-18: Healthcare Goal card in the actuals email, from QuickBooks

Henry (Dec 16): show progress toward covering 70% of employee only
healthcare in the Monday email. Livewire covers 50% today and steps up to
70% when monthly recurring revenue reaches $49,000 (Dec 1 Strategic
Planning notes). It is a
step, not a sliding percentage. Plans-a-week math runs to Dec 31, 2027.

Henry (Dec 18, after Stacy's Dec 17 question): QuickBooks is the source of
truth, not Zoho Billing. Recurring revenue is Stacy's P&L definition:
Invision Monitoring Income (242) plus Security Monitoring Income (245)
less Security Discounts (246), accrual basis, for the last closed month.
Security Monitoring Expenses and the Parasol expense are left out.

Update (Stacy, Dec 21): Livewire's usual RMR leaves the discounts in, i.e.
242 plus 245 before Security Discounts (246). The discount line books a
whole multi-year discount in the month it is invoiced, so netting it makes
the month swing. The target is 70% of the premium, not a net-of-discounts
figure, so the card moves to the usual basis. Discounts are still read but
left out of the sum.

- `healthcare_goal_data.dg` pulls a two-month P&L from QuickBooks through
  a new Creator connection named `quickbooks` and the app variable
  `QBO_REALM_ID` (the company id). A month counts once it ended 15 days
  ago (`CLOSE_LAG_DAYS`), so Jan 4 still shows November.
- `qbo_pl_collect.dg` walks the report to any depth (recursive), matching
  accounts by id.
- `healthcare_goal_block.dg` renders the card in the Raving Fan card's
  style; on any error it returns "" and emails Henry, so the Monday email
  never fails over it.
- `send_actuals_email.dg` places it under the Raving Fan Snapshot behind
  `HEALTHCARE_CARD_LIVE` (false until Henry had seen a preview; he said
  yes 2026-12-18, so it is now true) and gains a preview mode.
- `run_actuals_preview.dg` sends this week's actuals email to Henry only:
  no history write, no Nailed It photo shared or marked Used.
- Average plan prices (Zoho Billing, Dec 16) are constants in the block;
  refresh them when prices change.
- Python mirror: `healthcare_goal.py`, tests in
  `tests/test_healthcare_goal.py`.

## 2026-12-20: Nailed It picker hit Creator's statement limit

The Sunday Dec 20 4 PM picker run failed: "Error at line : 274, Number of
statement execution limit exceed". Line 274 of `nailed_it_candidates.dg`
was the end of the per-photo loop. The Dec 15 change read every photo in
the 30-day window (about 600) and still ran about 20 statements on each,
which is past Creator's cap of about 5,000 per run. The spread after it
also looped the pool inside a loop over the pool.

`nailed_it_candidates.dg` now:
- turns each file name into a short key (deal, client and job for a CRM
  sync file; the file name otherwise) with one regex rewrite, and skips the
  photo on that key alone once its key is full. Most photos cost two
  statements.
- keeps at most PER_GROUP_KEEP (3) photos per deal, the newest ones.
- stops reading Drive once max_count (20) deals have their newest photo,
  since nothing later can change round one of the spread.
- spreads with one pass per round (three rounds) instead of a pool x pool
  loop.

Same candidates in the same order as before, except a deal gives at most
three photos (only matters in a week with fewer than seven jobs). Python
mirror: `PER_GROUP_KEEP` in `nailed_it.py` and a new test.

To go live, paste `nailed_it_candidates` into Creator. Nothing else
changes; the Monday and Thursday schedules stay as they are.

Later the same day (Henry, on a call: the 20 newest jobs "might not be the
20 best jobs"). The picker only ever scored each of the 20 newest jobs'
newest photo, about the last six days, before and after the fix above. Now:
- `nailed_it_candidates.dg`: pass one reads every photo from the last
  RECENT_DAYS (7) and keeps up to PER_GROUP_KEEP (now 2) from every job,
  stopping only at max_count jobs. Pass two reaches back into the rest of
  the 30-day window only while fewer than MIN_JOBS (20) jobs have turned up.
- `scheduled_photo_picker.dg`: POOL_SIZE 20 to 40, so every job this week
  gets its two newest photos scored (one each first if there are more than
  20 jobs). `NAILED_IT_SCORING_POOL` in config.dg matches.
- `nailed_it_score.dg`: scores in calls of 20 photos, so each stays inside
  Creator's invokeurl timeout, and sorts by score with one bucket per score
  instead of an insertion sort (about 3,000 statements at 40 photos).
- A new pick still replaces the earlier pick for the same Monday
  (`pick_nailed_photo` deletes the old "Picked" record).
Python mirror: RECENT_DAYS, MIN_JOBS, PER_GROUP_KEEP 2, scoring_batches;
tests added.

To go live, paste `nailed_it_candidates`, `nailed_it_score` and
`scheduled_photo_picker` into Creator.
- First run with a pool of 40 (Dec 20, 4:38 PM): website photos filled the
  places left after this week's job photos, and a stock boardroom shot from
  getlivewire.com scored 9/10 and topped the email. Website photos now only
  top the list up to MIN_JOBS (20), as before.

## 2026-12-27: Picker email photos were blank by the evening

Henry: "Nailed it photos didn't render in my email." The Sunday 4 PM picker
email showed each photo through Drive's `thumbnailLink`, a signed URL that
dies within hours. Three and a half hours later it answered 403.

- `scheduled_photo_picker.dg` now shows a Drive photo through
  `drive.google.com/thumbnail?id=<id>` (`sz=w400` for portrait,
  `sz=w400-h300-c` for wide), the same lasting link Monday's email uses.
- That link only works for a photo shared "anyone with the link". The CRM
  sync folder is; Brand Library > Job Photos (a shared drive) is not until a
  photo is picked. So the picker asks Drive about each photo it shows (at most
  six), and one that is not shared keeps the signed link. The picker never
  changes sharing itself. If the check fails, the lasting link is used.
- Website photos keep their own URL. Scoring still uses the signed link,
  since it reads it straight away.
- Python mirror: `picker_thumb_url(file_id, thumb_url, meta, link_shared)`.

To go live, paste `scheduled_photo_picker` into Creator. Nothing else changes.

## 2027-01-02: Emails show the app's own photo copies

Henry: keep originals private "that way we're not breaking anything", and
leave out photos with "credentials in it ... Private data" without losing
"keypads and other useful photos".

- `nailed_it_share.dg` no longer looks for or adds a link on the original.
  It copies the photo into the private folder *Nailed It email photos*
  (`1Db6X8rH1wOodXsUJTFCBWQTxljTypn1n`, made by the app), names the copy
  "Livewire install photo", and turns the link on for that copy only. The
  source id sits on the copy, so the Sunday picker and Monday's email reuse
  one copy. If no copy can be made, an original whose link is already on
  still works. This replaces Plan A, Plan B and the App Variable
  `NAILED_IT_EMAIL_ASSETS_FOLDER_ID`, which nothing reads any more.
- `scheduled_photo_picker.dg` shows those copies. No copy: signed link.
- The scoring rubric names passwords, logins, PINs, alarm codes, Wi-Fi
  details and customer details as grounds to leave a photo out, and keypads,
  racks and ordinary touchscreens as no reason to.

To go live, paste `nailed_it_share`, `nailed_it_score`,
`scheduled_photo_picker` and `pick_nailed_photo` into Creator.
