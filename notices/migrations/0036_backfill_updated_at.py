from django.db import migrations, models

def backfill(apps, schema_editor):
    for model_name in ["Notice", "TeacherNotice", "CourseNotice", "CourseNoticeException", "CourseNoticeOverride", "CourseNoticeMove"]:
        Notice = apps.get_model("notices", model_name)
        Notice.objects.filter(updated_at__isnull=True).update(
            updated_at=models.F("created_at")
        )

class Migration(migrations.Migration):
    dependencies = [
        ("notices", "0035_coursenotice_created_by_coursenotice_updated_at_and_more"),
    ]

    operations = [
        migrations.RunPython(backfill, migrations.RunPython.noop),
    ]
