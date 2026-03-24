from django.conf import settings
from django.db import migrations
from django.contrib.auth.hashers import make_password


def create_default_user(apps, schema_editor):
    app_label, model_name = settings.AUTH_USER_MODEL.split('.')
    User = apps.get_model(app_label, model_name)
    if not User.objects.filter(username='MINTEMBA').exists():
        user = User(
            username='MINTEMBA',
            is_staff=True,
            is_superuser=True,
            password=make_password('051997'),
        )
        user.save()


def delete_default_user(apps, schema_editor):
    app_label, model_name = settings.AUTH_USER_MODEL.split('.')
    User = apps.get_model(app_label, model_name)
    User.objects.filter(username='MINTEMBA').delete()


class Migration(migrations.Migration):

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.RunPython(create_default_user, delete_default_user),
    ]
