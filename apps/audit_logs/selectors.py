"""
Selectors for the audit_logs application.

Audit data is tenant-scoped: list and detail queries are always bound to the
validated organization on the request (``request.organization`` resolved by
the shared tenant resolver, which requires an active membership and an active
organization). Detail lookups never fetch by global primary key first; they
query the authorized queryset, so a cross-tenant ID resolves to 404 without
leaking existence.

Platform-wide audit access is a separate capability
(``tenant.is_platform_operator``) exposed through dedicated platform
endpoints, never implicitly granted to organization owners/admins.

Sensitive request metadata (IP address, user agent, request path) and
old/new value snapshots are only returned to organization administrators
and platform operators; ordinary members get the event facts without that
metadata.
"""
from django.db.models import Q

from apps.core import tenant

from .models import AuditLog, FinancialAuditLog

LIST_LIMIT = 100


class AuditLogSelector:
    """
    Selector for audit log queries.
    """

    def __init__(self, request):
        self.request = request
        self.user = request.user
        self.organization = getattr(request, 'organization', None)
        self.branch = getattr(request, 'branch', None)
        self.is_platform_operator = tenant.is_platform_operator(self.user)
        self.is_org_admin = (
            tenant.is_organization_admin(self.user, self.organization)
            if self.organization is not None
            else False
        )

    def _can_see_sensitive_fields(self):
        return self.is_org_admin or self.is_platform_operator

    def _tenant_queryset(self, model, **filters):
        """
        Authorized base queryset: resolved organization only, restricted to
        the caller's currently authorized branches (plus organization-level
        events) for callers without organization-wide visibility. The branch
        set always comes from the shared tenant policy, so a revoked grant
        takes effect immediately. Missing tenant context yields an empty
        queryset (the permission layer has already denied the request).
        """
        if self.organization is None:
            return model.objects.none()
        queryset = model.objects.filter(organization=self.organization)
        if not self._can_see_sensitive_fields():
            authorized_branches = tenant.get_accessible_branches(
                self.user, self.organization
            )
            queryset = queryset.filter(
                Q(branch__in=authorized_branches) | Q(branch__isnull=True)
            )
        return queryset

    def _platform_queryset(self, model, **filters):
        """
        Platform-wide queryset; platform operators only. Other callers get an
        empty queryset (the platform endpoints also enforce 403).
        """
        if not self.is_platform_operator:
            return model.objects.none()
        return model.objects.all()

    def _apply_filters(self, queryset, filters, search_fields):
        if 'action' in filters:
            queryset = queryset.filter(action=filters['action'])

        if 'operation' in filters:
            queryset = queryset.filter(operation=filters['operation'])

        if 'entity_type' in filters:
            queryset = queryset.filter(entity_type=filters['entity_type'])

        if 'start_date' in filters:
            queryset = queryset.filter(created_at__gte=filters['start_date'])

        if 'end_date' in filters:
            queryset = queryset.filter(created_at__lte=filters['end_date'])

        if 'search' in filters and filters['search']:
            search = filters['search']
            conditions = Q()
            for field in search_fields:
                conditions |= Q(**{f'{field}__icontains': search})
            queryset = queryset.filter(conditions)

        return queryset

    def get_audit_log(self, pk):
        """
        Get an audit log by ID within the authorized tenant queryset.
        """
        try:
            log = self._tenant_queryset(AuditLog).get(pk=pk)
        except (AuditLog.DoesNotExist, ValueError, TypeError):
            return None
        return self.get_audit_log_data(log)

    def get_audit_logs(self, **filters):
        """
        List audit logs for the resolved organization only.
        """
        queryset = self._apply_filters(
            self._tenant_queryset(AuditLog, **filters),
            filters,
            ('action', 'entity_type', 'entity_repr', 'user__email'),
        )
        return [
            self.get_audit_log_data(log)
            for log in queryset.order_by('-created_at')[:LIST_LIMIT]
        ]

    def get_all_audit_logs(self, **filters):
        """
        Platform-wide audit log list (platform operators only).
        """
        queryset = self._apply_filters(
            self._platform_queryset(AuditLog, **filters),
            filters,
            ('action', 'entity_type', 'entity_repr', 'user__email'),
        )
        return [
            self.get_audit_log_data(log, include_organization=True)
            for log in queryset.order_by('-created_at')[:LIST_LIMIT]
        ]

    def get_audit_log_data(self, log, include_organization=False):
        """
        Get audit log data for responses, redacting sensitive metadata from
        callers without organization-wide visibility.
        """
        sensitive = self._can_see_sensitive_fields()
        data = {
            'id': str(log.id),
            'action': log.action,
            'action_display': log.get_action_display(),
            'user': {
                'id': str(log.user.id) if log.user else None,
                'email': log.user.email if log.user else None,
                'username': log.user.username if log.user else None,
            } if log.user else None,
            'user_email': log.user_email if sensitive else None,
            'entity_type': log.entity_type,
            'entity_id': str(log.entity_id) if log.entity_id else None,
            'entity_repr': log.entity_repr,
            'organization': {
                'id': str(log.organization.id) if log.organization else None,
                'name': log.organization.name if log.organization else None,
            } if (include_organization or sensitive) and log.organization else None,
            'branch': {
                'id': str(log.branch.id) if log.branch else None,
                'name': log.branch.name if log.branch else None,
            } if log.branch else None,
            'changed_fields': log.changed_fields if sensitive else [],
            'notes': log.notes,
            'is_successful': log.is_successful,
            'error_message': log.error_message if sensitive else None,
            'created_at': log.created_at.isoformat(),
        }
        if sensitive:
            data.update({
                'ip_address': log.ip_address,
                'user_agent': log.user_agent,
                'request_path': log.request_path,
                'old_values': log.old_values,
                'new_values': log.new_values,
            })
        return data

    def get_financial_audit_log(self, pk):
        """
        Get a financial audit log by ID within the authorized tenant queryset.
        """
        try:
            log = self._tenant_queryset(FinancialAuditLog).get(pk=pk)
        except (FinancialAuditLog.DoesNotExist, ValueError, TypeError):
            return None
        return self.get_financial_audit_log_data(log)

    def get_financial_audit_logs(self, **filters):
        """
        List financial audit logs for the resolved organization only.
        """
        queryset = self._apply_filters(
            self._tenant_queryset(FinancialAuditLog, **filters),
            filters,
            ('operation', 'reference', 'related_entity_type'),
        )
        return [
            self.get_financial_audit_log_data(log)
            for log in queryset.order_by('-created_at')[:LIST_LIMIT]
        ]

    def get_all_financial_audit_logs(self, **filters):
        """
        Platform-wide financial audit list (platform operators only).
        """
        queryset = self._apply_filters(
            self._platform_queryset(FinancialAuditLog, **filters),
            filters,
            ('operation', 'reference', 'related_entity_type'),
        )
        return [
            self.get_financial_audit_log_data(log, include_organization=True)
            for log in queryset.order_by('-created_at')[:LIST_LIMIT]
        ]

    def get_financial_audit_log_data(self, log, include_organization=False):
        """
        Get financial audit log data for responses, redacting sensitive
        metadata from callers without organization-wide visibility.
        """
        sensitive = self._can_see_sensitive_fields()
        return {
            'id': str(log.id),
            'operation': log.operation,
            'operation_display': log.get_operation_display(),
            'user': {
                'id': str(log.user.id) if log.user else None,
                'email': log.user.email if log.user else None,
                'username': log.user.username if log.user else None,
            } if log.user else None,
            'amount': float(log.amount),
            'currency': log.currency,
            'reference': log.reference,
            'related_entity_type': log.related_entity_type,
            'related_entity_id': str(log.related_entity_id) if log.related_entity_id else None,
            'organization': {
                'id': str(log.organization.id) if log.organization else None,
                'name': log.organization.name if log.organization else None,
            } if (include_organization or sensitive) and log.organization else None,
            'branch': {
                'id': str(log.branch.id) if log.branch else None,
                'name': log.branch.name if log.branch else None,
            } if log.branch else None,
            'created_at': log.created_at.isoformat(),
        }
