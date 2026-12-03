# Generated for Zoom webhook meeting status tracking.

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("contenido", "0001_initial"),
    ]

    operations = [
        migrations.CreateModel(
            name="ZoomMeeting",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("meeting_id", models.CharField(db_index=True, max_length=40)),
                ("meeting_uuid", models.CharField(blank=True, db_index=True, max_length=255)),
                ("topic", models.CharField(blank=True, max_length=255)),
                ("status", models.CharField(choices=[("live", "En vivo"), ("ended", "Finalizada")], default="ended", max_length=10)),
                ("started_at", models.DateTimeField(blank=True, null=True)),
                ("ended_at", models.DateTimeField(blank=True, null=True)),
                ("last_event_ts", models.BigIntegerField(default=0)),
                ("updated_at", models.DateTimeField(auto_now=True)),
            ],
            options={
                "verbose_name": "Reunión de Zoom",
                "verbose_name_plural": "Reuniones de Zoom",
                "ordering": ["-updated_at"],
            },
        ),
    ]
