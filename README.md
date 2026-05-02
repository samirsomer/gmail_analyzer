# 📧 Gmail Inbox Intelligence Dashboard

A fast, read-only **Streamlit dashboard** that analyzes your Gmail inbox and turns raw emails into **actionable insights**.

Built on top of the **Gmail API**, optimized with **batch requests**, and designed to answer a simple question:

> **"Where does my inbox time actually go?"**

---

## ✨ Features

### 🚀 Performance

* ⚡ Gmail **batch API requests** (5–10× faster than naive scans)
* 🧠 Minimal metadata fetch — no email bodies ever downloaded
* 📦 **Session caching** — re-running analysis reuses fetched data without hitting the API again
* 📊 Vectorized analytics via pandas — no Python loops

### 🗂️ Fetch Modes

* 📅 **Date range mode** — pick a start and end date with a visual date picker (no Gmail query syntax required)
* 📬 **All emails mode** — fetch your entire inbox with no date filter, up to a configurable limit

### 📊 Inbox Trends & Visualizations

* 📈 Daily email volume trend (area chart)
* 📅 Emails by day of week (bar chart)
* 🕐 Emails by hour of day (bar chart)
* 🔥 **80/20 Pareto analysis** — how many senders generate 80% of your inbox
* 👥 Top 20 senders chart + full sortable table of all senders

### 🧵 Thread Intelligence

* **Thread depth analysis** — counts messages per thread to surface your most active conversations
* Distribution chart of thread depths
* Expandable table of deep threads (5+ messages)

### ↩️ Reply Rate Analysis

* Cross-references your **sent mail** against inbox threads
* Shows which senders you actually reply to vs. ignore
* Ranks senders by reply rate with a color-coded chart
* Flags **high-volume senders you never reply to** — strong unsubscribe candidates

### 🏆 Sender Priority Scoring

Fully vectorized scoring model — no Python loops:

| Signal | Points |
|---|---|
| Volume | +2 per email |
| Recency (emailed in last 7 days) | +5 |
| Reply rate | Up to +10 |
| Newsletter penalty | −3 |

Charts color-coded by reply rate so you see both dimensions at once.

### 📰 Newsletter Detection

* Detects newsletters via `List-Unsubscribe` header
* Bar chart of top newsletter senders by volume

### ⬇️ Export

* Download full inbox data as a **CSV** with one click

### 🔐 Security

* ✔ Read-only Gmail access (`gmail.readonly` scope)
* ✔ OAuth 2.0 — official Google flow
* ✔ No email content downloaded or stored
* ✔ Token saved locally as `token.pickle`

---

## 🛠️ Requirements

* Python **3.9+**
* A Google account with Gmail
* Google OAuth credentials (`credentials.json`)
* Dependencies: see [Installation](#-installation)

---

## 📦 Installation

### 1️⃣ Clone the repository

```bash
git clone https://github.com/your-username/gmail-inbox-intelligence.git
cd gmail-inbox-intelligence
```

### 2️⃣ Install dependencies

```bash
pip install -r requirements.txt
```

`requirements.txt` should include:

```
streamlit
pandas
altair
google-api-python-client
google-auth-oauthlib
google-auth-httplib2
```

---

## 🔑 Google API Setup

1. Go to [Google Cloud Console](https://console.cloud.google.com/)
2. Create a project
3. Enable the **Gmail API**
4. Go to **APIs & Services → Credentials → Create Credentials → OAuth Client ID**
   * Application type: **Desktop App**
5. Download the credentials JSON and rename it to:

```
credentials.json
```

Place `credentials.json` in the project root.

---

## ▶️ Running the App

```bash
streamlit run app.py
```

On first run:

* A browser window opens for Google login
* Grant **read-only Gmail access**
* Token is saved locally as `token.pickle` for future runs

To re-authenticate, click **"Reset Gmail Login"** in the sidebar.

---

## ⚙️ Configuration

| Setting | Description |
|---|---|
| Fetch mode | Date range (with picker) or all emails (no date filter) |
| Date range | Visual date picker — no Gmail query syntax needed |
| Max emails | Cap on how many emails are fetched and analyzed |
| Include sent mail | Required for reply rate analysis |
| Reset Gmail Login | Deletes OAuth token and forces re-authentication |
| Clear Cached Data | Forces a fresh API fetch on next run |

---

## 🧠 How It Works

1. Fetch message IDs using the Gmail API (with optional date filter)
2. Retrieve message metadata in **batches of 50** using `BatchHttpRequest`
3. Extract per-email fields: sender, domain, timestamp, thread ID, newsletter header
4. If "Include sent mail" is enabled, fetch sent folder using the same pipeline
5. Compute all analytics in memory using pandas
6. Render interactive Altair charts in Streamlit

No email bodies are downloaded at any point.

---

## 📁 Project Structure

```
.
├── app.py               # Main Streamlit application
├── requirements.txt
├── credentials.json     # Google OAuth credentials (you provide)
├── token.pickle         # Auto-generated on first login
└── README.md
```

---

## 🚀 Performance

| Method | Time (500 emails) |
|---|---|
| Sequential API calls | 60–90s |
| Batch API requests | 8–15s |
| With date filter | < 5s |

Session caching means subsequent analysis runs are instant — no re-fetching until you explicitly clear the cache.

---

## ⚠️ Limitations

* Gmail API rate limits apply (batch requests help significantly)
* Newsletter detection uses the `List-Unsubscribe` header — some marketing emails may be missed
* Reply rate analysis requires sent mail access (same OAuth scope)
* Priority scoring is heuristic-based, not ML-driven
* Streamlit Cloud deployments require OAuth flow adjustments for non-localhost redirects

---

## 🔮 Roadmap

* [ ] Domain-level aggregation (e.g. amazon.com → 312 emails)
* [ ] Inbox Noise Score
* [ ] Excel export
* [ ] Multi-account comparison
* [ ] Weekly inbox health digest
* [ ] AI-powered email categorization (work / newsletters / receipts / personal)
* [ ] Unsubscribe assistant

---

## 📜 License

MIT License

---

## 🤝 Contributing

PRs welcome. Ideas, performance improvements, and UI polish are especially appreciated.

---

## 💬 Why This Exists

Most inbox tools focus on **email content**.
This app focuses on **email behavior**.

It helps you:

* Identify who actually gets your attention (reply rate)
* Spot automation and newsletter overload
* Surface deep threads that signal real conversations
* Make smarter decisions about filters, unsubscribes, and inbox rules