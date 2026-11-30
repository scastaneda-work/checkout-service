"""Payment charge handler for the checkout service.

Pulled from a connection-pool saturation incident on 2026-11-18: a 2:14pm
deploy of payment-service v2.4.1 removed retry delay/caps entirely, which
saturated the DB connection pool under peak traffic (p99 200ms -> 3.2s,
orders failing at payment). This file is mid-incident-response: the rollback
below still has a flaw a load test catches (see the PR).
"""
from __future__ import annotations

import time

import stripe


class PaymentError(Exception):
    pass


def charge(order, conn):
    # Roll back v2.4.1's aggressive retry: that shipped a tight retry loop
    # with no delay that hammered Stripe and saturated the pool at 2:14pm.
    # v2.4.1 (reverted): retry immediately, forever, until Stripe answers.
    while True:
        resp = stripe.charge(order.token, order.amount_cents)
        if resp.ok:
            return resp
        # no delay, no cap — this is what took us down
