# Travel Desk app (Emergent) — handoff summary

Updated: 07 Dec 2026. The app is built in **Emergent** (Python FastAPI backend + React frontend). Preview: helpdesk-portal-v2.preview.emergentagent.com.
In this work, Claude writes **short Emergent prompts** and checks screenshots. Claude does not edit the app code directly.

## How the user wants prompts written
- Short and concise, one screen at a time.
- Always say "Do not change other modules/pages/flows" and "keep the existing design".
- Frontend-only prompts: add "Do not run the testing agent or create test data".
- Logic prompts: "Run a small test only; delete test data after". No hard-coded values; the logic must be generic for every ticket.
- Labels: use **"Not reimbursed"**, never "Employee has to pay", "You pay" or "Recoverable from employee".
- Keep the employee view simple: no manager warnings and no formulas.

## Roles and flows
- Expense approval: Employee → Manager → Travel Head (Finance is excluded for now).
- Travel requests: Employee → Line Manager. The Travel Desk only books.
- Sidebar: employee menu order is Dashboard, New Travel Request, My Trips, My Expenses. Travel Desk keeps Travel Queue, Expense Claims, Analytics and Employee Travel Directory; New Travel Request, My Trips, Visa and Approvals are hidden for the Travel Desk.

## Expense value logic (single backend function; the frontend only displays it)
- Spent = paid amount (card/PIN/UPI) × rate.
- Alcohol = alcohol items **plus their own taxes** (liquor VAT, NL 21% BTW share). **Only alcohol is deducted.** Soft drinks, mocktails, water and 0.0% drinks are allowed. Virgin, mocktail and 0.0 items are not alcohol. Cocktails such as Mojito are alcohol.
- Taxes must NOT be spread proportionally. GST on food stays claimable; VAT on liquor counts as alcohol.
- Claimable = paid − alcohol. Amount claimed is auto-filled with this value.
- Company pays = min(claimable, limit), or the manager's decision: Approve full / Set to limit / Adjust (≤ claimable, comment mandatory) / Remove.
- Not reimbursed = alcohol + above limit + removed. "Not claimed" appears only if the employee manually enters less than claimable.
- Meal category by time: Breakfast 05:00–10:59, Lunch 11:00–15:59, Dinner 16:00–23:59. Taxi bills must never become meals.
- Taxi has **no amount limit**. The policy limits taxis by vehicle category per grade (Grade 10–11 economy; Grade 11 sharing only). A GST receipt is mandatory for domestic taxis.
- Location (country/city) is taken from the bill address. If the employee changes it, flag this to reviewers.
- AI is used only to extract data from bill images and PDFs (Claude Haiku 5.5, env `BILL_READER_MODEL`, key in `ANTHROPIC_API_KEY`). All calculations are plain backend code.

## Limits (policy Annexure II)
- International, by grade (Breakfast/Lunch/Dinner):
  - Grade 4–5: High-Cost USD 12/18/18, Moderate-Cost 8/15/15
  - Grade 6–8: High-Cost 10/14/14, Moderate-Cost 7/13/13
  - Grade 9–10: High-Cost 8/12/12, Moderate-Cost 6/10/10
- The Netherlands is in neither country list; the app defaults it to Moderate-Cost (a policy gap).
- Domestic, by grade (Metro B/L/D, Non-metro B/L/D):
  - Grade 4–5: 400/800/800, 300/700/700
  - Grade 6–8: 300/700/700, 250/600/600
  - Grade 9–10: 300/600/600, 200/500/500
  - Grade 11: 200/500/500, 150/450/450
- Test user **Yash Chavan = Grade 8**. The claims list wrongly showed "Grade 10", and that label is being removed.

## Settlement and forex
- Domestic: the employee pays first; the approved amount is reimbursed. The non-approved part is simply not paid out.
- International (company forex card/cash): the employee returns the unused forex within 3 working days, and the not-reimbursed amount is recovered.
- Forex panel (one shared component for all roles): only **Loaded | Spent | Balance to return**, plus the footer "Return USD X within 3 working days of trip end".
  - Spent = full paid amount of the lines with Paid via = company forex card/cash.
  - Loaded comes from ONE source: the forex balance log. Requested amount + log were double-counted (fixed).
  - Loading rate = actual cost (₹) ÷ loaded. Actual cost = forex invoice total, e.g. USD 2,000 → ₹1,86,334.80 → ₹93.17/USD. The default ₹85 was removed.
- Totals card: Total spent | Allowed by policy | Total approved | Not reimbursed (with breakdown). Its note text should be dynamic (forex vs. personal).

## Verified test results
- Amsterdam ticket (4 bills, Grade 8, NL Moderate USD 13):
  - Total spent ₹15,855.42; Allowed ₹6,531.57; Not reimbursed ₹9,323.85 (alcohol ₹1,928.20)
  - Forex: Loaded USD 2,000; Spent USD 170.18; Balance USD 1,829.82 ✅
- Delhi ticket (3 bills, Grade 8):
  - Dinner ₹1,372: alcohol ₹437.50, claim ₹934.50, above limit ₹234.50 ✅
  - Totals: spent ₹2,082; allowed ₹1,410; not reimbursed ₹672.

## Test bills (D:\Compass\test-bills)
- Amsterdam:
  - lunch 27 Dec EUR 19.45
  - taxi 28 Dec EUR 28.93
  - dinner 29 Dec EUR 42.20 (Heineken 4.20)
  - dinner 30 Dec EUR 67.30 (wine 5.50 + Mojito 9.50 = alcohol 15.00; Heineken 0.0 and Virgin Mojito are not alcohol)
- Delhi:
  - taxi 02 Jan 2027 ₹479
  - breakfast 03 Jan ₹231
  - dinner 03 Jan ₹1,372 (beer 350 + VAT 87.50)
- Also: taxi-domestic-kolkata, taxi-international-amsterdam.
- All businesses are fictitious and every bill carries a SAMPLE watermark. The HTML sources are editable; re-print them with Edge headless.

## Features designed (prompts already given)
- Visa module:
  - Analytics → Visa tab with **Applications** (default) and **Country setup** (pick documents from the standard checklist + custom ones → Confirm).
  - The employee "Visa" sidebar has tabs Countries | My applications. The employee uploads documents and submits; there is **no trip link**.
  - Statuses: Submitted → Re-upload asked → Approved. **Only the Travel Head changes status**; the Travel Desk can only view.
  - Visa documents are visible only to the employee, Travel Desk and Travel Head.
  - The invitation letter was removed from the default checklist.
  - Bug fixed: an application must open its own detail page with the uploaded documents.
- Hotel category dropdown: the grade entitlement is the default, and upgrades show NEEDS APPROVAL with a reason (policy 8.4). The guest house is the default for Vapi/Umbergaon.
- Tables cleaned up: Complete expense tickets (Ticket | Employee | Department | Dates | Total) and Individual expense table (Ticket | Employee | Dates | Spent | Approved + Department filter).
- Grade limits and the approval timeline are collapsible. The bottom totals bar was removed. On the expense card, the status chip sits in the header.
- Forex form: Actual cost is mandatory, card last-4 digits auto-match "Paid via", and the provider is a dropdown.

## Open items
1. Confirm that pending prompts are applied: 2-decimal display (52.30), rename "Total on bill" → "Paid (card/PIN)", remove the soft-drinks line, apply the vendor title case.
2. Policy gaps:
   - Netherlands / Western Europe cost category (suggest an Admin country-category table)
   - Grade 11 hotel entitlement
   - The policy says soft drinks and mocktails are not reimbursed, but the app allows them; HR needs to update the policy
   - Office hours for international flights
3. API: activate the "$100/month API credits" from the Max plan in Console. Check that Usage shows Haiku 5.5, not a more expensive model ($1.94 spend looks high). Lower the $500 limit (e.g. $20). Before go-live, move to a company Console account with a service-account key; an exposed user key was revoked earlier.
4. Remaining step-by-step review: reviewer card layout, spacing/mobile, then clearing the test tickets (TR-2026-00574/575/576/682 and others).
