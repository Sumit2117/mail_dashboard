from django.db import models
import re


class SentEmail(models.Model):
    """Model to store history of emails sent through the dashboard."""
    recipient = models.EmailField()
    subject = models.CharField(max_length=500)
    body = models.TextField()
    sent_at = models.DateTimeField(auto_now_add=True)
    status = models.CharField(
        max_length=20,
        choices=[('sent', 'Sent'), ('failed', 'Failed')],
        default='sent'
    )
    error_message = models.TextField(blank=True, default='')
    from_template = models.ForeignKey(
        'EmailTemplate', on_delete=models.SET_NULL, null=True, blank=True
    )
    from_scheduled = models.ForeignKey(
        'ScheduledEmail', on_delete=models.SET_NULL, null=True, blank=True
    )

    class Meta:
        ordering = ['-sent_at']

    def __str__(self):
        return f"To: {self.recipient} | {self.subject} | {self.sent_at:%Y-%m-%d %H:%M}"


class EmailTemplate(models.Model):
    """Reusable email template with variable placeholders."""
    name = models.CharField(max_length=100)
    subject = models.CharField(max_length=500)
    body = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return self.name

    def get_variables(self):
        """Extract {{variable}} placeholders from subject and body."""
        pattern = re.compile(r'\{\{(\w+)\}\}')
        variables = set()
        variables.update(pattern.findall(self.subject))
        variables.update(pattern.findall(self.body))
        return sorted(variables)


class EmailRecipient(models.Model):
    """Stored contacts for bulk sending."""
    email = models.EmailField(unique=True)
    name = models.CharField(max_length=200, blank=True, default='')
    variables = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.name or self.email}"


class ScheduledEmail(models.Model):
    """Email queued for future sending."""
    STATUS_CHOICES = [
        ('pending', 'Pending'),
        ('sent', 'Sent'),
        ('failed', 'Failed'),
        ('cancelled', 'Cancelled'),
    ]
    RECURRENCE_CHOICES = [
        ('', 'One-time'),
        ('daily', 'Daily'),
        ('weekly', 'Weekly'),
        ('monthly', 'Monthly'),
    ]

    template = models.ForeignKey(
        EmailTemplate, on_delete=models.SET_NULL, null=True, blank=True
    )
    recipient = models.EmailField()
    recipient_name = models.CharField(max_length=200, blank=True, default='')
    subject = models.CharField(max_length=500)
    body = models.TextField()
    scheduled_at = models.DateTimeField()
    recurrence = models.CharField(
        max_length=20, choices=RECURRENCE_CHOICES, default='', blank=True
    )
    status = models.CharField(
        max_length=20, choices=STATUS_CHOICES, default='pending'
    )
    error_message = models.TextField(blank=True, default='')
    sent_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    # Sender credentials — encrypted, set from session at schedule time
    sender_email = models.EmailField(blank=True, default='')
    sender_password_encrypted = models.TextField(blank=True, default='')

    class Meta:
        ordering = ['scheduled_at']

    def __str__(self):
        return f"To: {self.recipient} | {self.subject} | {self.scheduled_at:%Y-%m-%d %H:%M}"

    def set_sender_password(self, plain_password):
        """Encrypt and store the sender's app password."""
        from cryptography.fernet import Fernet
        from django.conf import settings
        f = Fernet(settings.FERNET_KEY)
        self.sender_password_encrypted = f.encrypt(plain_password.encode()).decode()

    def get_sender_password(self):
        """Decrypt and return the sender's app password."""
        if not self.sender_password_encrypted:
            return ''
        from cryptography.fernet import Fernet
        from django.conf import settings
        f = Fernet(settings.FERNET_KEY)
        return f.decrypt(self.sender_password_encrypted.encode()).decode()



class BulkSendJob(models.Model):
    """Tracks a bulk email send operation."""
    STATUS_CHOICES = [
        ('draft', 'Draft'),
        ('queued', 'Queued'),
        ('processing', 'Processing'),
        ('completed', 'Completed'),
        ('failed', 'Failed'),
    ]

    name = models.CharField(max_length=200)
    template = models.ForeignKey(
        EmailTemplate, on_delete=models.SET_NULL, null=True
    )
    total_recipients = models.IntegerField(default=0)
    processed = models.IntegerField(default=0)
    succeeded = models.IntegerField(default=0)
    failed = models.IntegerField(default=0)
    status = models.CharField(
        max_length=20, choices=STATUS_CHOICES, default='draft'
    )
    scheduled_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.name} ({self.status})"

