"""
Mixins for organization and branch context resolution in class-based views.

Delegates validation to the shared tenant resolver (apps.core.tenant) so
HTML views follow the same rules as middleware and the API layer.
"""
from django.contrib import messages
from django.contrib.auth.mixins import AccessMixin
from django.core.exceptions import PermissionDenied
from django.shortcuts import redirect
from django.utils.translation import gettext_lazy as _

from apps.core import tenant


class PilotTemplateMixin:
    """Serve the Fomantic-UI pilot template when explicitly requested.

    Temporary migration scaffolding (?ui=fomantic); removed at the end of
    the Bootstrap migration once every page renders the new shell.
    """

    pilot_template_name = None
    default_template_name = None

    def get_template_names(self):
        if self.pilot_template_name and self.request.GET.get("ui") == "fomantic":
            return [self.pilot_template_name]
        return [self.default_template_name]


class OrganizationContextMixin(AccessMixin):
    """
    Resolves and validates the current organization for the request.

    Sets request.organization. Fails closed (403 or redirect) when the user
    has no valid organization context.
    """
    organization_url_kwarg = 'organization_pk'
    organization_url_param = 'organization_id'
    organization_session_key = 'organization_id'

    def get_organization(self):
        return getattr(self.request, 'organization', None)

    def get_organization_id(self):
        organization = self.get_organization()
        return organization.pk if organization else None

    def dispatch(self, request, *args, **kwargs):
        if not request.user.is_authenticated:
            return self.handle_no_permission()

        organization = tenant.resolve_organization(request)
        if organization is None:
            # A client-supplied identifier that failed validation is a
            # authorization failure, not a missing selection.
            explicit = (
                self.kwargs.get(self.organization_url_kwarg)
                or request.GET.get(self.organization_url_param)
            )
            if explicit:
                raise PermissionDenied(_('You do not have access to this organization.'))
            messages.error(request, _('Please select an organization.'))
            return redirect('organization_select')

        request.organization = organization
        request.session[self.organization_session_key] = str(organization.pk)
        return super().dispatch(request, *args, **kwargs)


class BranchContextMixin(AccessMixin):
    """
    Resolves and validates the current branch for the request.

    Sets request.branch. Requires organization context to be present.
    """
    branch_url_kwarg = 'branch_pk'
    branch_url_param = 'branch_id'
    branch_session_key = 'branch_id'

    def get_branch(self):
        return getattr(self.request, 'branch', None)

    def get_branch_id(self):
        branch = self.get_branch()
        return branch.pk if branch else None

    def dispatch(self, request, *args, **kwargs):
        if not request.user.is_authenticated:
            return self.handle_no_permission()

        organization = tenant.resolve_organization(request)
        if organization is None:
            raise PermissionDenied(_('Organization context required.'))

        branch = tenant.resolve_branch(request, organization)
        if branch is None:
            explicit = (
                self.kwargs.get(self.branch_url_kwarg)
                or request.GET.get(self.branch_url_param)
            )
            if explicit:
                raise PermissionDenied(_('You do not have access to this branch.'))
            if tenant.get_accessible_branches(request.user, organization).exists():
                messages.error(request, _('Please select a branch.'))
                return redirect('branch_select')
            request.branch = None
            request.organization = organization
            return super().dispatch(request, *args, **kwargs)

        request.organization = organization
        request.branch = branch
        request.session[self.branch_session_key] = str(branch.pk)
        return super().dispatch(request, *args, **kwargs)


class OrganizationAndBranchContextMixin(OrganizationContextMixin, BranchContextMixin):
    """Convenience mixin combining organization and branch context resolution."""
    pass
