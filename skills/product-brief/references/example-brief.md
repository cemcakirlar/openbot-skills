# Invoice portal — brief (example)

Owner: pilot customer's finance lead · Date: 2026-03-01 · Status: agreed

> Labelled example. Names and dates are placeholders.

## Goal

The pilot customer's finance lead wants a small portal that lists their
invoices, because tracking them in email threads loses the paid ones.

## In scope

- The finance lead signs in with one emailed link and sees only their own
  invoices.
- The list shows number, date, amount and paid or unpaid, newest first.
- The finance lead marks one invoice paid and the list keeps that state after a
  refresh.

## Out of scope

- Creating invoices in the portal — waits because they still arrive by email;
  comes back when five customers ask for it.
- PDF export — waits because the customer prints from the list today; comes
  back when the printer flow breaks.
- A second user per account — waits because the pilot has one person; comes
  back when the pilot signs a team.

## Done when

1. Sign in with the test link → the list loads with that customer's invoices
   only.
2. Mark invoice INV-14 paid, refresh → INV-14 still shows paid.
3. Sign in with another customer's link → INV-14 is not in the list.

## Pieces

| # | Piece | Lane | Depends on | Done check |
|---|---|---|---|---|
| 1 | Sign-in link and session | build | — | Test link returns a session for one customer |
| 2 | Invoice list and read API | build | 1 | List matches the seed data for that customer |
| 3 | Mark paid action and persistence | build | 2 | Paid state survives a refresh |
| 4 | List and paid toggle screens | screen | 2 | Both states visible on phone width |
| 5 | Access check across two customers | test | 2 | Second customer sees no foreign invoice |

## Assumptions

- Invoices arrive by email and are seeded by hand — assumed 2026-03-01, because
  no import source was named.
- One currency per customer — assumed 2026-03-01, because the pilot bills in
  euros only.

## Open question

none

## Decision for the owner

- Option A: hand-seeded invoices — cost: a few minutes per customer, no import
  work.
- Option B: CSV import — cost: one extra piece, one more week.
- Recommendation: A for the pilot, because it proves the list before the import
  exists. Decision: finance lead, pending.
