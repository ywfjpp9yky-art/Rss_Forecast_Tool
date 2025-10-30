
import os
import streamlit as st
import pandas as pd
import plotly.express as px
from parser import parse_all_files

PASS = os.getenv("APP_PASSWORD", "")
if PASS:
    if not st.session_state.get("auth_ok"):
        st.title("RSS Forecaster v2")
        st.write("Enter passcode to continue")
        entered = st.text_input("Passcode", type="password")
        if st.button("Unlock") and entered == PASS:
            st.session_state["auth_ok"] = True
        if not st.session_state.get("auth_ok"):
            st.stop()

st.set_page_config(page_title="RSS Forecaster v2", layout="wide")
st.title("RSS Forecaster v2")
st.caption("Upload RSS files, pick hotel and month, get MTD, projected remainder, EOM, and budget pacing.")

with st.sidebar:
    ups = st.file_uploader("Excel Workbook(s) (.xlsx)", type=["xlsx"], accept_multiple_files=True)
    today = pd.to_datetime(st.date_input("Today", pd.Timestamp.today().date()))
    pace_adj = st.slider("Pace adjustment on remainder (%)", -30.0, 30.0, 0.0, 1.0)

def pace(df: pd.DataFrame, today: pd.Timestamp, adj: float):
    df = df.copy()
    df["date"] = pd.to_datetime(df["date"])
    month_end = df["date"].max().normalize()
    mtd = df[df["date"] <= today]
    rem = df[(df["date"] > today) & (df["date"] <= month_end)]
    def calc(col):
        if col not in df.columns: return {"mtd":0.0,"rest":0.0,"eom":0.0}
        base = mtd[col].sum()
        if rem.empty: rest = 0.0
        else:
            wd = mtd.assign(wd=mtd["date"].dt.dayofweek).groupby("wd")[col].mean()
            mean = mtd[col].mean() if len(mtd) else 0.0
            rest = sum(float(wd.get(d.dayofweek, mean)) for d in rem["date"])
        rest *= 1.0 + adj/100.0
        return {"mtd":float(base), "rest":float(rest), "eom":float(base+rest)}
    o = calc("overnight_rev"); dly = calc("daily_rev")
    total = {"mtd":o["mtd"]+dly["mtd"], "rest":o["rest"]+dly["rest"]}
    total["eom"] = total["mtd"] + total["rest"]
    out = {"overnight_rev":o, "daily_rev":dly, "total":total}
    if "budget" in df.columns:
        out["budget"] = {"mtd": float(mtd["budget"].sum()), "month": float(df["budget"].sum())}
    return out

if not ups:
    st.info("Upload one or more RSS workbooks. Sheet tabs should be named like RSS_Oct, RSS_Nov, etc.")
else:
    files = [(u.name, u.read()) for u in ups]
    parsed = parse_all_files(files)
    if not parsed:
        st.error("No RSS_* month sheets detected.")
    else:
        hotel = st.selectbox("Hotel", sorted(parsed.keys()))
        sheet = st.selectbox("Month sheet", sorted(parsed[hotel].keys()))
        ps = parsed[hotel][sheet]
        df = ps.daily.copy()
        st.subheader(ps.hotel_name or "Hotel")
        st.caption(f"{ps.month_sheet} — {ps.month:02d}/{ps.year}")
        st.dataframe(df.head(15))
        if "total_rev" in df.columns:
            st.plotly_chart(px.bar(df, x="date", y="total_rev", title="Total Revenue by Day"), use_container_width=True)
        sums = pace(df, today, pace_adj)
        c1,c2,c3,c4 = st.columns(4)
        c1.metric("Revenue MTD", f"${sums['total']['mtd']:,.0f}")
        c2.metric("Projected Remainder", f"${sums['total']['rest']:,.0f}")
        c3.metric("EOM Projection", f"${sums['total']['eom']:,.0f}")
        if "budget" in sums:
            c4.metric("Vs Budget (Month)", f"${sums['total']['eom']-sums['budget']['month']:,.0f}")
        else:
            c4.metric("Vs Budget (Month)", "N/A")
        st.download_button("Download parsed daily CSV", df.to_csv(index=False).encode("utf-8"),
                           file_name=f"{ps.hotel_name.replace(' ','_')}_{ps.month_sheet}_daily.csv", mime="text/csv")
