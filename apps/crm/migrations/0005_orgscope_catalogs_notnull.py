import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('crm', '0004_orgscope_catalogs_backfill'),
    ]

    operations = [
        migrations.AlterField(
            model_name='customertype',
            name='organization',
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.CASCADE,
                related_name='customer_types',
                to='organizations.organization',
                verbose_name='Organization',
            ),
        ),
        migrations.AlterField(
            model_name='devicebrand',
            name='organization',
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.CASCADE,
                related_name='device_brands',
                to='organizations.organization',
                verbose_name='Organization',
            ),
        ),
        migrations.AlterField(
            model_name='devicemodel',
            name='organization',
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.CASCADE,
                related_name='device_models',
                to='organizations.organization',
                verbose_name='Organization',
            ),
        ),
    ]
