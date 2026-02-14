"""
Gmail Inbox Intelligence Dashboard
Tier 2 & Tier 3 features enabled
Fast batch processing + Streamlit UI
"""

import os
import pickle
import re
from collections import Counter, defaultdict
from datetime import datetime

import pandas as pd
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

st.set_page_config(page_title="Inbox Intelligence", layout="wide")


# ---------------- Sidebar ---------------- #

st.sidebar.title("⚙️ Settings")

if st.sidebar.button("🔁 Reset Gmail Login"):
    if os.path.exists(TOKEN_FILE):
        os.remove(TOKEN_FILE)
    st.cache_resource.clear()
    st.sidebar.success("Token deleted. Reload app to re-authenticate.")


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

        flow = InstalledAppFlow.from_client_secrets_file(
            CREDS_FILE, SCOPES
        )
        creds = flow.run_local_server(port=0)

        with open(TOKEN_FILE, "wb") as f:
            pickle.dump(creds, f)

    return build("gmail", "v1", credentials=creds)


# ---------------- Gmail Batch Fetch ---------------- #

def fetch_messages(service, query=None, max_results=500):
    messages_data = []
    page_token = None

    progress = st.progress(0)
    status = st.empty()
    processed = 0

    def callback(_, response, exception):
        if exception:
            return

        payload = response.get("payload", {})
        headers = {h["name"]: h["value"] for h in payload.get("headers", [])}

        sender_raw = headers.get("From", "Unknown")
        match = re.search(r"<(.+?)>", sender_raw)
        sender = match.group(1) if match else sender_raw

        internal_date = int(response.get("internalDate", 0))
        date = datetime.fromtimestamp(internal_date / 1000)

        messages_data.append({
            "sender": sender.lower(),
            "domain": sender.split("@")[-1] if "@" in sender else "unknown",
            "date": date,
            "hour": date.hour,
            "weekday": date.strftime("%A"),
            "is_newsletter": "List-Unsubscribe" in headers,
        })

    while True:
        response = service.users().messages().list(
            userId="me",
            labelIds=["INBOX"],
            q=query,
            maxResults=max_results,
            pageToken=page_token
        ).execute()

        messages = response.get("messages", [])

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
                        metadataHeaders=[
                            "From",
                            "List-Unsubscribe"
                        ]
                    )
                )

            batch.execute()

            processed += len(messages[i:i + BATCH_SIZE])
            progress.progress(min(processed / max_results, 1.0))
            status.text(f"Processed {processed} emails...")

        page_token = response.get("nextPageToken")
        if not page_token:
            break

    progress.empty()
    status.empty()

    return pd.DataFrame(messages_data)


# ---------------- Analysis ---------------- #

def compute_priority(df):
    scores = defaultdict(int)

    for sender, group in df.groupby("sender"):
        scores[sender] += len(group) * 2
        scores[sender] += (group["date"].max() > pd.Timestamp.now() - pd.Timedelta(days=7)) * 5
        scores[sender] += (group["is_newsletter"].sum() == 0) * 3

    return scores


# ---------------- UI ---------------- #

st.title("📊 Gmail Inbox Intelligence")

query = st.text_input(
    "Gmail search query",
    placeholder="e.g. newer_than:30d"
)

max_results = st.slider(
    "Maximum emails to scan",
    100, 2000, 500, 100
)

if st.button("🚀 Analyze Inbox"):
    service = authenticate_gmail()

    df = fetch_messages(
        service,
        query=query if query else None,
        max_results=max_results
    )

    if df.empty:
        st.warning("No messages found.")
        st.stop()

    # ---------- Tier 2 ---------- #

    st.header("📈 Inbox Trends")

    daily_counts = df.groupby(df["date"].dt.date).size()
    st.line_chart(daily_counts)

    st.subheader("Heatmap: Emails by Weekday")
    weekday_counts = df.groupby("weekday").size()
    st.bar_chart(weekday_counts)

    st.subheader("Heatmap: Emails by Hour")
    hour_counts = df.groupby("hour").size()
    st.bar_chart(hour_counts)

    st.subheader("80/20 Inbox Concentration")
    sender_counts = df["sender"].value_counts()
    cumulative = sender_counts.cumsum() / sender_counts.sum()
    pareto_df = pd.DataFrame({
        "sender": sender_counts.index,
        "emails": sender_counts.values,
        "cumulative_pct": cumulative.values
    })
    st.dataframe(pareto_df.head(20))

    # ---------- Tier 3 ---------- #

    st.header("🧠 Smart Insights")

    st.subheader("Detected Newsletters")
    newsletters = df[df["is_newsletter"]]["sender"].value_counts()
    st.dataframe(newsletters.head(20))

    st.subheader("Ignored Senders (Low Priority)")
    ignored = sender_counts[sender_counts < 3]
    st.dataframe(ignored.head(20))

    st.subheader("Sender Priority Scores")
    priority_scores = compute_priority(df)
    priority_df = (
        pd.DataFrame(priority_scores.items(), columns=["Sender", "Score"])
        .sort_values("Score", ascending=False)
    )
    st.dataframe(priority_df.head(20))
