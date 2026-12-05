"""
URLs for the documents application.
"""
from django.urls import path
from . import views

app_name = 'documents'

urlpatterns = [
    # Frontend
    path('list/', views.document_list_view, name='list'),

    # API URLs
    path('', views.DocumentListAPIView.as_view(), name='api_list'),
    path('upload/', views.DocumentUploadAPIView.as_view(), name='api_upload'),
    path('<uuid:pk>/', views.DocumentDetailAPIView.as_view(), name='api_detail'),
    path('<uuid:pk>/download/', views.DocumentDownloadAPIView.as_view(), name='api_download'),
    path('<uuid:pk>/versions/', views.DocumentVersionListAPIView.as_view(), name='api_versions'),
    path('versions/<uuid:pk>/download/',
         views.DocumentVersionDownloadAPIView.as_view(), name='api_version_download'),
]
