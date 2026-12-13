# Pricing change, December 2026 (owner steps)

Branch: `feat/pricing-and-upgrade-0050`. Do these steps in this order.

## What changed in the code
- Two new plans: Starter ($4.99/mo, $49/yr) and Plus ($9.99/mo, $99/yr).
- Pro keeps $12.99/mo and $120/yr but now gives 30 artworks, 45 Standard
  scans and 60 Deep credits a month (was 40, 40 and 15).
- Extra keeps $29.99/mo and $240/yr, is shown as "Studio" and now gives 70
  artworks, 100 Standard scans and 150 Deep credits (was 100, 100 and 50).
- Credit packs cost $5.99 (10), $12.99 (25) and $26.99 (60).
- The signed-in top bar shows "Upgrade" instead of "Pricing" (not on the top
  plan); the footer has an "Upgrade" link; the Free card says "Scan my art
  free".

## Before merging (Paddle, live)
Create these prices in the live Paddle catalogue. The app finds them by
amount and interval, so no price ids are needed.

| Product | Price | Interval |
| --- | --- | --- |
| Starter | USD 4.99 | monthly |
| Starter | USD 49.00 | yearly |
| Plus | USD 9.99 | monthly |
| Plus | USD 99.00 | yearly |
| Credit pack, 10 | USD 5.99 | one-time |
| Credit pack, 25 | USD 12.99 | one-time |
| Credit pack, 60 | USD 26.99 | one-time |

Pro (12.99 / 120.00) and Extra (29.99 / 240.00) prices stay as they are.
Archive the old pack prices (4.99, 9.99, 19.99) only after the new code is
live: the old amounts are no longer recognised as packs.

## Check before merging
- Are there paying Pro or Extra subscribers? Their artwork limit goes down
  (Pro 40 to 30, Extra 100 to 70). Artworks already monitored above the new
  limit are not switched off, but they cannot add more. If this matters,
  keep the old numbers for them (edit `backend/app/core/plan_limits.py`).
- Daily scans on Extra now cover 70 artworks: about 2,100 checks a month.
  Check the Google Vision and SerpApi caps (`provider_budget`).
- Look at the pricing page in a browser, signed out and signed in.
