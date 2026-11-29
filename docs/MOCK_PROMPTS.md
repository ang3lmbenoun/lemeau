# Mock prompts (saved for later)

Status 2026-11-29: Screen 1 (workflow canvas + Ava panel, rehearsal passed) is FROZEN. The image lives with Angel (not in this folder). The three prompts below are parked until Phase 1 passes or until a demo is needed.

Known leftovers on Screen 1: "Rehearsal mode" pill duplicates the top-right switch; menu and footer text near 11px.

## Shared opening (paste at the start of each prompt, attach the frozen Screen 1 as style reference)
Use the attached Lemeau screen as the exact style reference: same left rail, top bar, cream surfaces, violet accent (#6B5BE0), amber (#B8963E) for attention, Inter for UI text, serif only for the wordmark, page titles and Ava's name, same 1536x1024 canvas, minimum 12px text, 4.5:1 contrast. Solid green appears only for LIVE successful runs. Rehearsal results use violet outlined marks and a flask icon. Ava's portrait and right-hand panel stay the same size and position, and the panel content changes to fit the screen. No emoji, no cartoons.

## Screen 2: Rehearsal report
Screen: "Rehearsal report" for the Job Opportunities Tracker. Breadcrumb: Workflows > Job Opportunities Tracker > Rehearsal report. Banner under the title: "Rehearsal. Nothing was written, nothing was sent." Summary strip with four counters: 5 emails replayed, 4 rows would be added, 1 duplicate skipped, 0 messages sent.
Main area: a table of 5 emails, columns: Email (subject + sender), Received, Outcome (badge), What would happen. Rows: "Senior Product Designer (Contract)" sarah@creative.co, "Would add row"; "Freelance Web Developer" hello@foundry.studio, "Would add row"; "Re: Job opportunity - Growth Lead" careers@scaleup.io, "Skipped as duplicate" in amber with the line "Already in your sheet from the email above"; "Job opportunity - Growth Lead" careers@scaleup.io, "Would add row"; "Partnership inquiry" mike@momentum.co, "Would add row". Expand the first row to show a field-level preview of the Sheets row: Company, Role, Type, Source email, Date, with values filled in, labeled "Preview. Not written."
Right panel: Ava says "Four of five look right. The duplicate was caught." with buttons "Publish workflow" (primary) and "Rehearse again". Add a small secondary link "Replay on different emails".

## Screen 3: Failure moment for a beginner
Screen: a LIVE run failed for a workflow named "Order confirmations to Sheet" (live, so a red/amber failure state is allowed). Top bar chip turns red: "Google - reconnect needed". Main area, under the title: a calm card "Your orders are safe." Body text in plain words: "Google asked you to sign in again. Nothing was lost. 3 new orders are waiting and will be added as soon as you reconnect." Primary button "Sign in again" (large, violet). Below, two small text links: "Explain simpler" and "Show technical details". Show the 3 waiting orders as simple rows (customer name, time, "Waiting").
Collapsed section "Technical details" (closed by default) with monospace lines: run_8f2c91, step sheet_append, HTTP 401, invalid_grant, retries 3, queued 3, idempotency held.
Right panel: Ava says "You didn't do anything wrong. Tap Sign in again and I'll finish the 3 orders for you." with the same button. The Needs you list shows this item at the top with a red icon.

## Screen 4: Home
Screen: Home. Title "Good morning, Megan" in serif with the subtitle "4 workflows running, all healthy except 1". Top section "Needs you (3)" as three horizontal cards (expiring Google connection with amber icon, invoice reminders waiting for approval, failed Slack message from 14:21 with red icon), each with one action button.
Below: a workflow table with columns Name, Trigger, Status, Last run, Next run, 30-day success, 24h activity sparkline. Rows: Job Opportunities Tracker (Draft, Not live), Order confirmations to Sheet (Live, needs reconnect, amber), Weekly invoice reminders (Live, healthy, green, 99.2%), Lead intake to CRM (Live, healthy, green, 100%), Slack standup digest (Paused). Real-looking times (09:41, in 4 min).
Right column: "Connections" card listing Google (expires in 6 days, amber), Slack (healthy), Stripe (healthy) with expiry dates, and a "Last 24 hours" summary: 142 runs, 140 succeeded, 1 failed, 1 waiting. Ava's panel greets with "Two things need you today. Want to start with Google?"

## Checks for every generated screen
- First line tells the user what happened to their data.
- Failure screen has exactly one primary action.
- No green on any rehearsal state.
- Numbers match across screens (3 waiting orders, 4 rows, 1 duplicate).
