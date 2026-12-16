"""A channel without broadcasts in OK-Tools counts new films by release date."""

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('rueckblick', '0003_mail_text'),
    ]

    operations = [
        migrations.AddField(
            model_name='rueckblickconfig',
            name='count_broadcasts',
            field=models.BooleanField(default=True, help_text='Off for a channel that does not keep its broadcasts in OK-Tools: new films are then the releases made in the year that are confirmed or have a video, there are no cards about time on air, and everybody with a new film, a rental or a room booking in the year gets cards.', verbose_name='Count broadcasts'),
        ),
    ]
