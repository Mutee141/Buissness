# Replaces the unmanaged stub created in 0012 and the options change in 0013.
# Uses SeparateDatabaseAndState so Django's migration state matches the real
# AuditLog model without running any DDL (the audit_auditlog table already
# exists with all columns in the database).

import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('core', '0011_alter_timeentry_project_alter_timeentry_task_and_more'),
    ]

    operations = [
        # Bring the migration state up to date with the real model.
        # database_operations=[] means: touch nothing in the DB.
        migrations.SeparateDatabaseAndState(
            database_operations=[],
            state_operations=[
                migrations.CreateModel(
                    name='AuditLog',
                    fields=[
                        ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                        ('action', models.CharField(
                            choices=[
                                ('create', 'Created'),
                                ('update', 'Updated'),
                                ('delete', 'Deleted'),
                                ('login',  'Logged in'),
                                ('logout', 'Logged out'),
                            ],
                            default='create',
                            max_length=20,
                        )),
                        ('model_name',  models.CharField(max_length=50,  default='')),
                        ('object_repr', models.CharField(max_length=255, default='')),
                        ('object_id',   models.CharField(max_length=50,  blank=True)),
                        ('ip_address',  models.GenericIPAddressField(blank=True, null=True)),
                        ('extra_info',  models.TextField(blank=True)),
                        ('timestamp',   models.DateTimeField(auto_now_add=True)),
                        ('user', models.ForeignKey(
                            null=True,
                            on_delete=django.db.models.deletion.SET_NULL,
                            related_name='audit_logs',
                            to=settings.AUTH_USER_MODEL,
                        )),
                    ],
                    options={
                        'db_table': 'audit_auditlog',
                        'ordering': ['-timestamp'],
                    },
                ),
            ],
        ),
    ]
