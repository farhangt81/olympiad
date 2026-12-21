from unittest.mock import patch

from django.contrib.admin.models import ADDITION, CHANGE, DELETION, LogEntry
from django.contrib.auth.models import Permission, User
from django.test import Client, TestCase, override_settings
from django.urls import reverse

from academics.models import Course, Olympiad
from accounts.models import Profile, Teacher
from .models import CourseNotice, CourseNoticeException, CourseNoticeMove, CourseNoticeOverride


class StaffScheduleTests(TestCase):
    interval = {"from": "2026-03-21", "to": "2026-04-05"}

    @classmethod
    def setUpTestData(cls):
        cls.staff = User.objects.create_user("scheduler", is_staff=True)
        cls.student = User.objects.create_user("enrolled")
        cls.course = Course.objects.create(name="Spring", semester=1405)
        cls.subject = Olympiad.objects.create(name="Math")
        cls.teacher = Teacher.objects.create(name="Instructor", user=User.objects.create_user("teacher"), olympiad=cls.subject)
        Profile.objects.create(user=cls.student, course=cls.course, olympiad=cls.subject, national_code="0000000001")
        cls.url = reverse("staff-schedule-list")

    def setUp(self):
        self.client.force_login(self.staff)
        self.fields = {"topic": "Algebra", "teacher": self.teacher.pk, "starts_at": "09:00", "ends_at": "11:00",
                       "course_link": "", "number_of_period": 2}
        self.series = {**self.fields, "course": self.course.pk, "olympiad": self.subject.pk,
                       "start_date_jalali": "۱۴۰۵/۰۱/۰۱"}

    def grant(self, *actions):
        perms = Permission.objects.filter(content_type__app_label="notices",
                                          codename__in=[action + "_coursenotice" for action in actions])
        self.staff.user_permissions.add(*perms)

    def create(self, **fields):
        return self.client.post(self.url, self.series | fields, content_type="application/json")

    def events(self):
        return self.client.get(self.url, self.interval).json()["events"]

    def test_mixed_digits_in_time_date_and_periods(self):
        self.grant("add")
        result = self.create(starts_at="۰٩:۳٠", ends_at="١۱:۰۰", number_of_period="٢", start_date_jalali="۱۴٠۵/٠١/۰۱")
        self.assertEqual(result.status_code, 201, result.content)
        lesson = CourseNotice.objects.get()
        self.assertEqual((lesson.starts_at.isoformat(), lesson.ends_at.isoformat(), lesson.number_of_period),
                         ("09:30:00", "11:00:00", 2))

    def save(self, row, **fields):
        url = reverse("staff-schedule-edit-occurrence", args=[row["seriesId"], row["originalDate"]])
        return self.client.put(url, self.fields | {"version": row["version"]} | fields, content_type="application/json")

    @override_settings(REACT_PORTAL_ENABLED=True, REACT_STAFF_CALENDAR_ENABLED=True)
    def test_staff_views_preserve_filters_in_classic_links(self):
        self.grant("view")
        url = reverse("staff_calendar")
        filters = {"course": str(self.course.pk), "olympiad": str(self.subject.pk)}
        for view, length, classic_params in (
            ("day", 1, {"view": "day", "date": "2026-03-24"}),
            ("week", 7, {"week": "2026-03-21"}),
            ("month", 35, {"view": "month", "jy": 1405, "jm": 1}),
        ):
            with self.subTest(view=view):
                params = filters | {"view": view, "date": "2026-03-24"}
                config = self.client.get(url, params).context["schedule"]
                self.assertEqual(config["filters"], filters)
                self.assertEqual(config["window"]["mode"], view)
                self.assertEqual(len(config["window"]["days"]), length)
                classic = reverse("admin:course_notice_calendar", query=filters | classic_params)
                self.assertEqual(config["classic"], classic)
                with override_settings(REACT_STAFF_CALENDAR_ENABLED=False):
                    self.assertRedirects(self.client.get(url, params), classic, fetch_redirect_response=False)

    def test_filter_by_course_and_olympiad_before_expanding_sessions(self):
        self.grant("view")
        other = Course.objects.create(name=self.course.name, semester=1404)
        subject = Olympiad.objects.create(name="Physics")
        fields = dict(teacher=self.teacher, starts_at="10:00", ends_at="11:00", start_date="2026-03-21")
        weekly = CourseNotice.objects.create(**fields, course=self.course, olympiad=self.subject, repeat_weekly=True)
        CourseNoticeException.objects.create(series=weekly, date="2026-03-28")
        CourseNoticeMove.objects.create(series=weekly, original_date="2026-04-04", new_date="2026-03-25")
        CourseNotice.objects.create(**fields, course=other, olympiad=self.subject)
        CourseNotice.objects.create(**fields, course=self.course, olympiad=subject)

        def filtered(**params):
            return self.client.get(self.url, self.interval | params).json()["events"]

        self.assertEqual(len(filtered(course=self.course.pk)), 3)
        self.assertEqual(len(filtered(olympiad=self.subject.pk)), 3)
        self.assertEqual(filtered(course=other.pk, olympiad=subject.pk), [])
        rows = filtered(course=self.course.pk, olympiad=self.subject.pk, include_cancelled="1")
        self.assertEqual([row["seriesId"] for row in rows], [weekly.pk] * 3)
        self.assertTrue(rows[1]["moved"])
        self.assertTrue(rows[2]["cancelled"])
        for invalid in ({"course": "abc"}, {"olympiad": 2**63}):
            self.assertEqual(self.client.get(self.url, self.interval | invalid).status_code, 400)

    def test_weekly_series_single_change_and_conflict_recovery(self):
        self.grant("add", "change")
        response = self.create(repeat_weekly=True, repeat_until_jalali="۱۴۰۵/۰۱/۱۵")
        self.assertEqual(response.status_code, 201, response.content)
        first, middle, last = self.events()
        self.assertEqual([r["date"] for r in (first, middle, last)], ["2026-03-21", "2026-03-28", "2026-04-04"])
        self.assertEqual(self.save(middle, topic="Revision").status_code, 204)
        self.assertEqual(self.save(middle, topic="Lost update").status_code, 409)
        updated = self.events()[1]
        self.assertEqual(self.save(updated, topic="Second revision", starts_at="08:30").status_code, 204)
        self.assertEqual(CourseNotice.objects.get().created_by, self.staff)
        override = CourseNoticeOverride.objects.get()
        self.assertEqual((override.created_by, override.updated_by), (self.staff, self.staff))
        self.assertEqual(list(LogEntry.objects.order_by("pk").values_list("action_flag", flat=True)), [ADDITION, CHANGE, CHANGE])
        self.client.force_login(self.student)
        rows = self.client.get(reverse("calendar_api"), self.interval).json()["events"]
        self.assertEqual([row["topic"] for row in rows], ["Algebra", "Second revision", "Algebra"])
        self.assertEqual(rows[1]["start"], "08:30:00")
        self.assertNotIn("version", rows[1])

    def test_legacy_move_and_null_course_preserve_identity(self):
        self.grant("add", "change")
        pk = self.create().json()["seriesId"]
        CourseNotice.objects.filter(pk=pk).update(course=None)
        original, = self.events()
        move = CourseNoticeMove.objects.create(series_id=pk, original_date=original["date"], new_date="2026-04-02")
        CourseNoticeException.objects.create(series_id=pk, date=original["date"])
        self.assertEqual(self.save(original).status_code, 409)
        arrival, = self.events()
        self.assertIsNone(arrival["course"])
        self.assertEqual((arrival["originalDate"], arrival["date"]), ("2026-03-21", "2026-04-02"))
        self.assertEqual(self.save(arrival, topic="Moved lesson").status_code, 204)
        move.refresh_from_db()
        self.assertEqual((move.topic, move.updated_by), ("Moved lesson", self.staff))
        self.assertFalse(CourseNoticeOverride.objects.exists())
        move.delete()
        self.assertEqual(self.save(arrival).status_code, 409)
        self.assertEqual(self.events(), [])

    @override_settings(REACT_PORTAL_ENABLED=True)
    def test_permissions_links_csrf_and_fallback(self):
        self.grant("add")
        self.assertEqual(self.client.get(self.url, self.interval).status_code, 403)
        self.assertEqual(self.client.get(reverse("staff-schedule-choices")).status_code, 200)
        links = self.client.get(reverse("session_info")).json()["navigation"]
        self.assertIn(reverse("staff_calendar"), [link["href"] for link in links])
        with override_settings(REACT_PORTAL_ENABLED=False):
            self.assertRedirects(self.client.get(reverse("staff_calendar")), reverse("admin:notices_coursenotice_add"),
                                 fetch_redirect_response=False)
        strict = Client(enforce_csrf_checks=True)
        strict.force_login(self.staff)
        self.assertEqual(strict.post(self.url, self.series, content_type="application/json").status_code, 403)
        csrf = strict.get(reverse("session_info")).json()["csrfToken"]
        pk = strict.post(self.url, self.series, content_type="application/json", HTTP_X_CSRFTOKEN=csrf).json()["seriesId"]
        update = reverse("staff-schedule-edit-occurrence", args=[pk, "2026-03-21"])
        self.assertEqual(self.client.put(update).status_code, 403)
        self.grant("change")
        self.assertEqual(strict.put(update, self.fields, content_type="application/json").status_code, 403)
        self.client.force_login(self.student)
        for url in (self.url, reverse("staff_calendar"), reverse("staff-schedule-choices"), reverse("staff-schedule-teachers")):
            self.assertEqual(self.client.get(url).status_code, 403)
        self.assertEqual(self.client.put(update).status_code, 403)

    def test_invalid_series_fields_range_and_scoped_teacher(self):
        self.grant("add", "view")
        other = Teacher.objects.create(name="Other", user=User.objects.create_user("other"))
        choices = self.client.get(reverse("staff-schedule-teachers"), {"olympiad": self.subject.pk}).json()["results"]
        self.assertEqual([row["id"] for row in choices], [self.teacher.pk])
        for fields in ({"starts_at": "11:00"}, {"course": None}, {"teacher": other.pk}, {"start_date_jalali": "bad"},
                       {"repeat_weekly": True}, {"repeat_weekly": True, "repeat_until_jalali": "1404/12/29"},
                       {"repeat_until_jalali": "1405/01/08"}, {"number_of_period": 0}, {"created_by": self.staff.pk}):
            with self.subTest(fields=fields):
                self.assertEqual(self.create(**fields).status_code, 400)
        self.assertFalse(CourseNotice.objects.exists())
        self.assertEqual(self.client.get(self.url, {"from": "2026-01-01", "to": "2026-04-01"}).status_code, 400)

    def transition(self, row, action, **fields):
        url = reverse("staff-schedule-edit-occurrence", args=[row["seriesId"], row["originalDate"]])
        return self.client.post(url, {"action": action, "version": row["version"], **fields},
                                content_type="application/json")

    def student_events(self, interval=None):
        student = Client()
        student.force_login(self.student)
        return student.get(reverse("calendar_api"), interval or self.interval).json()["events"]

    def test_move_again_and_restore_to_original_series_details(self):
        self.grant("add", "change")
        self.create(repeat_weekly=True, repeat_until_jalali="۱۴۰۵/۰۱/۱۵")
        first, middle, last = self.events()
        self.assertEqual(self.save(middle, topic="Revision", starts_at="08:30").status_code, 204)
        middle = self.events()[1]
        response = self.transition(middle, "move", new_date_jalali="۱۴۰۵/۰۱/۲۰")
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()["date"], "2026-04-09")
        self.assertEqual(self.transition(middle, "move", new_date_jalali="۱۴۰۵/۰۱/۲۰").status_code, 409)
        self.assertEqual([r["date"] for r in self.student_events()], [first["date"], last["date"]])
        marked = self.client.get(self.url, self.interval | {"include_cancelled": "1"}).json()["events"]
        self.assertEqual([r["date"] for r in marked], [first["date"], last["date"]])
        later = {"from": "2026-04-09", "to": "2026-04-10"}
        arrival, = self.student_events(later)
        self.assertEqual((arrival["originalDate"], arrival["topic"], arrival["start"]),
                         (middle["date"], "Revision", "08:30:00"))
        moved, = self.client.get(self.url, later).json()["events"]
        self.assertEqual(self.transition(moved, "move", new_date_jalali="۱۴۰۵/۰۱/۱۳").status_code, 200)
        self.assertEqual(self.student_events(later), [])
        self.assertEqual(CourseNoticeMove.objects.count(), 1)
        self.assertEqual(CourseNoticeMove.objects.get().created_by, self.staff)
        self.assertEqual(CourseNoticeException.objects.get().created_by, self.staff)
        moved_again = self.events()[1]
        self.assertEqual(self.transition(moved_again, "restore").status_code, 200)
        self.assertEqual(self.transition(moved_again, "restore").status_code, 409)
        restored = self.student_events()[1]
        self.assertEqual((restored["date"], restored["start"], restored["topic"], restored["moved"]),
                         (middle["date"], "09:00:00", "Algebra", False))
        self.assertFalse(CourseNoticeMove.objects.exists())
        self.assertFalse(CourseNoticeOverride.objects.exists())
        self.assertFalse(CourseNoticeException.objects.exists())
        self.assertEqual(LogEntry.objects.filter(user=self.staff, action_flag=CHANGE).count(), 4)

    def test_cancel_natural_and_moved_classes_and_restore_from_staff_calendar(self):
        self.grant("add", "change")
        self.create()
        original, = self.events()
        for moved in (False, True):
            with self.subTest(moved=moved):
                current, = self.events()
                if moved:
                    self.assertEqual(self.transition(current, "move", new_date_jalali="۱۴۰۵/۰۱/۰۲").status_code, 200)
                    current, = self.events()
                self.assertEqual(self.transition(current, "cancel").status_code, 200)
                self.assertEqual(self.transition(current, "cancel").status_code, 409)
                self.assertEqual(self.events(), [])
                self.assertEqual(self.student_events(self.interval | {"include_cancelled": "1"}), [])
                cancelled, = self.client.get(self.url, self.interval | {"include_cancelled": "1"}).json()["events"]
                self.assertTrue(cancelled["cancelled"])
                self.assertEqual(cancelled["date"], original["date"])
                self.assertEqual(self.save(cancelled).status_code, 409)
                self.assertEqual(self.transition(cancelled, "restore").status_code, 200)
                self.assertEqual(self.transition(original, "cancel").status_code, 409)
                self.assertEqual(self.student_events()[0]["date"], original["date"])

    def test_move_validation_and_neighbouring_occurrences(self):
        self.grant("add", "change")
        self.create(repeat_weekly=True, repeat_until_jalali="۱۴۰۵/۰۱/۱۵")
        first, middle, last = self.events()
        self.assertEqual(self.transition(first, "restore").status_code, 409)
        missing = dict(first, originalDate="2026-03-22")
        self.assertEqual(self.transition(missing, "cancel").status_code, 409)
        for payload in ({}, {"new_date_jalali": "invalid"}, {"new_date_jalali": "1405/01/08"},
                        {"new_date_jalali": "1405/01/01"}, {"new_date_jalali": "1405/01/04", "extra": 1}):
            self.assertEqual(self.transition(first, "move", **payload).status_code, 400)
        self.assertEqual(self.transition(first, "move", new_date_jalali="۱۴۰۵/۰۱/۰۳").status_code, 200)
        self.assertEqual(self.transition(middle, "move", new_date_jalali="۱۴۰۵/۰۱/۰۳").status_code, 400)
        self.assertEqual(self.transition(middle, "cancel", new_date_jalali="۱۴۰۵/۰۱/۰۳").status_code, 400)
        self.assertEqual(self.transition(middle, "cancel").status_code, 200)
        self.assertEqual([r["originalDate"] for r in self.student_events()], [first["date"], last["date"]])
        self.assertEqual(CourseNoticeMove.objects.count(), 1)

    def test_actions_require_change_permission_and_csrf(self):
        self.grant("add", "view")
        self.create()
        first, = self.events()
        for command in ("move", "cancel", "restore"):
            self.assertEqual(self.transition(first, command).status_code, 403)
        self.grant("change")
        strict = Client(enforce_csrf_checks=True)
        strict.force_login(self.staff)
        url = reverse("staff-schedule-edit-occurrence", args=[first["seriesId"], first["date"]])
        self.assertEqual(strict.post(url, {"action": "cancel", "version": first["version"]},
                                     content_type="application/json").status_code, 403)
        self.assertEqual(len(self.events()), 1)

    def test_move_rolls_back_if_history_cannot_be_saved(self):
        self.grant("add", "change")
        self.create()
        original, = self.events()
        self.assertEqual(self.save(original, topic="Exam review").status_code, 204)
        edited, = self.events()
        with patch.object(LogEntry.objects, "log_actions", side_effect=RuntimeError("audit unavailable")):
            with self.assertRaisesMessage(RuntimeError, "audit unavailable"):
                self.transition(edited, "move", new_date_jalali="۱۴۰۵/۰۱/۰۲")
        self.assertEqual(self.events(), [edited])
        self.assertFalse(CourseNoticeMove.objects.exists())
        self.assertFalse(CourseNoticeException.objects.exists())

    def series_details(self, pk):
        url = reverse("staff-schedule-detail", args=[pk])
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200, response.content)
        data = response.json()
        self.assertEqual(data.pop("teacher_name"), self.teacher.name)
        return url, data

    def test_following_uses_original_dates_and_preserves_adjustments(self):
        self.grant("add", "change")
        pk = self.create(repeat_weekly=True, repeat_until_jalali="۱۴۰۵/۰۱/۲۹").json()["seriesId"]
        series = CourseNotice.objects.get(pk=pk)
        # One arrival on each side of the split comes from the opposite side.
        for source, dest in [("2026-03-21", "2026-04-02"), ("2026-03-28", "2026-03-24")]:
            CourseNoticeMove.objects.create(series=series, original_date=source, new_date=dest, topic="Algebra")
            CourseNoticeException.objects.create(series=series, date=source)
        CourseNoticeException.objects.create(series=series, date="2026-04-04")
        CourseNoticeOverride.objects.create(series=series, date="2026-04-11", topic="Exam", starts_at="09:00")
        _, data = self.series_details(pk)
        split_url = reverse("staff-schedule-following", args=[pk])
        data.update(original_date="2026-03-28", start_date_jalali="1405/01/08", topic="Geometry", starts_at="08:30")
        response = self.client.post(split_url, data, content_type="application/json")
        self.assertEqual(response.status_code, 200, response.content)
        new_pk = response.json()["seriesId"]
        self.assertNotEqual(new_pk, pk)
        self.assertEqual(self.client.post(split_url, data, content_type="application/json").status_code, 409)
        self.assertEqual(CourseNotice.objects.count(), 2)
        series.refresh_from_db()
        tail = CourseNotice.objects.get(pk=new_pk)
        self.assertEqual((series.repeat_until.isoformat(), tail.start_date.isoformat(), tail.repeat_until.isoformat()),
                         ("2026-03-27", "2026-03-28", "2026-04-18"))
        self.assertEqual((series.updated_by, tail.created_by, tail.updated_by), (self.staff,) * 3)
        rows = self.student_events({"from": "2026-03-21", "to": "2026-04-20"})
        self.assertEqual([(r["date"], r["seriesId"], r["topic"], r["start"]) for r in rows], [
            ("2026-03-24", new_pk, "Geometry", "08:30:00"), ("2026-04-02", pk, "Algebra", "09:00:00"),
            ("2026-04-11", new_pk, "Exam", "08:30:00"), ("2026-04-18", new_pk, "Geometry", "08:30:00")])
        self.assertEqual(tail.exceptions.count(), 2)
        self.assertEqual(list(LogEntry.objects.order_by("pk").values_list("action_flag", flat=True)), [ADDITION, CHANGE, ADDITION])

    def test_first_occurrence_whole_series_and_legacy_open_end(self):
        self.grant("add", "change")
        pk = self.create().json()["seriesId"]
        CourseNotice.objects.filter(pk=pk).update(course=None, repeat_weekly=True)
        url, data = self.series_details(pk)
        self.assertIsNone(data["repeat_until_jalali"])
        # A first-date edit keeps the identity, even for an open-ended legacy series.
        response = self.client.post(url + "following/", data | {"original_date": "2026-03-21", "topic": "Spring"},
                                    content_type="application/json")
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()["seriesId"], pk)
        self.assertEqual(CourseNotice.objects.count(), 1)
        url, data = self.series_details(pk)
        data.update(course=self.course.pk, start_date_jalali="1405/01/02", repeat_until_jalali="1405/01/10")
        self.assertEqual(self.client.put(url, data, content_type="application/json").status_code, 200)
        self.assertEqual([r["date"] for r in self.student_events()], ["2026-03-22", "2026-03-29"])

    def test_conflicts_and_delete_scope_permissions_and_audit(self):
        self.grant("add", "change")
        pk = self.create(repeat_weekly=True, repeat_until_jalali="1405/01/15").json()["seriesId"]
        neighbour = self.create(topic="Other").json()["seriesId"]
        url, old = self.series_details(pk)
        CourseNoticeMove.objects.create(series_id=pk, original_date="2026-04-04", new_date="2026-04-06")
        CourseNoticeException.objects.create(series_id=pk, date="2026-04-04")
        CourseNoticeOverride.objects.create(series_id=pk, date="2026-03-21", topic="Review")
        self.assertEqual(self.client.put(url, old, content_type="application/json").status_code, 409)
        url, data = self.series_details(pk)
        response = self.client.put(url, data | {"repeat_until_jalali": "1405/01/09"}, content_type="application/json")
        self.assertEqual(response.status_code, 400, response.content)
        self.assertEqual(self.client.delete(url, {"version": data["version"]}, content_type="application/json").status_code, 403)
        self.staff.user_permissions.clear()
        self.grant("view", "delete")
        self.assertEqual(self.client.post(url + "following/", data, content_type="application/json").status_code, 403)
        self.assertEqual(self.client.put(url, data, content_type="application/json").status_code, 403)
        self.assertEqual(self.client.delete(url, {"version": old["version"]}, content_type="application/json").status_code, 409)
        self.assertEqual(self.client.delete(url, {}, content_type="application/json").status_code, 400)
        strict = Client(enforce_csrf_checks=True)
        strict.force_login(self.staff)
        self.assertEqual(strict.delete(url, {"version": data["version"]}, content_type="application/json").status_code, 403)
        response = self.client.delete(url, {"version": data["version"]}, content_type="application/json")
        self.assertEqual(response.status_code, 204, response.content)
        self.assertEqual(self.client.delete(url, {"version": data["version"]}, content_type="application/json").status_code, 404)
        for model in (CourseNoticeMove, CourseNoticeOverride, CourseNoticeException):
            self.assertFalse(model.objects.filter(series_id=pk).exists())
        self.assertEqual([r["seriesId"] for r in self.student_events()], [neighbour])
        self.assertTrue(LogEntry.objects.filter(user=self.staff, object_id=str(pk), action_flag=DELETION).exists())

    def test_split_rejects_invalid_cut_and_rolls_back_late_failure(self):
        self.grant("add", "change")
        pk = self.create(repeat_weekly=True, repeat_until_jalali="1405/01/15").json()["seriesId"]
        CourseNoticeOverride.objects.create(series_id=pk, date="2026-03-28", topic="Exam")
        url, data = self.series_details(pk)
        data.update(original_date="2026-03-28", start_date_jalali="1405/01/08")
        for change, code in [({"original_date": "2026-03-29"}, 409), ({"start_date_jalali": "1405/01/09"}, 400)]:
            self.assertEqual(self.client.post(url + "following/", data | change, content_type="application/json").status_code, code)
        with patch.object(LogEntry.objects, "log_actions", side_effect=RuntimeError("audit failure")):
            with self.assertRaisesMessage(RuntimeError, "audit failure"):
                self.client.post(url + "following/", data, content_type="application/json")
        self.assertEqual(CourseNotice.objects.count(), 1)
        self.assertEqual(CourseNoticeOverride.objects.get().series_id, pk)
        self.assertEqual(self.series_details(pk)[1]["version"], data["version"])
