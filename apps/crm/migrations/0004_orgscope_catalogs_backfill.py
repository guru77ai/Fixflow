"""Replicate global catalog rows per organization and repoint dependents."""
import uuid

from django.db import migrations


def replicate_forwards(apps, schema_editor):
    Organization = apps.get_model('organizations', 'Organization')
    Customer = apps.get_model('crm', 'Customer')
    Device = apps.get_model('crm', 'Device')
    RepairOrder = apps.get_model('repair', 'RepairOrder')

    customer_type_fields = ['name', 'code', 'description', 'is_active', 'color']
    device_brand_fields = ['name', 'code', 'logo', 'website', 'description', 'is_active']
    device_model_fields = ['name', 'code', 'image', 'specifications', 'is_active']

    customer_types = list(apps.get_model('crm', 'CustomerType').objects.all())
    device_brands = list(apps.get_model('crm', 'DeviceBrand').objects.all())
    device_models = list(apps.get_model('crm', 'DeviceModel').objects.all())

    for org in Organization.objects.all():
        for original in customer_types:
            copy = apps.get_model('crm', 'CustomerType')(
                id=uuid.uuid4(),
                organization=org,
                **{f: getattr(original, f) for f in customer_type_fields},
            )
            copy.save()
            Customer.objects.filter(
                organization=org, customer_type_id=original.pk
            ).update(customer_type_id=copy.pk)

        brand_map = {}
        for original in device_brands:
            copy = apps.get_model('crm', 'DeviceBrand')(
                id=uuid.uuid4(),
                organization=org,
                **{f: getattr(original, f) for f in device_brand_fields},
            )
            copy.save()
            brand_map[original.pk] = copy.pk
            Device.objects.filter(
                organization=org, brand_id=original.pk
            ).update(brand_id=copy.pk)
            RepairOrder.objects.filter(
                organization=org, device_brand_id=original.pk
            ).update(device_brand_id=copy.pk)

        for original in device_models:
            copy = apps.get_model('crm', 'DeviceModel')(
                id=uuid.uuid4(),
                organization=org,
                brand_id=brand_map[original.brand_id],
                **{f: getattr(original, f) for f in device_model_fields},
            )
            copy.save()
            Device.objects.filter(
                organization=org, model_id=original.pk
            ).update(model_id=copy.pk)
            RepairOrder.objects.filter(
                organization=org, device_model_id=original.pk
            ).update(device_model_id=copy.pk)

    apps.get_model('crm', 'CustomerType').objects.filter(
        organization__isnull=True
    ).delete()
    apps.get_model('crm', 'DeviceBrand').objects.filter(
        organization__isnull=True
    ).delete()
    apps.get_model('crm', 'DeviceModel').objects.filter(
        organization__isnull=True
    ).delete()


def replicate_backwards(apps, schema_editor):
    pass


class Migration(migrations.Migration):

    dependencies = [
        ('crm', '0003_orgscope_catalogs_nullable'),
        ('organizations', '0002_organizationmembership_is_active'),
        ('repair', '0002_rename_repair_order_number_idx_repair_repa_order_n_58c02a_idx_and_more'),
    ]

    operations = [
        migrations.RunPython(replicate_forwards, replicate_backwards),
    ]
