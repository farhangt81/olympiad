from django.db import migrations

def forwards(apps, schema_editor):
    Olympiad = apps.get_model("academics", "Olympiad")
    Course = apps.get_model("academics", "Course")

    Profile = apps.get_model("accounts", "Profile")

    def get_olympiad(name):
        if not name:
            return None
        obj, _ = Olympiad.objects.get_or_create(name=name.strip())
        return obj

    def get_course(name):
        if not name:
            return None
        obj, _ = Course.objects.get_or_create(name=name.strip())
        return obj

    # Notice
    for n in Profile.objects.all().iterator():
        olympiad_text = getattr(n, "olympiad_text", None)
        olympiad_text = olympiad_text.removeprefix("المپیاد ") if olympiad_text else None
        course_text = getattr(n, "course_text", None)
        o = get_olympiad(olympiad_text)
        c = get_course(course_text)
        n.olympiad_id = o.id if o else None
        n.course_id = c.id if c else None
        n.save(update_fields=["olympiad", "course"])


class Migration(migrations.Migration):
    dependencies = [
        ("academics", "0001_initial"),
        ("accounts", "0010_migrate_teacher_olympiad_to_fk"),
    ]

    operations = [
        migrations.RunPython(forwards),
    ]
