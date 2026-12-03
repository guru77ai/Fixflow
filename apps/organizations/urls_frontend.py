"""
Frontend URLs for the organizations application.

Mounted outside the API URLConf so that organization management pages and
API endpoints follow the project's URL structure. Both naming conventions
(``detail`` and ``organization_detail``) are provided because templates and
code reference both.
"""
from django.urls import path
from . import views

app_name = 'organizations'

urlpatterns = [
    path('all/', views.organization_list_view, name='list'),
    path('new/', views.organization_create_view, name='create'),
    path('manage/<uuid:pk>/', views.organization_detail_view, name='detail'),
    path('manage/<uuid:pk>/edit/', views.organization_edit_view, name='edit'),
    path('manage/<uuid:pk>/delete/', views.organization_delete_view, name='delete'),

    # Aliases used by older templates and the dashboard navigation
    path('all/', views.organization_list_view, name='organization_list'),
    path('new/', views.organization_create_view, name='organization_create'),
    path('manage/<uuid:pk>/', views.organization_detail_view, name='organization_detail'),
    path('manage/<uuid:pk>/edit/', views.organization_edit_view, name='organization_edit'),
    path('manage/<uuid:pk>/delete/', views.organization_delete_view, name='organization_delete'),
]
