from django.contrib import admin
from .models import SentEmail, EmailTemplate, EmailRecipient, ScheduledEmail, BulkSendJob


@admin.register(SentEmail)
class SentEmailAdmin(admin.ModelAdmin):
    list_display = ('recipient', 'subject', 'sent_at', 'status')
    list_filter = ('status', 'sent_at')
    search_fields = ('recipient', 'subject')
    readonly_fields = ('sent_at',)


@admin.register(EmailTemplate)
class EmailTemplateAdmin(admin.ModelAdmin):
    list_display = ('name', 'subject', 'created_at')
    search_fields = ('name', 'subject')
    readonly_fields = ('created_at', 'updated_at')


@admin.register(EmailRecipient)
class EmailRecipientAdmin(admin.ModelAdmin):
    list_display = ('email', 'name', 'created_at')
    search_fields = ('email', 'name')


@admin.register(ScheduledEmail)
class ScheduledEmailAdmin(admin.ModelAdmin):
    list_display = ('recipient', 'subject', 'scheduled_at', 'status', 'recurrence')
    list_filter = ('status', 'recurrence', 'scheduled_at')
    search_fields = ('recipient', 'subject')
    readonly_fields = ('created_at', 'sent_at')


@admin.register(BulkSendJob)
class BulkSendJobAdmin(admin.ModelAdmin):
    list_display = ('name', 'total_recipients', 'processed', 'succeeded', 'failed', 'status', 'created_at')
    list_filter = ('status', 'created_at')
    readonly_fields = ('created_at',)
