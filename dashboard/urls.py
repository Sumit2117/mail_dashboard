from django.urls import path
from . import views

app_name = 'dashboard'

urlpatterns = [
    path('', views.index, name='index'),
    path('api/status/', views.api_connection_status, name='api_status'),
    path('api/connect/', views.api_connect, name='api_connect'),
    path('api/disconnect/', views.api_disconnect, name='api_disconnect'),
    path('api/send/', views.api_send_email, name='api_send'),
    path('api/history/', views.api_sent_history, name='api_history'),
    # Templates
    path('api/templates/', views.api_templates, name='api_templates'),
    path('api/templates/create/', views.api_templates_create, name='api_templates_create'),
    path('api/templates/<int:template_id>/', views.api_templates_update, name='api_templates_update'),
    path('api/templates/<int:template_id>/delete/', views.api_templates_delete, name='api_templates_delete'),
    # Recipients
    path('api/recipients/', views.api_recipients, name='api_recipients'),
    path('api/recipients/create/', views.api_recipients_create, name='api_recipients_create'),
    path('api/recipients/upload/', views.api_recipients_upload, name='api_recipients_upload'),
    path('api/recipients/<int:recipient_id>/', views.api_recipients_delete, name='api_recipients_delete'),
    # Scheduled
    path('api/scheduled/', views.api_scheduled, name='api_scheduled'),
    path('api/scheduled/create/', views.api_scheduled_create, name='api_scheduled_create'),
    path('api/scheduled/<int:scheduled_id>/', views.api_scheduled_delete, name='api_scheduled_delete'),
    path('api/scheduled/<int:scheduled_id>/send-now/', views.api_scheduled_send_now, name='api_scheduled_send_now'),
    # Bulk
    path('api/bulk/send/', views.api_bulk_send, name='api_bulk_send'),
    path('api/bulk/jobs/', views.api_bulk_jobs, name='api_bulk_jobs'),
]
