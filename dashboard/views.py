import json
import smtplib
import re as re_module
from datetime import datetime
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from django.shortcuts import render
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods
from django_ratelimit.decorators import ratelimit
from .models import SentEmail, EmailTemplate, EmailRecipient, ScheduledEmail, BulkSendJob

# SMTP server configurations for common providers
SMTP_SERVERS = {
    'gmail.com': ('smtp.gmail.com', 587),
    'outlook.com': ('smtp-mail.outlook.com', 587),
    'hotmail.com': ('smtp-mail.outlook.com', 587),
    'live.com': ('smtp-mail.outlook.com', 587),
    'yahoo.com': ('smtp.mail.yahoo.com', 587),
    'yahoo.in': ('smtp.mail.yahoo.com', 587),
}


def _get_smtp_server(email):
    """Auto-detect SMTP server from email domain."""
    domain = email.split('@')[-1].lower()
    return SMTP_SERVERS.get(domain, ('smtp.gmail.com', 587))


def _test_smtp_connection(email, password):
    """Test SMTP login and return (success, error_message)."""
    host, port = _get_smtp_server(email)
    try:
        server = smtplib.SMTP(host, port, timeout=10)
        server.ehlo()
        server.starttls()
        server.ehlo()
        server.login(email, password)
        server.quit()
        return True, None
    except smtplib.SMTPAuthenticationError as e:
        return False, f'Authentication failed: {str(e)}'
    except Exception as e:
        return False, f'Connection error: {str(e)}'


def _sanitize_header_field(value):
    """Strip newlines from email header fields to prevent header injection."""
    return value.replace('\r', '').replace('\n', '')


def index(request):
    """Render the main dashboard page."""
    return render(request, 'dashboard/index.html')


@require_http_methods(["GET"])
def api_connection_status(request):
    """
    Check if the user is connected.
    Looks for credentials stored in the Django session.
    """
    email = request.session.get('smtp_email')
    connected = request.session.get('smtp_connected', False)

    if connected and email:
        return JsonResponse({
            'connected': True,
            'email': email,
            'message': 'Connected successfully!'
        })
    else:
        return JsonResponse({
            'connected': False,
            'email': '',
            'message': 'Not connected. Click "Connect" to sign in.'
        })


@csrf_exempt
@require_http_methods(["POST"])
def api_connect(request):
    """
    Connect to email by testing SMTP credentials.
    Stores credentials in the session (memory only) — never saved to disk.
    """
    try:
        data = json.loads(request.body)
    except json.JSONDecodeError:
        return JsonResponse({'success': False, 'error': 'Invalid JSON'}, status=400)

    email = data.get('email', '').strip()
    password = data.get('password', '').strip()

    if not email or not password:
        return JsonResponse({'success': False, 'error': 'Email and password are required'}, status=400)

    # Test SMTP connection
    success, error = _test_smtp_connection(email, password)

    if success:
        # Store in session (server-side, memory only)
        request.session['smtp_email'] = email
        request.session['smtp_password'] = password
        request.session['smtp_connected'] = True
        request.session.cycle_key()  # prevent session fixation

        return JsonResponse({
            'success': True,
            'email': email,
            'message': f'Connected as {email}!'
        })
    else:
        return JsonResponse({
            'success': False,
            'error': error
        }, status=401)


@csrf_exempt
@require_http_methods(["POST"])
def api_disconnect(request):
    """Disconnect — clear session credentials."""
    request.session.pop('smtp_email', None)
    request.session.pop('smtp_password', None)
    request.session.pop('smtp_connected', None)

    return JsonResponse({
        'success': True,
        'message': 'Disconnected successfully.'
    })


@csrf_exempt
@ratelimit(key='session', method='POST', rate='10/m')
@require_http_methods(["POST"])
def api_send_email(request):
    """
    Send an email using session-stored credentials.
    """
    email = request.session.get('smtp_email')
    password = request.session.get('smtp_password')
    connected = request.session.get('smtp_connected', False)

    if not connected or not email or not password:
        return JsonResponse({
            'success': False,
            'error': 'Not connected. Please connect your email first.'
        }, status=401)

    try:
        data = json.loads(request.body)
    except json.JSONDecodeError:
        return JsonResponse({'success': False, 'error': 'Invalid JSON'}, status=400)

    recipient = data.get('recipient', '').strip()
    subject = data.get('subject', '').strip()
    body = data.get('body', '').strip()

    # Validation
    if not recipient:
        return JsonResponse({'success': False, 'error': 'Recipient email is required'}, status=400)
    if not subject:
        return JsonResponse({'success': False, 'error': 'Subject is required'}, status=400)
    if not body:
        return JsonResponse({'success': False, 'error': 'Message body is required'}, status=400)

    # Sanitize headers — prevent email header injection
    recipient = _sanitize_header_field(recipient)
    subject = _sanitize_header_field(subject)

    # Send via SMTP
    host, port = _get_smtp_server(email)

    try:
        msg = MIMEMultipart()
        msg['From'] = email
        msg['To'] = recipient
        msg['Subject'] = subject
        msg.attach(MIMEText(body, 'plain'))

        server = smtplib.SMTP(host, port, timeout=15)
        server.ehlo()
        server.starttls()
        server.ehlo()
        server.login(email, password)
        server.sendmail(email, recipient, msg.as_string())
        server.quit()

        # Log successful email
        SentEmail.objects.create(
            recipient=recipient,
            subject=subject,
            body=body,
            status='sent'
        )

        return JsonResponse({
            'success': True,
            'message': f'Email sent successfully to {recipient}!'
        })

    except smtplib.SMTPAuthenticationError:
        # Session may have stale credentials
        request.session['smtp_connected'] = False
        SentEmail.objects.create(
            recipient=recipient, subject=subject, body=body,
            status='failed', error_message='SMTP Authentication failed'
        )
        return JsonResponse({
            'success': False,
            'error': 'Authentication failed. Please reconnect your email.'
        }, status=500)

    except Exception as e:
        SentEmail.objects.create(
            recipient=recipient, subject=subject, body=body,
            status='failed', error_message=str(e)
        )
        return JsonResponse({
            'success': False,
            'error': f'Failed to send email: {str(e)}'
        }, status=500)


@require_http_methods(["GET"])
def api_sent_history(request):
    """Return the most recent 50 sent emails as JSON."""
    emails = SentEmail.objects.all()[:50]
    data = [
        {
            'id': email.id,
            'recipient': email.recipient,
            'subject': email.subject,
            'body': email.body[:200],
            'sent_at': email.sent_at.strftime('%b %d, %Y %I:%M %p'),
            'status': email.status,
        }
        for email in emails
    ]
    return JsonResponse({'emails': data})


# ---- Template API ----

@require_http_methods(["GET"])
def api_templates(request):
    """List all email templates."""
    templates = EmailTemplate.objects.all()
    data = [
        {
            'id': t.id,
            'name': t.name,
            'subject': t.subject,
            'body': t.body,
            'variables': t.get_variables(),
            'created_at': t.created_at.strftime('%b %d, %Y %I:%M %p'),
        }
        for t in templates
    ]
    return JsonResponse({'templates': data})


@csrf_exempt
@require_http_methods(["POST"])
def api_templates_create(request):
    """Create a new email template."""
    try:
        data = json.loads(request.body)
    except json.JSONDecodeError:
        return JsonResponse({'success': False, 'error': 'Invalid JSON'}, status=400)

    name = data.get('name', '').strip()
    subject = data.get('subject', '').strip()
    body = data.get('body', '').strip()

    if not name:
        return JsonResponse({'success': False, 'error': 'Template name is required'}, status=400)

    template = EmailTemplate.objects.create(name=name, subject=subject, body=body)
    return JsonResponse({'success': True, 'template': {
        'id': template.id, 'name': template.name, 'subject': template.subject,
        'body': template.body, 'variables': template.get_variables(),
        'created_at': template.created_at.strftime('%b %d, %Y %I:%M %p'),
    }})


@csrf_exempt
@require_http_methods(["PUT", "PATCH"])
def api_templates_update(request, template_id):
    """Update an existing template."""
    try:
        template = EmailTemplate.objects.get(id=template_id)
    except EmailTemplate.DoesNotExist:
        return JsonResponse({'success': False, 'error': 'Template not found'}, status=404)

    try:
        data = json.loads(request.body)
    except json.JSONDecodeError:
        return JsonResponse({'success': False, 'error': 'Invalid JSON'}, status=400)

    if 'name' in data:
        template.name = data['name'].strip()
    if 'subject' in data:
        template.subject = data['subject'].strip()
    if 'body' in data:
        template.body = data['body'].strip()
    template.save()

    return JsonResponse({'success': True, 'template': {
        'id': template.id, 'name': template.name, 'subject': template.subject,
        'body': template.body, 'variables': template.get_variables(),
    }})


@csrf_exempt
@require_http_methods(["DELETE"])
def api_templates_delete(request, template_id):
    """Delete a template."""
    try:
        template = EmailTemplate.objects.get(id=template_id)
    except EmailTemplate.DoesNotExist:
        return JsonResponse({'success': False, 'error': 'Template not found'}, status=404)
    template.delete()
    return JsonResponse({'success': True})


# ---- Recipient API ----

@require_http_methods(["GET"])
def api_recipients(request):
    """List all email recipients."""
    recipients = EmailRecipient.objects.all()
    data = [
        {
            'id': r.id, 'email': r.email, 'name': r.name,
            'variables': r.variables,
            'created_at': r.created_at.strftime('%b %d, %Y %I:%M %p'),
        }
        for r in recipients
    ]
    return JsonResponse({'recipients': data})


@csrf_exempt
@require_http_methods(["POST"])
def api_recipients_create(request):
    """Add a new recipient."""
    try:
        data = json.loads(request.body)
    except json.JSONDecodeError:
        return JsonResponse({'success': False, 'error': 'Invalid JSON'}, status=400)

    email = data.get('email', '').strip()
    name = data.get('name', '').strip()
    variables = data.get('variables', {})

    if not email:
        return JsonResponse({'success': False, 'error': 'Email is required'}, status=400)

    recipient, created = EmailRecipient.objects.get_or_create(email=email, defaults={
        'name': name, 'variables': variables
    })
    if not created:
        return JsonResponse({'success': False, 'error': 'Recipient already exists'}, status=409)

    return JsonResponse({'success': True, 'recipient': {
        'id': recipient.id, 'email': recipient.email, 'name': recipient.name,
        'variables': recipient.variables,
        'created_at': recipient.created_at.strftime('%b %d, %Y %I:%M %p'),
    }})


@csrf_exempt
@require_http_methods(["DELETE"])
def api_recipients_delete(request, recipient_id):
    """Delete a recipient."""
    try:
        recipient = EmailRecipient.objects.get(id=recipient_id)
    except EmailRecipient.DoesNotExist:
        return JsonResponse({'success': False, 'error': 'Recipient not found'}, status=404)
    recipient.delete()
    return JsonResponse({'success': True})


@csrf_exempt
@require_http_methods(["POST"])
def api_recipients_upload(request):
    """Upload CSV to bulk-import recipients. Expected columns: email,name,variable1,variable2..."""
    file = request.FILES.get('file')
    if not file:
        return JsonResponse({'success': False, 'error': 'No file uploaded'}, status=400)

    try:
        decoded = file.read().decode('utf-8')
    except UnicodeDecodeError:
        return JsonResponse({'success': False, 'error': 'File must be UTF-8 encoded'}, status=400)

    lines = [l.strip() for l in decoded.splitlines() if l.strip()]
    if not lines:
        return JsonResponse({'success': False, 'error': 'Empty file'}, status=400)

    header = [h.strip().lower() for h in lines[0].split(',')]
    if 'email' not in header:
        return JsonResponse({'success': False, 'error': 'CSV must have an "email" column'}, status=400)

    email_idx = header.index('email')
    name_idx = header.index('name') if 'name' in header else -1

    # Variable columns (anything beyond email, name)
    var_indices = [i for i, h in enumerate(header) if h not in ('email', 'name') and h]

    imported = 0
    errors = []
    for i, line in enumerate(lines[1:], start=2):
        parts = [p.strip() for p in line.split(',')]
        email_val = parts[email_idx] if email_idx < len(parts) else ''
        if not email_val:
            errors.append(f'Line {i}: missing email')
            continue

        name_val = parts[name_idx] if name_idx >= 0 and name_idx < len(parts) else ''
        variables = {}
        for vi in var_indices:
            var_name = header[vi]
            var_val = parts[vi] if vi < len(parts) else ''
            if var_name and var_val:
                variables[var_name] = var_val

        _, created = EmailRecipient.objects.get_or_create(
            email=email_val, defaults={'name': name_val, 'variables': variables}
        )
        if created:
            imported += 1

    return JsonResponse({'success': True, 'imported': imported, 'errors': errors[:20]})


# ---- Scheduled Email API ----

@require_http_methods(["GET"])
def api_scheduled(request):
    """List all scheduled emails."""
    scheduled = ScheduledEmail.objects.all()
    data = [
        {
            'id': s.id, 'recipient': s.recipient, 'recipient_name': s.recipient_name,
            'subject': s.subject, 'body': s.body[:200],
            'scheduled_at': s.scheduled_at.strftime('%Y-%m-%dT%H:%M:%S'),
            'status': s.status, 'recurrence': s.recurrence,
            'created_at': s.created_at.strftime('%b %d, %Y %I:%M %p'),
        }
        for s in scheduled
    ]
    return JsonResponse({'scheduled': data})


@csrf_exempt
@require_http_methods(["POST"])
def api_scheduled_create(request):
    """Create or queue a scheduled email. Stores sender credentials from session."""
    # Require connection — sender credentials come from session
    sender_email = request.session.get('smtp_email')
    sender_password = request.session.get('smtp_password')
    connected = request.session.get('smtp_connected', False)

    if not connected or not sender_email or not sender_password:
        return JsonResponse({
            'success': False,
            'error': 'Not connected. Please connect your email first.'
        }, status=401)

    try:
        data = json.loads(request.body)
    except json.JSONDecodeError:
        return JsonResponse({'success': False, 'error': 'Invalid JSON'}, status=400)

    from datetime import datetime

    recipient = data.get('recipient', '').strip()
    subject = data.get('subject', '').strip()
    body = data.get('body', '').strip()
    template_id = data.get('template_id')
    scheduled_at_str = data.get('scheduled_at')
    recurrence = data.get('recurrence', '')
    recipient_name = data.get('recipient_name', '')

    if not recipient:
        return JsonResponse({'success': False, 'error': 'Recipient is required'}, status=400)

    if template_id:
        try:
            tmpl = EmailTemplate.objects.get(id=template_id)
            subject_resolved = subject or tmpl.subject
            body_resolved = body or tmpl.body

            scheduled = ScheduledEmail(
                template=tmpl, recipient=recipient, recipient_name=recipient_name,
                subject=subject_resolved, body=body_resolved,
                scheduled_at=_parse_datetime(scheduled_at_str) or datetime.now(),
                recurrence=recurrence,
                sender_email=sender_email,
            )
            scheduled.set_sender_password(sender_password)
            scheduled.save()

            return JsonResponse({'success': True, 'scheduled': {
                'id': scheduled.id, 'recipient': scheduled.recipient,
                'scheduled_at': scheduled.scheduled_at.isoformat(), 'status': scheduled.status,
            }})
        except EmailTemplate.DoesNotExist:
            return JsonResponse({'success': False, 'error': 'Template not found'}, status=404)

    if not subject or not body:
        return JsonResponse({'success': False, 'error': 'Subject and body are required'}, status=400)

    scheduled = ScheduledEmail(
        recipient=recipient, recipient_name=recipient_name,
        subject=subject, body=body,
        scheduled_at=_parse_datetime(scheduled_at_str) or datetime.now(),
        recurrence=recurrence,
        sender_email=sender_email,
    )
    scheduled.set_sender_password(sender_password)
    scheduled.save()

    return JsonResponse({'success': True, 'scheduled': {
        'id': scheduled.id, 'recipient': scheduled.recipient,
        'scheduled_at': scheduled.scheduled_at.isoformat(), 'status': scheduled.status,
    }})


@csrf_exempt
@require_http_methods(["DELETE"])
def api_scheduled_delete(request, scheduled_id):
    """Cancel a pending scheduled email."""
    try:
        scheduled = ScheduledEmail.objects.get(id=scheduled_id)
    except ScheduledEmail.DoesNotExist:
        return JsonResponse({'success': False, 'error': 'Scheduled email not found'}, status=404)

    if scheduled.status == 'sent':
        return JsonResponse({'success': False, 'error': 'Cannot cancel a sent email'}, status=400)

    scheduled.status = 'cancelled'
    scheduled.save()
    return JsonResponse({'success': True})


@csrf_exempt
@require_http_methods(["POST"])
def api_scheduled_send_now(request, scheduled_id):
    """Send a scheduled email immediately, skipping its schedule."""
    try:
        scheduled = ScheduledEmail.objects.get(id=scheduled_id)
    except ScheduledEmail.DoesNotExist:
        return JsonResponse({'success': False, 'error': 'Scheduled email not found'}, status=404)

    email = request.session.get('smtp_email')
    password = request.session.get('smtp_password')
    connected = request.session.get('smtp_connected', False)

    if not connected or not email or not password:
        return JsonResponse({'success': False, 'error': 'Not connected. Please connect first.'}, status=401)

    recipient = _sanitize_header_field(scheduled.recipient)
    subject = _sanitize_header_field(scheduled.subject)
    body = scheduled.body
    host, port = _get_smtp_server(email)

    try:
        msg = MIMEMultipart()
        msg['From'] = email
        msg['To'] = recipient
        msg['Subject'] = subject
        msg.attach(MIMEText(body, 'plain'))

        server = smtplib.SMTP(host, port, timeout=15)
        server.ehlo()
        server.starttls()
        server.ehlo()
        server.login(email, password)
        server.sendmail(email, recipient, msg.as_string())
        server.quit()

        scheduled.status = 'sent'
        scheduled.sent_at = datetime.now()
        scheduled.save()

        SentEmail.objects.create(
            recipient=recipient, subject=subject, body=body,
            status='sent', from_scheduled=scheduled
        )
        return JsonResponse({'success': True, 'message': f'Sent to {recipient}'})

    except Exception as e:
        scheduled.status = 'failed'
        scheduled.error_message = str(e)
        scheduled.save()
        return JsonResponse({'success': False, 'error': str(e)}, status=500)


# ---- Bulk Send API ----

@csrf_exempt
@require_http_methods(["POST"])
def api_bulk_send(request):
    """Start a bulk send job. Requires UI login — stores sender credentials per email."""
    sender_email = request.session.get('smtp_email')
    sender_password = request.session.get('smtp_password')
    connected = request.session.get('smtp_connected', False)

    if not connected or not sender_email or not sender_password:
        return JsonResponse({
            'success': False,
            'error': 'Not connected. Please connect your email first.'
        }, status=401)

    try:
        data = json.loads(request.body)
    except json.JSONDecodeError:
        return JsonResponse({'success': False, 'error': 'Invalid JSON'}, status=400)

    template_id = data.get('template_id')
    recipient_ids = data.get('recipient_ids', [])
    scheduled_at_str = data.get('scheduled_at')
    recurrence = data.get('recurrence', '')
    name = data.get('name', f'Bulk send {datetime.now().strftime("%b %d %Y")}')

    if not template_id:
        return JsonResponse({'success': False, 'error': 'Template is required'}, status=400)

    try:
        tmpl = EmailTemplate.objects.get(id=template_id)
    except EmailTemplate.DoesNotExist:
        return JsonResponse({'success': False, 'error': 'Template not found'}, status=404)

    if recipient_ids:
        recipients = EmailRecipient.objects.filter(id__in=recipient_ids)
    else:
        recipients = EmailRecipient.objects.all()

    total = recipients.count()
    job = BulkSendJob.objects.create(
        name=name, template=tmpl, total_recipients=total,
        scheduled_at=_parse_datetime(scheduled_at_str),
        status='queued',
    )

    for r in recipients:
        scheduled = ScheduledEmail(
            template=tmpl, recipient=r.email, recipient_name=r.name,
            subject=tmpl.subject, body=tmpl.body,
            scheduled_at=_parse_datetime(scheduled_at_str) or datetime.now(),
            recurrence=recurrence,
            sender_email=sender_email,
        )
        scheduled.set_sender_password(sender_password)
        scheduled.save()

    job.status = 'queued'
    job.save()
    return JsonResponse({'success': True, 'job': {
        'id': job.id, 'name': job.name, 'total': job.total_recipients,
        'status': job.status,
    }})


@require_http_methods(["GET"])
def api_bulk_jobs(request):
    """List all bulk send jobs."""
    jobs = BulkSendJob.objects.all()[:20]
    data = [
        {
            'id': j.id, 'name': j.name, 'total': j.total_recipients,
            'processed': j.processed, 'succeeded': j.succeeded, 'failed': j.failed,
            'status': j.status,
            'scheduled_at': j.scheduled_at.isoformat() if j.scheduled_at else None,
            'created_at': j.created_at.strftime('%b %d, %Y %I:%M %p'),
        }
        for j in jobs
    ]
    return JsonResponse({'jobs': data})


# ---- Utility ----

def _parse_datetime(dt_string):
    """Parse ISO datetime string into datetime object."""
    from datetime import datetime
    if not dt_string:
        return None
    formats = ['%Y-%m-%dT%H:%M:%S', '%Y-%m-%dT%H:%M', '%Y-%m-%d %H:%M:%S', '%Y-%m-%d']
    for fmt in formats:
        try:
            return datetime.strptime(dt_string, fmt)
        except ValueError:
            pass
    return None
