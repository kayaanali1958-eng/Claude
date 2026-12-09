# GovBid daily run

Tracker: Google Sheet "GovBid Tracker" (id `1iAGiadEo4wowMCNK0ZoBxrcBrE0Zocuwb_4EInpYUyw`), tabs Bids, Supplier RFQs, Backtest.
Business: ordinary small business, no certifications (total/partial small-business set-asides only).
SAM_STATUS: not active yet. No quote can be submitted until SAM.gov shows "Active"; until then RFQs are price research only.
Sending address: the user's Gmail, only through a connected Gmail connector. Markup: ask the user if not set below.

MARKUP_PERCENT: 18 (default I set; the user can change it)
SENDER: name / company / phone not given yet. Until they are, create Gmail drafts only; never send unsigned RFQs.
AUTO_SEND: not yet approved. When the user says RFQs may go out without asking, change this line to `approved <date>`
and send step 6 drafts directly (still never to `web form` rows, never more than one email per supplier per bid).

## Each morning

1. `git fetch origin claude/sleepy-hypatia-97rnv2 && git checkout claude/sleepy-hypatia-97rnv2` (the code lives on that branch).
2. `cd govbid && python3 daily.py --hours 30 --out bids` (30h overlaps yesterday's run; duplicates are removed in step 3).
3. Read the Bids tab. Skip notice IDs already there. Append one row per new opportunity (same columns).
   Status rules: due in under 3 days → `skipped - too little time`; food (PSC 89) due in under 5 days → `skipped - food, short deadline`;
   value check out of range → `skipped - value`; otherwise `researching`.
4. For each `researching` row, read `bids/<day>/<notice>/opportunity.json` (description + attachment text) and record:
   items, quantities, units, specs, delivery address, delivery window, due date/time, where to submit, and whether the
   Nonmanufacturer Rule or Buy American limits a reseller. If the documents say brand-name only or AbilityOne, mark it skipped.
5. Start from the Standing Suppliers tab (category match), then add item-specific ones. Prefer small US manufacturers:
   a small-business set-aside generally needs the product made by a small business (Nonmanufacturer Rule) and often
   US-made (Buy American / Berry). Large brands are fine only for a waiver item or for price checks. Find at least 20 manufacturers or distributors per item. For each, get a real quote/sales email from the company's own
   website. Never guess or invent an address; if only a web form exists, write `web form: <url>` instead.
   Add one row per supplier to the Supplier RFQs tab.
6. Draft one personalised email per supplier from `templates/rfq_email.md` (item, quantity, delivery address, quote-by date
   = 1 business day before the bid is due). Business details not known yet: leave the placeholders.
   - If a Gmail connector is available and the user has approved sending: create the messages as Gmail DRAFTS first,
     then send only the batch the user approved. Never send to a `web form` row.
   - If Gmail is connected but AUTO_SEND is not approved or SENDER is missing: create Gmail drafts (so the user can send
     them in one click) and set status `gmail draft`.
   - No Gmail: keep status `draft` in the sheet.
   Writing rules (every email and bid draft):
   - Write like an experienced buyer: short, specific, plain words. Under 150 words for an RFQ.
   - No filler or stock phrases ("I hope this email finds you well", "I wanted to reach out", "delve",
     "seamless", "leverage", "don't hesitate"), no exclamation marks, no emoji, no long dashes, no bold, no headings.
   - Address the person by first name when the website gives one, otherwise "Hi <Company> team".
   - Exact numbers and units as in the solicitation (e.g. "1,300,000 each", not "about 1.3M").
   - Honest: say "pricing a federal order", never claim an award, a contract, or a track record that doesn't exist.
   - Each email unique to that supplier and item; never one email with everyone copied.
   - Replies to supplier questions: answer in two or three sentences, same tone.
7. Check Gmail (if connected) for supplier replies; record unit price, freight, net-60, origin, lead time, validity in the
   Supplier RFQs tab and update Quotes back on the Bids tab.
8. When an opportunity has complete quotes and MARKUP_PERCENT is set, write `quotes.json` and run
   `python3 quote.py bids/<day>/<notice> --markup <MARKUP_PERCENT>`; save the draft to Google Drive and link it in the Bids row
   (status `quote drafted - review`). Never submit a bid to the government.
9. Finish with a 5-line summary: new opportunities, skipped (why), RFQs drafted/sent, quotes received, bids ready to review.
