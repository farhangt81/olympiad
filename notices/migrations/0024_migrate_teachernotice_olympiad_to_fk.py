from django.db import migrations

def forwards(apps, schema_editor):
    Olympiad = apps.get_model("academics", "Olympiad")

    TeacherNotice = apps.get_model("notices", "TeacherNotice")

    def get_olympiad(name):
        if not name:
            return None
        obj, _ = Olympiad.objects.get_or_create(name=name.strip())
        return obj

    # Notice
    for n in TeacherNotice.objects.all().iterator():
        olympiad_text = getattr(n, "olympiad_text", None)
        olympiad_text = olympiad_text.removeprefix("المپیاد ") if olympiad_text else None
        o = get_olympiad(olympiad_text)
        n.olympiad_id = o.id if o else None
        n.save(update_fields=["olympiad"])


class Migration(migrations.Migration):
    dependencies = [
        ("academics", "0001_initial"),
        ("notices", "0023_teachernotice_olympiad_and_more"),
    ]

    operations = [
        migrations.RunPython(forwards),
    ]
