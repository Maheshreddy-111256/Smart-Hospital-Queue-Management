from django.conf import settings
from django.contrib.auth.hashers import make_password
from django.db import migrations


def create_default_admin(apps, schema_editor):
    User = apps.get_model('App', 'User')
    cfg = getattr(settings, 'DEFAULT_ADMIN', {})
    fullname = cfg.get('fullname', 'admin')
    if User.objects.filter(fullname=fullname).exists():
        return  # never overwrite an existing account
    email = cfg.get('email', 'admin@doctorapp.com')
    if User.objects.filter(email=email).exists():
        email = f'default.{email}'
    User.objects.create(
        fullname=fullname, email=email, phone=cfg.get('phone', '0000000000'),
        password=make_password(cfg.get('password', 'Admin@123')),
        role='admin', is_active=True, is_verified=True,
    )


def remove_default_admin(apps, schema_editor):
    pass  # keep the account on rollback


class Migration(migrations.Migration):
    dependencies = [('App', '0002_waiting_time_prediction')]
    operations = [migrations.RunPython(create_default_admin, remove_default_admin)]
