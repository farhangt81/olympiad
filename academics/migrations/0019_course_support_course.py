from django.db import migrations, models
import django.db.models.deletion


def link_existing_camps(apps, schema_editor):
    courses = apps.get_model("academics", "Course").objects.using(schema_editor.connection.alias)
    camps = courses.filter(name="کمپ طلاگیری")
    for semester in camps.order_by().values_list("semester", flat=True).distinct():
        sources = camps.filter(semester=semester)
        targets = courses.filter(name="رفع اشکال کمپ طلاگیری", semester=semester)
        if sources.count() == 1 and targets.count() == 1:
            sources.update(support_course_id=targets.get().pk)


class Migration(migrations.Migration):
    dependencies = [("academics", "0018_alter_course_semester")]
    operations = [
        migrations.AddField(
            model_name="course", name="support_course",
            field=models.ForeignKey(
                "academics.course", on_delete=django.db.models.deletion.SET_NULL,
                related_name="source_courses", null=True, blank=True, verbose_name="کلاس رفع اشکال",
            ),
        ),
        migrations.RunPython(link_existing_camps, migrations.RunPython.noop),
    ]
