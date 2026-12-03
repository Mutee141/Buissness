# 0013 previously just altered model options — those are now baked into 0012.
# This migration is kept as an empty placeholder so the django_migrations table
# record (which already exists) remains valid.

from django.db import migrations


class Migration(migrations.Migration):

    dependencies = [
        ('core', '0012_auditlog'),
    ]

    operations = [
        # No-op: options were merged into 0012's SeparateDatabaseAndState block.
    ]
