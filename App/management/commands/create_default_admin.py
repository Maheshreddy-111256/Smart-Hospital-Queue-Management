notepad App\management\commands\create_default_admin.py"""Create (or reset the password of) the default admin account.

Usage:  python manage.py create_default_admin
Credentials come from settings.DEFAULT_ADMIN (username admin / password Admin@123 unless overridden).
"""
from django.conf import settings
from django.contrib.auth.hashers import make_password
from django.core.management.base import BaseCommand

from App.models import User


class Command(BaseCommand):
    help = "Create the default admin account, or reset its password if it already exists."

    def handle(self, *args, **opts):
        cfg = settings.DEFAULT_ADMIN
        user, created = User.objects.get_or_create(
            fullname=cfg['fullname'],
            defaults={'email': cfg['email'], 'phone': cfg['phone'], 'role': 'admin', 'is_verified': True},
        )
        user.role, user.is_active = 'admin', True
        user.password = make_password(cfg['password'])
        user.save()
        self.stdout.write(self.style.SUCCESS(
            f"{'Created' if created else 'Reset'} admin -> username: {cfg['fullname']}"))
