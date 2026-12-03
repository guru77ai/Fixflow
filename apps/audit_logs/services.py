"""
Services for the audit_logs application.
"""
import logging

logger = logging.getLogger('apps.security')

from .models import AuditLog, FinancialAuditLog


class AuditLogService:
    """
    Service for audit log operations.
    """
    
    @staticmethod
    def create_audit_log(action, user, entity=None, **kwargs):
        """
        Create an audit log entry.
        """
        log = AuditLog.objects.create(
            action=action,
            user=user,
            user_email=user.email if user else None,
            entity_type=entity.__class__.__name__ if entity else kwargs.get('entity_type'),
            entity_id=entity.id if entity else kwargs.get('entity_id'),
            entity_repr=str(entity)[:255] if entity else kwargs.get('entity_repr'),
            organization=kwargs.get('organization'),
            branch=kwargs.get('branch'),
            ip_address=kwargs.get('ip_address'),
            user_agent=kwargs.get('user_agent'),
            request_path=kwargs.get('request_path'),
            old_values=kwargs.get('old_values', {}),
            new_values=kwargs.get('new_values', {}),
            changed_fields=kwargs.get('changed_fields', []),
            notes=kwargs.get('notes'),
            is_successful=kwargs.get('is_successful', True),
            error_message=kwargs.get('error_message')
        )
        return log
    
    @staticmethod
    def record(action, user, entity=None, **kwargs):
        """
        Best-effort audit entry that must never break the business action.

        Audit failures are logged internally (apps.security logger) instead of
        propagating, so a broken audit sink cannot roll back a sale or block a
        download. Callers pass request-derived context via kwargs
        (organization, branch, ip_address, request_path, user_agent).
        """
        try:
            return AuditLogService.create_audit_log(action, user, entity, **kwargs)
        except Exception:
            logger.exception(
                'Failed to write audit log (action=%s, user=%s, entity=%s)',
                action,
                getattr(user, 'pk', None),
                getattr(entity, 'pk', None),
            )
            return None

    @staticmethod
    def record_financial(operation, user, amount, currency='DZD', **kwargs):
        try:
            return AuditLogService.create_financial_audit_log(
                operation, user, amount, currency, **kwargs
            )
        except Exception:
            logger.exception(
                'Failed to write financial audit log (operation=%s, user=%s)',
                operation,
                getattr(user, 'pk', None),
            )
            return None

    @staticmethod
    def create_financial_audit_log(operation, user, amount, currency='DZD', **kwargs):
        """
        Create a financial audit log entry.
        """
        log = FinancialAuditLog.objects.create(
            operation=operation,
            user=user,
            amount=amount,
            currency=currency,
            reference=kwargs.get('reference'),
            related_entity_type=kwargs.get('related_entity_type'),
            related_entity_id=kwargs.get('related_entity_id'),
            organization=kwargs.get('organization'),
            branch=kwargs.get('branch'),
            notes=kwargs.get('notes')
        )
        return log
