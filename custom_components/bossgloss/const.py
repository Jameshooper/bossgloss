"""Constants for the Boss Gloss integration."""

from __future__ import annotations

from datetime import timedelta

DOMAIN = "bossgloss"

CONF_CUSTOMER = "customer"

API_URL = "https://customer-api.bossgloss.fi"
PORTAL_URL = "https://oma.bossgloss.fi"

# Plans and washes change seldom; opening hours a few times a day at most.
UPDATE_INTERVAL = timedelta(minutes=30)
RECENT_WASHES = 5
