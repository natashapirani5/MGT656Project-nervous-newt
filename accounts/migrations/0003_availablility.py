import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('trips', '0002_itinerary_proposals'),
    ]

    operations = [
        migrations.CreateModel(
            name='Availability',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('date', models.DateField()),
                ('is_available', models.BooleanField()),
                ('membership', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='availability', to='trips.membership')),
            ],
            options={
                'verbose_name_plural': 'availability',
                'ordering': ['date'],
                'constraints': [models.UniqueConstraint(fields=('membership', 'date'), name='unique_member_day')],
            },
        ),
    ]
