"""Exchange rates from the European Central Bank, via the free Frankfurter API (JSON,)."""

import requests
import streamlit as st

CURRENCIES = ["CHF", "EUR", "USD", "GBP"]


@st.cache_data(ttl=6 * 3600)  # function for conversion only updated once a day
def rate_to_chf(currency: str, day: str) -> float:
    """How many CHF one unit of `currency` was worth on `day` (ECB reference rate)."""
    if currency == "CHF":
        return 1.0
    resp = requests.get(f"https://api.frankfurter.dev/v1/{day}",
                        params={"base": currency, "symbols": "CHF"}, timeout=8)
    resp.raise_for_status()  # stop with an error if the API didn't answer properly
    return resp.json()["rates"]["CHF"]    # to be picked up later in split.py
