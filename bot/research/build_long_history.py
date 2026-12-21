"""Rebuild bot/logs/portfolio/long_history.csv (#371), the monthly US history the research scripts and planner.py read.
It wasn't in git (bot/logs/ is ignored), wasn't synced to the cloud, and nothing built it, so it couldn't be reproduced.

Source: Robert Shiller's "U.S. Stock Markets 1871-Present and CAPE Ratio" (ie_data.xls), linked from
http://www.econ.yale.edu/~shiller/data.htm -> https://shillerdata.com/ ("Download" for ie_data.xls). Download it by
hand (it's an Excel file, about 1.7 MB) and pass its path:

    python bot/research/build_long_history.py path/to/ie_data.xls

Output columns (monthly, as decimals, nominal like before): Stocks = S&P Composite total return, from Shiller's real
total-return price index times the change in CPI; Bonds = his "Monthly Total Bond Returns" (10-year Treasury);
Inflation = change in CPI. Months without a bond return yet (the newest one or two, still being filled in) are left out.
Needs xlrd (pip install xlrd==2.0.1). Version used Dec 20, 2026: file last saved Dec 4, 2026,
sha256 fff204626299078fb5ddfa31272739579de493f8e8a68efdf2ebcdc33578f447 (Shiller updates it monthly).
"""
import hashlib
import os
import sys

import pandas as pd
import xlrd

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "..", "logs", "portfolio", "long_history.csv")


def build(path):
    s = xlrd.open_workbook(path).sheet_by_name("Data")
    head = [str(c.value).strip() for c in s.row(7)]
    assert head[:5] == ["Date", "P", "D", "E", "CPI"] and head[9] == "Price" and head[17] == "Returns", f"layout changed: {head[:20]}"
    rows = []
    for r in range(8, s.nrows):
        date, cpi, tr, bond = (s.cell_value(r, c) for c in (0, 4, 9, 17))
        if not isinstance(date, float) or not all(isinstance(x, float) and x > 0 for x in (cpi, tr)):
            continue
        year, month = int(date), int(round((date - int(date)) * 100))
        rows.append((pd.Timestamp(year, month, 1) + pd.offsets.MonthEnd(0), cpi, tr, bond if isinstance(bond, float) and bond > 0 else None))
    df = pd.DataFrame(rows, columns=["Date", "CPI", "RealTR", "BondGross"]).set_index("Date").sort_index()
    infl = df["CPI"].pct_change()
    stocks = (df["RealTR"] / df["RealTR"].shift(1)) * (1 + infl) - 1
    out = pd.DataFrame({"Stocks": stocks, "Bonds": df["BondGross"] - 1, "Inflation": infl}).dropna()
    assert out.index.is_monotonic_increasing and (out.index.to_series().diff().dt.days.dropna() <= 31).all(), "gap in months"
    assert out.abs().max().max() < 1, "a monthly return over 100% looks like bad data"
    return out


if __name__ == "__main__":
    src = sys.argv[1]
    print("source sha256", hashlib.sha256(open(src, "rb").read()).hexdigest())
    L = build(src)
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    L.to_csv(OUT)
    print(f"wrote {os.path.relpath(OUT)}: {len(L)} months, {L.index[0]:%Y-%m} to {L.index[-1]:%Y-%m}")
