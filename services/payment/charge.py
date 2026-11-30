"""Payment charge handler for the checkout service.

Pulled from a connection-pool saturation incident on 2026-11-18: a 2:14pm
deploy of payment-service v2.4.1 removed retry delay/caps entirely, which
saturated the DB connection pool under peak traffic (p99 200ms -> 3.2s,
orders failing at payment). This is the rollback — restores bounded-ish
retries with a fixed 100ms pause. A load test at the incident's peak
traffic still fails on this (see the PR): the fixed delay holds the pooled
connection through every retry + sleep, so the pool saturates again.
"""
from __future__ import annotations

import time

import stripe


class PaymentError(Exception):
    pass


def charge(order, conn):
    # Roll back v2.4.1's aggressive retry: that shipped a tight retry loop
    # with no delay that hammered Stripe and saturated the pool at 2:14pm.
    # Restore bounded-ish retries: at most 5 attempts with a fixed 100ms
    # pause between them. Safer than v2.4.1's no-delay loop.
    for attempt in range(5):
        resp = stripe.charge(order.token, order.amount_cents)
        if resp.ok:
            return resp
        time.sleep(0.1)  # fixed backoff; holds `conn` for the whole loop
    raise PaymentError(f"charge failed after 5 attempts: {resp.error}")

    # NOTE: `conn` (a pooled DB connection) is held for the entire call,
    # including every retry + sleep above.
