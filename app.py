"""
Gmail Inbox Intelligence Dashboard
Enhanced with session caching, reply rates, thread depth,
date range picker, better visualizations, and vectorized priority scoring.
"""

import os
import pickle
import re
from collections import defaultdict
from datetime import datetime, date, timedelta

import pandas as pd
import altair as alt
import streamlit as st

from googleapiclient.discovery import build
from googleapiclient.http import BatchHttpRequest
from google_auth_oauthlib.flow import InstalledAppFlow
from google.auth.transport.requests import Request


# ---------------- Config ---------------- #

SCOPES = ["https://www.googleapis.com/auth/gmail.readonly"]
TOKEN_FILE = "token.pickle"
CREDS_FILE = "credentials.json"

BATCH_SIZE = 50
GMAIL_BATCH_URI = "https://gmail.googleapis.com/batch"


# ---------------- Page ---------------- #

st.set_page_config(
    page_title="Inbox Intelligence",
    layout="wide",
    initial_sidebar_state="expanded",
)

# Custom CSS for cleaner look
st.markdown("""
<style>
    .section-divider {
        border: none;
        border-top: 1px solid rgba(128,128,128,0.2);
        margin: 24px 0;
    }
</style>
""", unsafe_allow_html=True)


# ---------------- Sidebar ---------------- #

st.sidebar.title("⚙️ Settings")

if st.sidebar.button("🔁 Reset Gmail Login"):
    if os.path.exists(TOKEN_FILE):
        os.remove(TOKEN_FILE)
    st.cache_resource.clear()
    for key in list(st.session_state.keys()):
        del st.session_state[key]
    st.sidebar.success("Token deleted. Reload app to re-authenticate.")

if st.sidebar.button("🗑️ Clear Cached Data"):
    for key in ["inbox_df", "sent_df", "fetch_date"]:
        st.session_state.pop(key, None)
    st.sidebar.success("Cached data cleared.")


# ---------------- Auth ---------------- #

@st.cache_resource
def authenticate_gmail():
    creds = None

    if os.path.exists(TOKEN_FILE):
        with open(TOKEN_FILE, "rb") as f:
            creds = pickle.load(f)

    try:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())

        if not creds or not creds.valid:
            raise Exception("Invalid credentials")

    except Exception:
        if os.path.exists(TOKEN_FILE):
            os.remove(TOKEN_FILE)

        flow = InstalledAppFlow.from_client_secrets_file(CREDS_FILE, SCOPES)
        creds = flow.run_local_server(port=0)

        with open(TOKEN_FILE, "wb") as f:
            pickle.dump(creds, f)

    return build("gmail", "v1", credentials=creds)


# ---------------- Gmail Batch Fetch ---------------- #

def build_date_query(start_date: date, end_date: date) -> str:
    """Convert date range to Gmail query string."""
    after = start_date.strftime("%Y/%m/%d")
    before = (end_date + timedelta(days=1)).strftime("%Y/%m/%d")
    return f"after:{after} before:{before}"


def fetch_messages(service, label_ids, query=None, max_results=500, label="inbox"):
    """
    Fetch messages from Gmail using batch requests.
    Tracks actual page counts for accurate progress.
    Returns a DataFrame.
    """
    messages_data = []
    page_token = None

    progress = st.progress(0)
    status = st.empty()
    processed = 0
    total_fetched = 0

    # First pass: count total available (up to max_results)
    # We'll update progress dynamically as pages come in.

    def callback(_, response, exception):
        if exception:
            return

        payload = response.get("payload", {})
        headers = {h["name"]: h["value"] for h in payload.get("headers", [])}

        sender_raw = headers.get("From", "Unknown")
        match = re.search(r"<(.+?)>", sender_raw)
        sender = match.group(1) if match else sender_raw

        internal_date = int(response.get("internalDate", 0))
        dt = datetime.fromtimestamp(internal_date / 1000)

        thread_id = response.get("threadId", "")

        messages_data.append({
            "id": response.get("id", ""),
            "thread_id": thread_id,
            "sender": sender.lower().strip(),
            "domain": sender.split("@")[-1].lower() if "@" in sender else "unknown",
            "date": dt,
            "hour": dt.hour,
            "weekday": dt.strftime("%A"),
            "is_newsletter": "List-Unsubscribe" in headers,
            "subject": headers.get("Subject", ""),
        })

    while True:
        response = service.users().messages().list(
            userId="me",
            labelIds=label_ids,
            q=query,
            maxResults=min(BATCH_SIZE * 10, max_results - total_fetched),
            pageToken=page_token
        ).execute()

        messages = response.get("messages", [])
        total_fetched += len(messages)

        for i in range(0, len(messages), BATCH_SIZE):
            batch = BatchHttpRequest(
                callback=callback,
                batch_uri=GMAIL_BATCH_URI
            )

            for msg in messages[i:i + BATCH_SIZE]:
                batch.add(
                    service.users().messages().get(
                        userId="me",
                        id=msg["id"],
                        format="metadata",
                        metadataHeaders=["From", "To", "List-Unsubscribe", "Subject"]
                    )
                )

            batch.execute()

            processed += len(messages[i:i + BATCH_SIZE])
            # Progress based on actual fetched vs max_results ceiling
            progress.progress(min(processed / max_results, 1.0))
            status.text(f"[{label}] Fetched {processed} emails...")

        page_token = response.get("nextPageToken")
        if not page_token or total_fetched >= max_results:
            break

    progress.empty()
    status.empty()

    return pd.DataFrame(messages_data)


def fetch_sent_messages(service, query=None, max_results=500):
    """Fetch sent messages to compute reply rates."""
    return fetch_messages(
        service,
        label_ids=["SENT"],
        query=query,
        max_results=max_results,
        label="sent"
    )


# ---------------- Analysis ---------------- #

def compute_thread_depth(inbox_df: pd.DataFrame) -> pd.DataFrame:
    """Count messages per thread to find deep/important threads."""
    thread_counts = (
        inbox_df.groupby("thread_id")
        .agg(
            thread_depth=("id", "count"),
            senders=("sender", lambda x: x.nunique()),
            latest=("date", "max"),
        )
        .reset_index()
    )
    return thread_counts


def compute_reply_rate(inbox_df: pd.DataFrame, sent_df: pd.DataFrame) -> pd.DataFrame:
    """
    For each inbox sender, check what fraction of their threads
    you replied to (i.e. the thread appears in sent as well).
    """
    if sent_df.empty:
        return pd.DataFrame(columns=["sender", "received", "replied_threads", "reply_rate"])

    sent_threads = set(sent_df["thread_id"].dropna().unique())

    reply_stats = (
        inbox_df.groupby("sender")
        .agg(
            received=("id", "count"),
            total_threads=("thread_id", "nunique"),
            replied_threads=("thread_id", lambda x: x.nunique() if set(x.unique()) & sent_threads else sum(
                1 for t in x.unique() if t in sent_threads
            )),
        )
        .reset_index()
    )

    reply_stats["reply_rate"] = (
        reply_stats["replied_threads"] / reply_stats["total_threads"].clip(lower=1)
    ).round(3)

    return reply_stats.sort_values("received", ascending=False)


def compute_priority_vectorized(inbox_df: pd.DataFrame, reply_df: pd.DataFrame) -> pd.DataFrame:
    """
    Vectorized priority scoring:
      - volume:      2 pts per email
      - recency:     5 pts if sender emailed in last 7 days
      - not_newsletter: 3 pts if no newsletters detected
      - reply_boost: 10 pts weighted by reply rate (max 10)
    """
    now = pd.Timestamp.now()
    week_ago = now - pd.Timedelta(days=7)

    agg = inbox_df.groupby("sender").agg(
        volume=("id", "count"),
        max_date=("date", "max"),
        newsletter_count=("is_newsletter", "sum"),
    ).reset_index()

    agg["recency_score"] = (agg["max_date"] > week_ago).astype(int) * 5
    agg["volume_score"] = agg["volume"] * 2
    agg["newsletter_penalty"] = (agg["newsletter_count"] > 0).astype(int) * -3

    # Merge reply rates
    if not reply_df.empty:
        agg = agg.merge(
            reply_df[["sender", "reply_rate"]],
            on="sender",
            how="left"
        )
        agg["reply_rate"] = agg["reply_rate"].fillna(0)
        agg["reply_score"] = (agg["reply_rate"] * 10).round(1)
    else:
        agg["reply_rate"] = 0
        agg["reply_score"] = 0

    agg["priority_score"] = (
        agg["volume_score"]
        + agg["recency_score"]
        + agg["newsletter_penalty"]
        + agg["reply_score"]
    )

    return agg.sort_values("priority_score", ascending=False)


# ---------------- Chart Helpers ---------------- #

CHART_THEME = {
    "primary": "#4f8ef7",
    "secondary": "#f7914f",
    "success": "#4fc97f",
    "danger": "#f74f4f",
    "bg": "#f8f9fa",
}


def bar_chart(data: pd.DataFrame, x: str, y: str, title: str, color=None, horizontal=False):
    color = color or CHART_THEME["primary"]
    if horizontal:
        chart = alt.Chart(data).mark_bar(color=color, cornerRadiusTopRight=4, cornerRadiusBottomRight=4).encode(
            x=alt.X(x, title=x),
            y=alt.Y(y, sort="-x", title=y),
            tooltip=[y, x],
        )
    else:
        chart = alt.Chart(data).mark_bar(color=color, cornerRadiusTopLeft=4, cornerRadiusTopRight=4).encode(
            x=alt.X(x, title=x),
            y=alt.Y(y, title=y),
            tooltip=[x, y],
        )
    return chart.properties(title=title, height=300).configure_axis(
        labelFontSize=12, titleFontSize=13
    ).configure_title(fontSize=15)


# ---------------- UI ---------------- #

st.title("📊 Gmail Inbox Intelligence")
st.caption("Analyze your inbox patterns, reply behaviour, and sender priority — without reading your emails.")

st.markdown("---")

# ---------- Controls ---------- #

fetch_mode = st.radio(
    "Fetch mode",
    ["📅 Date range", "📬 All emails (no date filter)"],
    horizontal=True,
    help="'All emails' ignores date filters and fetches everything up to the count limit."
)

all_emails_mode = fetch_mode == "📬 All emails (no date filter)"

col1, col2, col3 = st.columns([2, 2, 1])

with col1:
    if all_emails_mode:
        st.info("📬 Fetching all emails — date filter disabled.")
        start_date = None
        end_date = None
        date_query = None
    else:
        date_range = st.date_input(
            "📅 Date range",
            value=(date.today() - timedelta(days=30), date.today()),
            max_value=date.today(),
            help="Emails within this range will be fetched from your inbox."
        )
        if isinstance(date_range, (list, tuple)) and len(date_range) == 2:
            start_date, end_date = date_range
        else:
            start_date = date.today() - timedelta(days=30)
            end_date = date.today()
        date_query = build_date_query(start_date, end_date)

with col2:
    if all_emails_mode:
        max_results = st.slider(
            "Maximum emails to scan",
            100, 10000, 2000, 100,
            help="No date cap — this is the only limit on how many emails are fetched."
        )
    else:
        max_results = st.slider(
            "Maximum emails to scan",
            100, 2000, 500, 100,
            help="Higher values give better insights but take longer."
        )

with col3:
    include_sent = st.checkbox(
        "Include sent mail",
        value=True,
        help="Required for reply rate analysis."
    )

# Show cached data info
if "fetch_date" in st.session_state:
    st.info(
        f"📦 Using cached data from **{st.session_state['fetch_date']}**. "
        f"Click 'Clear Cached Data' in the sidebar to re-fetch."
    )

run_col, _ = st.columns([1, 4])
with run_col:
    run = st.button("🚀 Analyze Inbox", type="primary", use_container_width=True)

# ---------- Fetch (with session cache) ---------- #

if run:
    service = authenticate_gmail()

    with st.spinner("Fetching inbox..."):
        inbox_df = fetch_messages(
            service,
            label_ids=["INBOX"],
            query=date_query,
            max_results=max_results,
            label="inbox",
        )
        st.session_state["inbox_df"] = inbox_df

    if include_sent:
        with st.spinner("Fetching sent mail..."):
            sent_df = fetch_sent_messages(
                service,
                query=date_query,
                max_results=max_results,
            )
            st.session_state["sent_df"] = sent_df
    else:
        st.session_state["sent_df"] = pd.DataFrame()

    st.session_state["fetch_date"] = datetime.now().strftime("%Y-%m-%d %H:%M")
    mode_label = "all emails" if all_emails_mode else f"{start_date} → {end_date}"
    st.success(f"✅ Fetched {len(inbox_df)} inbox emails ({mode_label}).")

# ---------- Analysis (only if data is in session) ---------- #

if "inbox_df" in st.session_state:
    inbox_df: pd.DataFrame = st.session_state["inbox_df"]
    sent_df: pd.DataFrame = st.session_state.get("sent_df", pd.DataFrame())

    if inbox_df.empty:
        st.warning("No messages found.")
        st.stop()

    # Precompute
    reply_df = compute_reply_rate(inbox_df, sent_df)
    priority_df = compute_priority_vectorized(inbox_df, reply_df)
    thread_df = compute_thread_depth(inbox_df)

    # ---------- Top Metrics ---------- #

    st.markdown("---")
    st.header("📌 Overview")

    m1, m2, m3, m4, m5 = st.columns(5)
    m1.metric("Total Emails", f"{len(inbox_df):,}")
    m2.metric("Unique Senders", f"{inbox_df['sender'].nunique():,}")
    m3.metric("Newsletters", f"{inbox_df['is_newsletter'].sum():,}")
    m4.metric("Unique Threads", f"{inbox_df['thread_id'].nunique():,}")
    if not sent_df.empty:
        overall_rate = (
            inbox_df["thread_id"].isin(sent_df["thread_id"]).sum()
            / inbox_df["thread_id"].nunique()
        )
        m5.metric("Overall Reply Rate", f"{overall_rate:.0%}")
    else:
        m5.metric("Overall Reply Rate", "N/A")

    # ---------- CSV Download ---------- #

    csv_data = inbox_df.drop(columns=["id", "thread_id"], errors="ignore").to_csv(index=False)
    st.download_button(
        label="⬇️ Download inbox data as CSV",
        data=csv_data,
        file_name=f"inbox_{start_date}_{end_date}.csv",
        mime="text/csv",
    )

    # ---------- Inbox Trends ---------- #

    st.markdown("---")
    st.header("📈 Inbox Trends")

    trend_col1, trend_col2 = st.columns(2)

    with trend_col1:
        daily = (
            inbox_df.groupby(inbox_df["date"].dt.date)
            .size()
            .reset_index(name="emails")
            .rename(columns={"date": "Date"})
        )
        daily["Date"] = pd.to_datetime(daily["Date"])

        line = alt.Chart(daily).mark_area(
            color=CHART_THEME["primary"],
            opacity=0.3,
            line={"color": CHART_THEME["primary"], "strokeWidth": 2},
        ).encode(
            x=alt.X("Date:T", title="Date"),
            y=alt.Y("emails:Q", title="Emails"),
            tooltip=["Date:T", "emails:Q"],
        ).properties(title="Daily Email Volume", height=280)

        st.altair_chart(line, use_container_width=True)

    with trend_col2:
        weekday_order = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
        weekday = (
            inbox_df.groupby("weekday")
            .size()
            .reindex(weekday_order)
            .reset_index(name="emails")
        )

        wd_chart = alt.Chart(weekday).mark_bar(
            cornerRadiusTopLeft=4, cornerRadiusTopRight=4, color=CHART_THEME["secondary"]
        ).encode(
            x=alt.X("weekday:N", sort=weekday_order, title="Day"),
            y=alt.Y("emails:Q", title="Emails"),
            tooltip=["weekday:N", "emails:Q"],
        ).properties(title="Emails by Day of Week", height=280)

        st.altair_chart(wd_chart, use_container_width=True)

    hour_df = (
        inbox_df.groupby("hour")
        .size()
        .reset_index(name="emails")
    )

    hour_chart = alt.Chart(hour_df).mark_bar(
        cornerRadiusTopLeft=3, cornerRadiusTopRight=3, color=CHART_THEME["success"]
    ).encode(
        x=alt.X("hour:O", title="Hour of Day (0–23)"),
        y=alt.Y("emails:Q", title="Emails"),
        tooltip=["hour:O", "emails:Q"],
    ).properties(title="Emails by Hour", height=220)

    st.altair_chart(hour_chart, use_container_width=True)

    # ---------- Sender Breakdown ---------- #

    st.markdown("---")
    st.header("👥 Sender Breakdown")

    sender_counts = (
        inbox_df.groupby("sender")
        .size()
        .reset_index(name="emails")
        .sort_values("emails", ascending=False)
    )

    # Top 20 senders chart
    top20 = sender_counts.head(20)
    top20_chart = alt.Chart(top20).mark_bar(
        cornerRadiusTopRight=4, cornerRadiusBottomRight=4, color=CHART_THEME["primary"]
    ).encode(
        x=alt.X("emails:Q", title="Emails"),
        y=alt.Y("sender:N", sort="-x", title="Sender"),
        tooltip=["sender:N", "emails:Q"],
    ).properties(title="Top 20 Senders", height=420)

    st.altair_chart(top20_chart, use_container_width=True)

    # Full sender table
    with st.expander("📋 All senders (full table)", expanded=False):
        st.dataframe(sender_counts, use_container_width=True, height=400)

    # 80/20 pareto
    st.subheader("80/20 Inbox Concentration")
    pareto = sender_counts.copy()
    pareto["cumulative_pct"] = (pareto["emails"].cumsum() / pareto["emails"].sum() * 100).round(1)
    n_for_80 = (pareto["cumulative_pct"] <= 80).sum() + 1
    st.caption(
        f"**{n_for_80} senders** account for 80% of your inbox. "
        f"That's {n_for_80 / len(pareto):.0%} of your {len(pareto)} unique senders."
    )
    st.dataframe(pareto.head(30), use_container_width=True)

    # ---------- Reply Rate ---------- #

    if not sent_df.empty:
        st.markdown("---")
        st.header("↩️ Reply Rate by Sender")
        st.caption(
            "Senders whose threads you actually reply to — the strongest signal of what matters in your inbox."
        )

        top_replied = reply_df[reply_df["received"] >= 3].sort_values("reply_rate", ascending=False).head(25)

        reply_chart = alt.Chart(top_replied).mark_bar(
            cornerRadiusTopRight=4, cornerRadiusBottomRight=4
        ).encode(
            x=alt.X("reply_rate:Q", title="Reply Rate", axis=alt.Axis(format="%")),
            y=alt.Y("sender:N", sort="-x", title="Sender"),
            color=alt.Color(
                "reply_rate:Q",
                scale=alt.Scale(scheme="greens"),
                legend=None,
            ),
            tooltip=[
                "sender:N",
                alt.Tooltip("reply_rate:Q", format=".0%", title="Reply Rate"),
                alt.Tooltip("received:Q", title="Received"),
                alt.Tooltip("replied_threads:Q", title="Replied Threads"),
            ],
        ).properties(title="Top Senders by Reply Rate (min. 3 emails)", height=480)

        st.altair_chart(reply_chart, use_container_width=True)

        # Ignored senders — high volume, zero replies
        ignored = reply_df[(reply_df["received"] >= 5) & (reply_df["reply_rate"] == 0)].head(20)
        if not ignored.empty:
            with st.expander(f"🚫 High-volume senders you never reply to ({len(ignored)})", expanded=False):
                st.dataframe(ignored[["sender", "received", "replied_threads", "reply_rate"]], use_container_width=True)

    # ---------- Thread Depth ---------- #

    st.markdown("---")
    st.header("🧵 Thread Depth Analysis")
    st.caption("Long threads signal active, important conversations.")

    depth_dist = (
        thread_df.groupby("thread_depth")
        .size()
        .reset_index(name="count")
        .sort_values("thread_depth")
    )

    depth_chart = alt.Chart(depth_dist.head(20)).mark_bar(
        cornerRadiusTopLeft=4, cornerRadiusTopRight=4, color=CHART_THEME["secondary"]
    ).encode(
        x=alt.X("thread_depth:O", title="Messages in Thread"),
        y=alt.Y("count:Q", title="Number of Threads"),
        tooltip=["thread_depth:O", "count:Q"],
    ).properties(title="Thread Depth Distribution", height=280)

    st.altair_chart(depth_chart, use_container_width=True)

    # Deep threads
    deep_threads = thread_df[thread_df["thread_depth"] >= 5].sort_values("thread_depth", ascending=False)
    st.caption(f"**{len(deep_threads)}** threads have 5+ messages.")
    with st.expander("View deep threads", expanded=False):
        st.dataframe(deep_threads, use_container_width=True)

    # ---------- Smart Priority ---------- #

    st.markdown("---")
    st.header("🏆 Sender Priority Scores")
    st.caption(
        "Priority = volume (2×) + recency (+5) − newsletter penalty (−3) + reply rate (up to +10). "
        "Vectorized, no Python loops."
    )

    top_priority = priority_df.head(25)

    priority_chart = alt.Chart(top_priority).mark_bar(
        cornerRadiusTopRight=4, cornerRadiusBottomRight=4
    ).encode(
        x=alt.X("priority_score:Q", title="Priority Score"),
        y=alt.Y("sender:N", sort="-x", title="Sender"),
        color=alt.Color(
            "reply_rate:Q",
            scale=alt.Scale(scheme="blues"),
            legend=alt.Legend(title="Reply Rate"),
        ),
        tooltip=[
            "sender:N",
            alt.Tooltip("priority_score:Q", title="Score"),
            alt.Tooltip("volume_score:Q", title="Volume Score"),
            alt.Tooltip("recency_score:Q", title="Recency Score"),
            alt.Tooltip("reply_score:Q", title="Reply Score"),
            alt.Tooltip("reply_rate:Q", format=".0%", title="Reply Rate"),
        ],
    ).properties(title="Top 25 Senders by Priority Score (color = reply rate)", height=500)

    st.altair_chart(priority_chart, use_container_width=True)

    with st.expander("📋 Full priority score table", expanded=False):
        display_cols = ["sender", "priority_score", "volume_score", "recency_score",
                        "reply_score", "newsletter_penalty", "reply_rate"]
        st.dataframe(
            priority_df[display_cols].round(2),
            use_container_width=True,
            height=400,
        )

    # ---------- Newsletters ---------- #

    st.markdown("---")
    st.header("📰 Newsletter Senders")

    newsletters = inbox_df[inbox_df["is_newsletter"]]["sender"].value_counts().reset_index()
    newsletters.columns = ["sender", "count"]

    if newsletters.empty:
        st.info("No newsletters detected in this date range.")
    else:
        nl_chart = alt.Chart(newsletters.head(20)).mark_bar(
            cornerRadiusTopRight=4, cornerRadiusBottomRight=4, color=CHART_THEME["danger"]
        ).encode(
            x=alt.X("count:Q", title="Emails"),
            y=alt.Y("sender:N", sort="-x", title="Sender"),
            tooltip=["sender:N", "count:Q"],
        ).properties(title="Top Newsletter Senders", height=350)

        st.altair_chart(nl_chart, use_container_width=True)