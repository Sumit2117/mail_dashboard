# Mail Dashboard — Automation Plan

## Current State

### Tech Stack
- **Framework:** Django 5.0+
- **Database:** SQLite (`db.sqlite3`)
- **Frontend:** Custom dark-themed HTML/CSS/JS
- **Session:** Django's default database-backed sessions
- **SMTP:** Auto-detected via email domain (Gmail, Outlook, Yahoo)

### Architecture
```
┌─────────────────────────────────────────────────────────┐
│                     Browser / UI                         │
│  (index.html + app.js + style.css)                       │
└────────────────────────┬────────────────────────────────┘
                         │ fetch() / POST JSON
                         ▼
┌─────────────────────────────────────────────────────────┐
│                  Django Views (API)                      │
│  api_connect    → test SMTP → store in session          │
│  api_send_email → send via SMTP → log to SentEmail      │
│  api_history    → return last 50 entries                 │
│  api_status     → check session credentials               │
│  api_disconnect → clear session                           │
└────────────────────────┬────────────────────────────────┘
                         │
                         ▼
┌─────────────────────────────────────────────────────────┐
│                SMTP Servers (Gmail/Outlook/Yahoo)         │
└─────────────────────────────────────────────────────────┘
```

### Current Models
```python
SentEmail:
  - recipient    : EmailField
  - subject      : CharField(500)
  - body         : TextField
  - sent_at      : DateTimeField(auto_now_add=True)
  - status       : 'sent' | 'failed'
  - error_message: TextField(blank=True)
```

### Current API Endpoints
| Method | Endpoint | Description |
|---|---|---|
| GET | `/api/status/` | Check if session has valid SMTP credentials |
| POST | `/api/connect/` | Test SMTP login, store credentials in session |
| POST | `/api/disconnect/` | Clear session credentials |
| POST | `/api/send/` | Send email via stored SMTP credentials |
| GET | `/api/history/` | Return last 50 SentEmail records |

---

## Automation Goals

### 1. Scheduled Email Sending
- Queue emails to be sent at a specific date/time
- Background worker processes the queue
- User can view/cancel pending scheduled emails

### 2. Email Templates
- Save reusable templates (subject + body)
- Use placeholders like `{{name}}`, `{{date}}`
- Apply templates before sending

### 3. Bulk / Batch Sending
- Send the same email to multiple recipients
- Upload a CSV of recipients
- Per-recipient variable substitution

### 4. Recurring Emails
- Set up emails to repeat on a schedule (daily, weekly, monthly)
- Cron-like configuration

### 5. Email Queue Management
- Dashboard view for pending / sent / failed emails
- Retry failed emails
- Cancel pending emails

---

## Changes Required

### Phase 1: Core Data Model Additions

#### New Model: `EmailTemplate`
```python
class EmailTemplate(models.Model):
    name        : CharField(100)
    subject     : CharField(500)
    body        : TextField()
    created_at  : DateTimeField(auto_now_add=True)
    updated_at  : DateTimeField(auto_now_add=True)
```

#### New Model: `ScheduledEmail`
```python
class ScheduledEmail(models.Model):
    template        : ForeignKey(EmailTemplate, nullable=True)
    recipient       : EmailField
    subject         : CharField(500)      # resolved from template
    body            : TextField()          # resolved from template
    scheduled_at    : DateTimeField()
    status          : 'pending' | 'sent' | 'failed' | 'cancelled'
    error_message   : TextField(blank=True, default='')
    created_at      : DateTimeField(auto_now_add=True)
```

#### New Model: `EmailRecipient`
```python
class EmailRecipient(models.Model):
    email       : EmailField(unique=True)
    name        : CharField(200, blank=True, default='')
    variables    : JSONField(default=dict)   # custom fields per recipient
    created_at  : DateTimeField(auto_now_add=True)
```

#### Update: `SentEmail`
```python
class SentEmail(models.Model):
    # add field:
    scheduled_email : ForeignKey(ScheduledEmail, nullable=True)  # link back if from schedule
```

---

### Phase 2: New API Endpoints

| Method | Endpoint | Description |
|---|---|---|
| GET | `/api/templates/` | List all templates |
| POST | `/api/templates/` | Create a new template |
| PUT | `/api/templates/<id>/` | Update a template |
| DELETE | `/api/templates/<id>/` | Delete a template |
| GET | `/api/recipients/` | List all recipients |
| POST | `/api/recipients/` | Add a recipient |
| POST | `/api/recipients/upload/` | Upload CSV of recipients |
| DELETE | `/api/recipients/<id>/` | Delete a recipient |
| GET | `/api/scheduled/` | List scheduled emails |
| POST | `/api/scheduled/` | Create a scheduled email |
| DELETE | `/api/scheduled/<id>/` | Cancel a pending scheduled email |
| POST | `/api/scheduled/<id>/send-now/` | Send immediately (skip schedule) |
| POST | `/api/bulk/send/` | Start bulk send job |

---

### Phase 3: Background Worker
.
...............................
- Use Django's `django-cron` or Celery with Redis/RabbitMQ
- New management command: `python manage.py process_email_queue`
- Runs every minute via system cron orCelery beat
- Logic:
  1. Query `ScheduledEmail.objects.filter(status='pending', scheduled_at__lte=now)`
  2. For each, call `_send_scheduled_email()`
  3. Update status to `sent` or `failed`
  4. Log error if failed

---

### Phase 4: Template Variable System

- Templates store `{{variable}}` placeholders
- Before sending, resolve variables from:
  - `EmailRecipient.variables` JSONField
  - Built-in variables: `{{date}}`, `{{time}}`, `{{year}}`
- Add `resolve_template(template, recipient)` utility function

---

### Phase 5: CSV Upload for Bulk Send

- Accept CSV file upload with columns: `email,name,variable1,variable2,...`
- Map CSV rows to `EmailRecipient` records
- Create a `BulkSendJob` model to track progress
- On confirm, create one `ScheduledEmail` per row with same template

---

### Phase 6: UI Changes

#### New UI Sections
1. **Templates Tab** — CRUD list for email templates
2. **Recipients Tab** — List + CSV upload for contacts
3. **Scheduled Tab** — Calendar/timeline view of pending emails
4. **Bulk Send** — Multi-step wizard (select template → upload CSV → schedule → confirm)

#### Updated Compose Form
- "Save as Template" button
- "Load Template" dropdown
- "Schedule" button → datetime picker
- "Send to Multiple" button → bulk flow

#### Updated History View
- Show "Scheduled" badge for emails from queue
- Show "From Template" badge
- Filter by status (All / Sent / Failed / Pending)

---

### Phase 7: Security Fixes (Must Do)

1. **Move SMTP password out of session**
   - Option A: Use `django.contrib.sessions.backends.signed_cookies` (no DB storage)
   - Option B: Encrypt password with `cryptography.fernet` before storing in session
   - Option C: Store in memory only (lose on server restart — not recommended)

2. **Enable CSRF properly**
   - Remove `@csrf_exempt` from all endpoints
   - Frontend sends `X-CSRFToken` header on every POST
   - Django reads token from cookie `csrftoken`

3. **Sanitize email headers**
   - Strip `\r` and `\n` from subject and recipient fields
   - Validate before passing to `MIMEMultipart`

4. **Fix DEBUG and ALLOWED_HOSTS**
   - Read from environment variables or `.env`
   - `DEBUG=False` in production

5. **Rate limiting**
   - Add `django-axes` or `django-ratelimit`
   - Limit `/api/send/` to N requests per minute

6. **Session regeneration**
   - Call `request.session.cycle_key()` after successful connect

---

## Implementation Steps

### Step 1: Security Patches (Week 1)
- [ ] Remove `@csrf_exempt`, add CSRF token header to `app.js`
- [ ] Add header sanitization to `api_send_email()`
- [ ] Switch session backend to signed cookies or encrypt password
- [ ] Move `DEBUG` and `ALLOWED_HOSTS` to `.env`
- [ ] Add rate limiting to send endpoint

### Step 2: Data Models (Week 1-2)
- [ ] Create `EmailTemplate` model + admin
- [ ] Create `EmailRecipient` model + admin
- [ ] Create `ScheduledEmail` model + admin
- [ ] Create `BulkSendJob` model
- [ ] Add FK from `SentEmail` → `ScheduledEmail`
- [ ] Add `is_template_variable` utility function
- [ ] Add `resolve_template(template, context)` function
- [ ] Run migrations

### Step 3: New API Endpoints (Week 2)
- [ ] `api_templates` — CRUD for EmailTemplate
- [ ] `api_recipients` — CRUD for EmailRecipient
- [ ] `api_recipients_upload` — CSV upload handler
- [ ] `api_scheduled` — CRUD for ScheduledEmail
- [ ] `api_bulk_send` — initiate bulk job
- [ ] Update `api_history` to include scheduled info

### Step 4: Background Worker (Week 2-3)
- [ ] Install `django-celery-beat` or set up system cron
- [ ] Create management command `process_email_queue`
- [ ] Write worker logic to process pending scheduled emails
- [ ] Add retry logic for transient failures
- [ ] Add email sent counter / metrics

### Step 5: Frontend Updates (Week 3-4)
- [ ] Add Templates tab UI
- [ ] Add Recipients tab UI with CSV upload
- [ ] Add Scheduled tab with timeline view
- [ ] Add Bulk Send wizard (3-step)
- [ ] Update compose form with template buttons
- [ ] Add filter tabs to History view
- [ ] Add cancel button on pending scheduled items

### Step 6: Testing (Week 4)
- [ ] Unit tests for template variable resolution
- [ ] Unit tests for scheduled email worker
- [ ] Integration tests for all API endpoints
- [ ] CSV upload parsing tests
- [ ] Security tests for header injection

### Step 7: Documentation
- [ ] Update README with setup instructions
- [ ] Add API documentation
- [ ] Document environment variables
- [ ] Document deployment steps (Docker, Railway, Render, etc.)

---

## File Changes Summary

| File | Change |
|---|---|
| `dashboard/models.py` | Add EmailTemplate, EmailRecipient, ScheduledEmail, BulkSendJob models |
| `dashboard/views.py` | Add template/recipient/scheduled/bulk API views |
| `dashboard/urls.py` | Add new URL patterns |
| `dashboard/admin.py` | Register new models |
| `dashboard/templates/dashboard/index.html` | Add Templates, Recipients, Scheduled, Bulk Send tabs |
| `dashboard/static/dashboard/js/app.js` | Add frontend logic for new features |
| `dashboard/static/dashboard/css/style.css` | Add styles for new UI sections |
| `mail_dashboard/settings.py` | Security fixes + new dependencies |
| `requirements.txt` | Add `django-celery-beat`, `celery`, `redis`, `django-ratelimit` |
| `.env` | Add `DEBUG`, `ALLOWED_HOSTS`, `SECRET_KEY` |

---

## Dependencies to Add

```txt
django>=5.0
python-dotenv>=1.0
celery>=5.3          # async task queue
redis>=5.0           # celery broker (or use RabbitMQ)
django-celery-beat   # database-backed scheduler
django-ratelimit     # rate limiting
```
