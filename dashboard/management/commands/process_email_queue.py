"""
Management command to process pending scheduled emails.
Run every minute via cron: * * * * * python manage.py process_email_queue

Sender credentials are stored (encrypted) per scheduled email —
set automatically when the user schedules via the UI.
No .env credentials needed.
"""
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart

from django.core.management.base import BaseCommand
from django.utils import timezone

from dashboard.models import ScheduledEmail, SentEmail


SMTP_SERVERS = {
    'gmail.com': ('smtp.gmail.com', 587),
    'outlook.com': ('smtp-mail.outlook.com', 587),
    'hotmail.com': ('smtp-mail.outlook.com', 587),
    'live.com': ('smtp-mail.outlook.com', 587),
    'yahoo.com': ('smtp.mail.yahoo.com', 587),
    'yahoo.in': ('smtp.mail.yahoo.com', 587),
}


def _get_smtp_server(email):
    domain = email.split('@')[-1].lower()
    return SMTP_SERVERS.get(domain, ('smtp.gmail.com', 587))


def _sanitize(value):
    return value.replace('\r', '').replace('\n', '')


class Command(BaseCommand):
    help = 'Process pending scheduled emails using per-email encrypted credentials'

    def add_arguments(self, parser):
        parser.add_argument(
            '--dry-run',
            action='store_true',
            help='Show what would be sent without actually sending'
        )

    def handle(self, *args, **options):
        dry_run = options['dry_run']
        now = timezone.now()

        pending = ScheduledEmail.objects.filter(
            status='pending',
            scheduled_at__lte=now
        ).order_by('scheduled_at')

        if not pending.exists():
            self.stdout.write('No pending emails to send.')
            return

        self.stdout.write(f'Found {pending.count()} pending email(s).')

        for scheduled in pending:
            self.process_scheduled_email(scheduled, dry_run)

        self.stdout.write(self.style.SUCCESS('Done.'))

    def process_scheduled_email(self, scheduled, dry_run=False):
        # Get sender credentials from the scheduled email itself
        email = scheduled.sender_email
        try:
            password = scheduled.get_sender_password()
        except Exception:
            password = ''

        if not email or not password:
            self.stdout.write(
                self.style.WARNING(
                    f'Scheduled #{scheduled.id} skipped — no sender credentials stored. '
                    'The user must schedule emails while connected via the UI.'
                )
            )
            return

        if dry_run:
            self.stdout.write(
                f'[DRY RUN] Would send from {email} to {scheduled.recipient}: {scheduled.subject}'
            )
            return

        host, port = _get_smtp_server(email)
        recipient = _sanitize(scheduled.recipient)
        subject = _sanitize(scheduled.subject)
        body = scheduled.body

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
            scheduled.sent_at = timezone.now()
            scheduled.save()

            SentEmail.objects.create(
                recipient=recipient, subject=subject, body=body,
                status='sent', from_scheduled=scheduled
            )

            self.stdout.write(
                self.style.SUCCESS(f'✓ Sent to {recipient} (#{scheduled.id})')
            )

        except Exception as e:
            scheduled.status = 'failed'
            scheduled.error_message = str(e)
            scheduled.save()

            SentEmail.objects.create(
                recipient=recipient, subject=subject, body=body,
                status='failed', error_message=str(e), from_scheduled=scheduled
            )

            self.stdout.write(
                self.style.ERROR(f'✗ Failed {recipient} (#{scheduled.id}): {e}')
            )
