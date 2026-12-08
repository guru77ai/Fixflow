"""
Views for Financial module
"""
from django.views.generic import ListView
from django.contrib.auth.mixins import LoginRequiredMixin
from apps.core.mixins import OrganizationContextMixin, BranchContextMixin


class DashboardView(LoginRequiredMixin, OrganizationContextMixin, BranchContextMixin, ListView):
    template_name = 'financial/dashboard.html'

    def get_queryset(self):
        return []

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['module'] = 'financial'
        return context
