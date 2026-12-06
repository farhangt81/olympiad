from django.db import migrations

def forwards(apps, schema_editor):
    Olympiad = apps.get_model("academics", "Olympiad")
    Course = apps.get_model("academics", "Course")

    CourseNoticeColor = apps.get_model("notices", "CourseNoticeColor")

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
    for n in CourseNoticeColor.objects.all().iterator():
        olympiad_text = getattr(n, "olympiad_text", None)
        olympiad_text = olympiad_text.removeprefix("المپیاد ") if olympiad_text else None
        o = get_olympiad(olympiad_text)
        c = get_course(getattr(n, "course_text", None))
        n.olympiad_id = o.id if o else None
        n.course_id = c.id if c else None
        n.save(update_fields=["olympiad", "course"])


class Migration(migrations.Migration):
    dependencies = [
        ("academics", "0001_initial"),
        ("notices", "0030_coursenoticecolor_course_coursenoticecolor_olympiad_and_more"),
    ]

    operations = [
        migrations.RunPython(forwards),
    ]
