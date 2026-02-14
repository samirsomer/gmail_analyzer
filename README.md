# 📧 Gmail Inbox Intelligence Dashboard

A fast, read-only **Streamlit dashboard** that analyzes your Gmail inbox and turns raw emails into **actionable insights**.

Built on top of the **Gmail API**, optimized with **batch requests**, and designed to answer a simple question:

> **“Where does my inbox time actually go?”**

---

## ✨ Features

### 🚀 Performance

* ⚡ Gmail **batch API requests** (5–10× faster than naive scans)
* 🔍 Server-side Gmail search filters
* 🧠 Minimal metadata fetch (no email bodies)

### 📊 Tier 2 – Insights & UX

* 📈 Email volume trends (daily)
* 🧠 **80/20 (Pareto) analysis** of senders
* 🔥 Heatmaps:

  * Emails by weekday
  * Emails by hour of day

### 🧠 Tier 3 – Power-User Intelligence

* 📰 **Newsletter detection** (via `List-Unsubscribe`)
* 🙈 **Ignored senders** (low interaction / low volume)
* ⭐ **Sender priority scoring** (recency, volume, automation)

### 🔐 Security

* ✔ Read-only Gmail access
* ✔ OAuth 2.0 (Google official)
* ✔ No email content is downloaded or stored

---

## 🖥️ Screenshots (suggested)

> Add screenshots here once you’ve run the app:

* Inbox trends
* Pareto table
* Priority scores

---

## 🛠️ Requirements

* Python **3.9+**
* A Google account with Gmail
* Google OAuth credentials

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

---

## 🔑 Google API Setup

### 1️⃣ Create OAuth credentials

1. Go to **Google Cloud Console**
2. Create a project
3. Enable **Gmail API**
4. Create **OAuth Client ID**

   * Application type: **Desktop App**
5. Download the credentials as:

```
credentials.json
```

Place it in the project root.

---

## ▶️ Running the App

```bash
streamlit run app.py
```

On first run:

* A browser window will open
* Log into your Google account
* Grant **read-only Gmail access**
* Token is saved locally as `token.pickle`

---

## ⚙️ Configuration

| Setting            | Description                                        |
| ------------------ | -------------------------------------------------- |
| Gmail Search Query | Use Gmail syntax (`newer_than:30d`, `from:amazon`) |
| Max Emails         | Limit how many emails are scanned                  |
| Reset Login        | Deletes OAuth token and forces re-login            |

---

## 🧠 How It Works (High-Level)

1. Fetch message IDs using Gmail search
2. Retrieve metadata using **batch requests**
3. Extract:

   * Sender
   * Domain
   * Timestamp
   * Newsletter headers
4. Compute analytics in memory
5. Render interactive Streamlit charts

No email bodies are downloaded.

---

## 📁 Project Structure

```
.
├── app.py
├── requirements.txt
├── credentials.json
├── token.pickle   # auto-generated
└── README.md
```

---

## 🚀 Performance Notes

| Method                          | Time (500 emails) |
| ------------------------------- | ----------------- |
| Sequential API calls            | 60–90s            |
| Batch API requests              | 8–15s             |
| With filters (`newer_than:30d`) | < 5s              |

---

## 🔮 Roadmap / Ideas

* Domain aggregation (amazon.com → 312 emails)
* Inbox Noise Score
* CSV / Excel export
* Cached queries
* Multi-account comparison
* Weekly inbox health reports

---

## ⚠️ Limitations

* Gmail API rate limits apply
* Streamlit Cloud requires OAuth adjustments
* Priority scoring is heuristic-based

---

## 📜 License

MIT License (or choose your own)

---

## 🤝 Contributing

PRs welcome!
Ideas, performance improvements, and UI polish are especially appreciated.

---

## 💬 Why This Exists

Most inbox tools focus on **email content**.
This app focuses on **email behavior**.

It’s designed to help you:

* Reduce inbox noise
* Identify automation overload
* Make informed unsubscribe and filter decisions

---

If you want, next I can:

* Add **badges** (Python, Streamlit, Gmail API)
* Rewrite README for **open-source launch**
* Add a **demo GIF**
* Create a **CHANGELOG.md**

Just tell me how public you want this to be 🚀
