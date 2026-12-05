"""
URLs for the audit_logs application.
"""
from django.urls import path
from . import views

app_name = 'audit_logs'

urlpatterns = [
    # API URLs (tenant-scoped: resolved organization only)
    path('', views.AuditLogListAPIView.as_view(), name='api_list'),
    path('<uuid:pk>/', views.AuditLogDetailAPIView.as_view(), name='api_detail'),
    path('financial/', views.FinancialAuditLogListAPIView.as_view(), name='api_financial_list'),
    path(
        'financial/<uuid:pk>/',
        views.FinancialAuditLogDetailAPIView.as_view(),
        name='api_financial_detail'),

    # Platform-wide paths (platform operators only)
    path('platform/', views.PlatformAuditLogListAPIView.as_view(), name='api_platform_list'),
    path('platform/financial/', views.PlatformFinancialAuditLogListAPIView.as_view(),
         name='api_platform_financial_list'),
]
