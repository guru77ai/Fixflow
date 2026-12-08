"""
Signals for POS module
"""
from django.db.models import F
from django.db.models.signals import post_save
from django.dispatch import receiver

from apps.crm.models import Customer

from .models import Sale


@receiver(post_save, sender=Sale)
def update_customer_purchases(sender, instance, created, **kwargs):
    """Update customer's total purchases when a sale is created."""
    if created and instance.customer:
        Customer.objects.filter(pk=instance.customer_id).update(
            total_purchases=F('total_purchases') + instance.total_amount
        )
