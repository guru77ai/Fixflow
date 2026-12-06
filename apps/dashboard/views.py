"""
Views for the dashboard application.
"""

from django.shortcuts import render
from django.contrib.auth.decorators import login_required
from django.utils.translation import gettext_lazy as _
from rest_framework.response import Response
from .services import DashboardService
from .selectors import DashboardSelector
from apps.core.api_base import TenantAPIView


@login_required
def dashboard_view(request):
    """
    Main dashboard view.
    """
    # Get dashboard data
    service = DashboardService(request)
    data = service.get_dashboard_data()

    # Breadcrumbs
    breadcrumbs = [{"name": _("Dashboard"), "url": None}]

    context = {
        "page_title": _("Dashboard"),
        "breadcrumbs": breadcrumbs,
        "stats": data.get("stats", {}),
        "recent_activity": data.get("recent_activity", []),
        "charts": data.get("charts", {}),
    }

    # UI-migration pilot: serve the Fomantic-UI shell when explicitly requested.
    template_name = "dashboard/dashboard.html"
    if request.GET.get("ui") == "fomantic":
        template_name = "fomantic/dashboard.html"

    return render(request, template_name, context)


class DashboardStatsAPIView(TenantAPIView):
    """
    API endpoint for dashboard statistics.
    """

    def get(self, request):
        selector = DashboardSelector(request)
        stats = selector.get_stats()
        return Response(stats)


class RecentActivityAPIView(TenantAPIView):
    """
    API endpoint for recent activity.
    """

    def get(self, request):
        selector = DashboardSelector(request)
        activity = selector.get_recent_activity()
        return Response(activity)
