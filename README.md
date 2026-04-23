# ✉️ Mail Dashboard — Secure & Automated

A premium Django email dashboard that lets you send, schedule, and bulk-send emails — all without storing a single password in your code or config files.

**Zero credentials in any file. Ever.**

---

## ✨ Features

| Feature | Description |
|---------|-------------|
| 🔐 **Runtime Login** | Connect via a secure UI modal — credentials live in session memory only |
| 📨 **Compose & Send** | Send emails instantly to any address |
| ⏰ **Scheduled Emails** | Queue emails for future delivery with date/time picker |
| 📋 **Email Templates** | Save reusable templates with `{{variable}}` placeholders |
| 👥 **Recipient Lists** | Manage contacts and bulk-import via CSV |
| 🚀 **Bulk Send** | Send a template to hundreds of recipients in one click |
| 🔄 **Recurring Emails** | Set up daily, weekly, or monthly repeats |
| 📜 **Send History** | Track every email with real-time status badges |
| 🔴 **One-Click Disconnect** | Instantly wipe your session credentials |
| 🎨 **Premium Dark UI** | Glassmorphic design with smooth animations |

---

## 🔒 How Security Works

```
┌──────────────┐     ┌──────────────────┐     ┌─────────────────────┐
│  User opens  │────▶│  Connect Modal   │────▶│  SMTP login tested  │
│  dashboard   │     │  (email + pass)  │     │  via smtplib        │
└──────────────┘     └──────────────────┘     └─────────┬───────────┘
                                                        │ success
                                                        ▼
                                              ┌─────────────────────┐
                                              │  Stored in Django   │
                                              │  SESSION (memory)   │
                                              └─────────┬───────────┘
                                                        │
                          ┌─────────────────────────────┼──────────────────┐
                          │                             │                  │
                          ▼                             ▼                  ▼
                  ┌───────────────┐          ┌──────────────────┐  ┌─────────────┐
                  │  Send Email   │          │  Schedule Email   │  │  Bulk Send  │
                  │  (instant)    │          │  (encrypted creds │  │  (encrypted │
                  │               │          │   saved per-email)│  │   per-email)│
                  └───────────────┘          └──────────────────┘  └─────────────┘
                                                        │
                                                        ▼
                                              ┌─────────────────────┐
                                              │  Background Worker  │
                                              │  decrypts & sends   │
                                              │  (no .env needed)   │
                                              └─────────────────────┘
```

### Key Points

- **`.env` has ZERO email credentials** — only the Django secret key
- **Instant sends** use session-stored credentials (wiped on disconnect / browser close)
- **Scheduled & bulk sends** encrypt your password (AES via Fernet) and store it _per scheduled email_ in the database — the background worker decrypts and sends autonomously
- **Encryption key** is derived from Django's `SECRET_KEY` — no extra config

---

## 🚀 Quick Start

### 1. Clone & Install

```bash
git clone <your-repo-url>
cd mail_dashbord_creation
pip install -r requirements.txt
```

### 2. Configure

Create a `.env` file (or use the one included):

```env
DJANGO_SECRET_KEY=your-random-secret-key-here
DEBUG=True
ALLOWED_HOSTS=*
```

> **That's it.** No email or password fields needed.

### 3. Run

```bash
python manage.py migrate
python manage.py runserver
```

### 4. Use

1. Open `http://localhost:8000`
2. Enter your email + **App Password** in the Connect modal
3. Start sending!

---

## 📧 Provider Setup

| Provider | What You Need |
|----------|---------------|
| **Gmail** | Enable 2-Step Verification → [Generate App Password](https://myaccount.google.com/apppasswords) |
| **Outlook** | Use your account password (enable SMTP Auth in settings) |
| **Yahoo** | Generate an App Password from account security settings |
| **Hotmail** | Same as Outlook |

---

## ⏰ Scheduled Emails & Background Worker

When you schedule an email through the UI, your sender credentials are **encrypted** and saved with that specific email. The background worker reads and decrypts them automatically.

### Run the Worker

```bash
# Process all pending scheduled emails
python manage.py process_email_queue

# Preview what would be sent (no actual sending)
python manage.py process_email_queue --dry-run
```

### Automate with Cron (Linux/Mac)

```bash
# Run every minute
* * * * * cd /path/to/project && python manage.py process_email_queue
```

### Automate with Task Scheduler (Windows)

Create a scheduled task that runs `python manage.py process_email_queue` every minute.

---

## 📡 API Endpoints

### Core
| Method | Endpoint | Description |
|--------|----------|-------------|
| `GET` | `/api/status/` | Check connection status |
| `POST` | `/api/connect/` | Login via SMTP credentials |
| `POST` | `/api/disconnect/` | Clear session (wipe credentials) |
| `POST` | `/api/send/` | Send email immediately |
| `GET` | `/api/history/` | Get sent email log |

### Templates
| Method | Endpoint | Description |
|--------|----------|-------------|
| `GET` | `/api/templates/` | List all templates |
| `POST` | `/api/templates/create/` | Create a template |
| `PUT` | `/api/templates/<id>/` | Update a template |
| `DELETE` | `/api/templates/<id>/delete/` | Delete a template |

### Recipients
| Method | Endpoint | Description |
|--------|----------|-------------|
| `GET` | `/api/recipients/` | List all recipients |
| `POST` | `/api/recipients/create/` | Add a recipient |
| `POST` | `/api/recipients/upload/` | Bulk import via CSV |
| `DELETE` | `/api/recipients/<id>/` | Delete a recipient |

### Scheduling & Bulk
| Method | Endpoint | Description |
|--------|----------|-------------|
| `GET` | `/api/scheduled/` | List scheduled emails |
| `POST` | `/api/scheduled/create/` | Schedule an email (stores encrypted creds) |
| `DELETE` | `/api/scheduled/<id>/` | Cancel a scheduled email |
| `POST` | `/api/scheduled/<id>/send-now/` | Send immediately |
| `POST` | `/api/bulk/send/` | Start bulk send job |
| `GET` | `/api/bulk/jobs/` | List bulk send jobs |

---

## 🛠️ Tech Stack

| Component | Technology |
|-----------|------------|
| **Backend** | Django 5.0+ |
| **Database** | SQLite |
| **Frontend** | Vanilla JS, CSS3 (Glassmorphism) |
| **Email** | SMTP over TLS (port 587) |
| **Encryption** | Fernet (AES-128-CBC) via `cryptography` |
| **Rate Limiting** | `django-ratelimit` |

---

## 📂 Project Structure

```
mail_dashbord_creation/
├── .env                          # Only SECRET_KEY — no passwords!
├── requirements.txt              # django, python-dotenv, django-ratelimit, cryptography
├── manage.py
├── mail_dashboard/
│   └── settings.py               # FERNET_KEY derived from SECRET_KEY
├── dashboard/
│   ├── models.py                 # SentEmail, EmailTemplate, EmailRecipient,
│   │                             # ScheduledEmail (with encrypted sender creds),
│   │                             # BulkSendJob
│   ├── views.py                  # 16 API endpoints
│   ├── urls.py                   # Route definitions
│   ├── admin.py                  # All models registered
│   ├── management/
│   │   └── commands/
│   │       └── process_email_queue.py  # Background worker
│   ├── static/dashboard/
│   │   ├── css/style.css         # Premium dark theme
│   │   └── js/app.js             # UI logic + CSRF handling
│   └── templates/dashboard/
│       └── index.html            # Connect modal + compose + history
└── db.sqlite3                    # Email logs (no passwords stored)
```

---

<p align="center"><b>Safe • Secure • Automated</b></p>
