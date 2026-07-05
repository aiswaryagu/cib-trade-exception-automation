"""
Generates synthetic CIB operations data: trades, settlements, client reference,
instrument reference, and FX rates. Deliberately injects realistic reconciliation
breaks (missing settlements, value/quantity mismatches, currency issues, KYC
problems, duplicates, late settlement) so the downstream engine has real work to do.

All data is synthetic. No real client, trade, or counterparty information is used.
"""
import random
import string
from datetime import datetime, timedelta
import numpy as np
import pandas as pd
from faker import Faker

fake = Faker()
Faker.seed(42)
random.seed(42)
np.random.seed(42)

N_TRADES = 2000
N_CLIENTS = 150
N_INSTRUMENTS = 200
TRADE_DATE = datetime(2026, 7, 1)

ASSET_CLASSES = ["Equity", "Bond", "FX", "Derivative", "Fund", "ETF"]
CURRENCIES = ["GBP", "USD", "EUR", "JPY", "CHF"]
BOOKING_SYSTEMS = ["MUREX", "CALYPSO", "SUMMIT", "INTERNAL_OMS"]
CUSTODIANS = ["Euroclear", "Clearstream", "BNY Mellon", "State Street", "Citi Custody"]
KYC_STATUSES = ["valid"] * 17 + ["expired", "incomplete", "blocked"]


def gen_client_reference():
    rows = []
    for i in range(N_CLIENTS):
        rows.append({
            "client_id": f"CL{i:05d}",
            "client_name": fake.company(),
            "kyc_status": random.choice(KYC_STATUSES),
            "risk_rating": random.choice(["Low", "Medium", "High"]),
            "onboarding_date": fake.date_between(start_date="-5y", end_date="-30d"),
        })
    return pd.DataFrame(rows)


def gen_instrument_reference():
    rows = []
    for i in range(N_INSTRUMENTS):
        rows.append({
            "instrument_id": f"INS{i:05d}",
            "isin": fake.bothify(text="??##########").upper(),
            "asset_class": random.choice(ASSET_CLASSES),
            "currency": random.choice(CURRENCIES),
        })
    return pd.DataFrame(rows)


def gen_fx_rates():
    base = {"GBP": 1.0, "USD": 1.27, "EUR": 1.17, "JPY": 190.5, "CHF": 1.13}
    rows = []
    for ccy, rate in base.items():
        rows.append({"currency": ccy, "fx_rate_to_gbp": round(1 / rate, 6) if ccy != "GBP" else 1.0})
    return pd.DataFrame(rows)


def gen_trades(clients_df, instruments_df):
    rows = []
    for i in range(N_TRADES):
        client = clients_df.sample(1).iloc[0]
        instrument = instruments_df.sample(1).iloc[0]
        qty = random.randint(100, 8000)
        price = round(random.uniform(1, 300), 4)
        settle_offset = random.choice([1, 1, 2, 2, 3])
        rows.append({
            "trade_id": f"TRD{i:06d}",
            "trade_date": TRADE_DATE.date(),
            "settlement_date": (TRADE_DATE + timedelta(days=settle_offset)).date(),
            "client_id": client["client_id"],
            "instrument_id": instrument["instrument_id"],
            "asset_class": instrument["asset_class"],
            "buy_sell": random.choice(["BUY", "SELL"]),
            "quantity": qty,
            "price": price,
            "trade_value": round(qty * price, 2),
            "currency": instrument["currency"],
            "booking_system": random.choice(BOOKING_SYSTEMS),
            "status": "booked",
        })
    return pd.DataFrame(rows)


def gen_settlements(trades_df):
    """Builds settlement records from trades, injecting controlled breaks."""
    rows = []
    break_log = []

    for _, t in trades_df.iterrows():
        r = random.random()
        settle_date = t["settlement_date"]
        qty = t["quantity"]
        value = t["trade_value"]
        currency = t["currency"]
        status = "settled"
        trade_id = t["trade_id"]

        if r < 0.03:
            # Missing settlement entirely - skip this trade
            break_log.append((trade_id, "missing_settlement"))
            continue
        elif r < 0.06:
            # Quantity mismatch
            qty = qty - random.choice([-500, -100, 50, 100, 500])
            value = round(qty * t["price"], 2)
            break_log.append((trade_id, "quantity_mismatch"))
        elif r < 0.09:
            # Value mismatch (price discrepancy, not quantity driven)
            value = round(value * random.uniform(1.001, 1.05), 2)
            break_log.append((trade_id, "value_mismatch"))
        elif r < 0.11:
            # Currency mismatch
            currency = random.choice([c for c in CURRENCIES if c != currency])
            break_log.append((trade_id, "currency_mismatch"))
        elif r < 0.15:
            # Late settlement
            settle_date = t["settlement_date"] + timedelta(days=random.randint(1, 5))
            break_log.append((trade_id, "late_settlement"))
        elif r < 0.165:
            # Duplicate settlement record (append twice)
            break_log.append((trade_id, "duplicate_trade"))

        rows.append({
            "settlement_id": f"STL{len(rows):06d}",
            "trade_id": trade_id,
            "settlement_date": settle_date,
            "settled_quantity": qty,
            "settled_value": value,
            "settlement_currency": currency,
            "custodian": random.choice(CUSTODIANS),
            "settlement_status": status,
        })

        if r < 0.23 and r >= 0.21:
            dup = rows[-1].copy()
            dup["settlement_id"] = f"STL{len(rows):06d}"
            rows.append(dup)

    return pd.DataFrame(rows), break_log


def main():
    clients_df = gen_client_reference()
    instruments_df = gen_instrument_reference()
    fx_df = gen_fx_rates()
    trades_df = gen_trades(clients_df, instruments_df)
    settlements_df, break_log = gen_settlements(trades_df)

    out = "data/raw"
    trades_df.to_csv(f"{out}/trades.csv", index=False)
    settlements_df.to_csv(f"{out}/settlements.csv", index=False)
    clients_df.to_csv(f"{out}/client_reference.csv", index=False)
    instruments_df.to_csv(f"{out}/instrument_reference.csv", index=False)
    fx_df.to_csv(f"{out}/fx_rates.csv", index=False)

    print(f"Trades: {len(trades_df)}")
    print(f"Settlements: {len(settlements_df)}")
    print(f"Injected breaks: {len(break_log)}")
    from collections import Counter
    for btype, count in Counter([b[1] for b in break_log]).items():
        print(f"  {btype}: {count}")


if __name__ == "__main__":
    main()
