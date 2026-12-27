from django.db import migrations, models


def show_current_members(apps, schema_editor):
    """Les membres déjà visibles le restent ; seuls les suivants attendent la décision d'un modérateur."""
    apps.get_model('users', 'CustomUser').objects.filter(
        is_active=True, role__in=('moderateur', 'membre')).update(is_public=True)


class Migration(migrations.Migration):

    dependencies = [
        ('users', '0006_alter_customuser_role'),
    ]

    operations = [
        migrations.AddField(
            model_name='customuser',
            name='is_public',
            field=models.BooleanField(default=False, help_text='Affiche ce membre et sa page sur le site public. Sans effet si le compte est inactif.', verbose_name='affiché sur le site'),
        ),
        migrations.RunPython(show_current_members, migrations.RunPython.noop),
    ]
