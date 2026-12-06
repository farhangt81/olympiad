from django.shortcuts import render
from django.views.generic.list import ListView
from .models import Notice, TeacherNotice, CourseNotice, CourseNoticeException, CourseNoticeOverride, CourseNoticeMove
from accounts.models import Profile, Teacher
from django.contrib.auth.mixins import LoginRequiredMixin
from django.db import models
from datetime import timedelta
from django.utils import timezone
from datetime import timedelta
from types import SimpleNamespace

# Create your views here.
class NoticeView(LoginRequiredMixin, ListView):
    model = Notice
    template_name = "notices/home.html"
    context_object_name = "notices"
    login_url = '/account/login/'
    ordering = ["-created_at"]

    def get_queryset(self):
        response = []
        for notice in Notice.objects.all():
            if notice.show_to_all:
                if notice not in response:
                    response.append(notice)
            elif notice.user_national_code == self.request.user.username:
                if notice not in response:
                    response.append(notice)
            else:
                for p in Profile.objects.filter(user=self.request.user).all():
                    if notice.olympiad and notice.course:
                        if notice.olympiad == p.olympiad and notice.course == p.course:
                            if notice not in response:
                                response.append(notice)
                    else:
                        if notice.olympiad == p.olympiad or notice.course == p.course:
                            if notice not in response:
                                response.append(notice)
        return response

class CourseTableView(LoginRequiredMixin, ListView):
    model = CourseNotice
    template_name = "notices/courses_table.html"
    context_object_name = "courses"
    login_url = "/account/login/"

    # ---------- helpers ----------
    def model_day_num_from_date(self, gdate):
        # Python weekday: Mon=0..Sun=6 -> model: Sat=1..Fri=7
        py = gdate.weekday()
        return {5: 1, 6: 2, 0: 3, 1: 4, 2: 5, 3: 6, 4: 7}[py]

    def start_of_week_saturday(self, gdate):
        dnum = self.model_day_num_from_date(gdate)  # 1..7
        return gdate - timedelta(days=(dnum - 1))

    def occurs_in_range(self, series: CourseNotice, range_start, range_end):
        """
        Return list of occurrence dates within [range_start, range_end)
        Weekly repeats supported.
        """
        out = []

        if not series.repeat_weekly:
            if range_start <= series.start_date < range_end:
                out.append(series.start_date)
            return out

        # recurring:
        if series.start_date >= range_end:
            return out
        if series.repeat_until and series.repeat_until < range_start:
            return out

        occ = series.start_date

        # fast-forward to first occ >= range_start
        if occ < range_start:
            delta_days = (range_start - occ).days
            weeks = (delta_days + 6) // 7
            occ = occ + timedelta(days=weeks * 7)

        while occ < range_end:
            if occ >= series.start_date and (not series.repeat_until or occ <= series.repeat_until):
                out.append(occ)
            occ += timedelta(days=7)

        return out

    def merge_effective_values(self, series, ov=None):
        """
        Effective values for an occurrence before move-snapshots:
        override overrides series.
        """
        return dict(
            topic=(ov.topic if (ov and getattr(ov, "topic", None)) else series.topic),
            starts_at=(ov.starts_at if (ov and ov.starts_at) else series.starts_at),
            ends_at=(ov.ends_at if (ov and ov.ends_at) else series.ends_at),
            teacher=(ov.teacher if (ov and getattr(ov, "teacher", None)) else series.teacher),
            number_of_period=(
                ov.number_of_period
                if (ov and getattr(ov, "number_of_period", None) is not None)
                else series.number_of_period
            ),
        )

    def apply_move_snapshot(self, base_vals: dict, mv: CourseNoticeMove | None):
        """
        If moved, apply snapshot fields from move (if provided) onto base values.
        """
        if not mv:
            return base_vals

        out = dict(base_vals)
        if mv.topic is not None and mv.topic != "":
            out["topic"] = mv.topic
        if mv.starts_at is not None:
            out["starts_at"] = mv.starts_at
        if mv.ends_at is not None:
            out["ends_at"] = mv.ends_at
        if mv.teacher is not None and mv.teacher != "":
            out["teacher"] = mv.teacher
        if mv.number_of_period is not None:
            out["number_of_period"] = mv.number_of_period
        return out

    def build_occurrence_obj(self, series, occ_date, effective_vals, *, is_moved=False, moved_from=None):
        """
        Object compatible with templates that previously expected CourseNotice.
        """
        return SimpleNamespace(
            id=series.id,
            pk=series.pk,
            series_id=series.id,
            occ_date=occ_date,
            course=series.course,
            olympiad=series.olympiad,
            repeat_weekly=series.repeat_weekly,
            repeat_until=series.repeat_until,
            start_date=series.start_date,

            topic=effective_vals["topic"],
            starts_at=effective_vals["starts_at"],
            ends_at=effective_vals["ends_at"],
            teacher=effective_vals["teacher"],
            number_of_period=effective_vals["number_of_period"],

            is_moved=is_moved,
            moved_from=moved_from,
        )

    # ---------- main ----------
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)

        # user courses/olympiads
        profiles = Profile.objects.filter(user=self.request.user).select_related("course", "olympiad")
        
        query = models.Q()

        for p in profiles:
            q = models.Q(course=p.course)
            if p.olympiad:
                q &= models.Q(olympiad=p.olympiad)
            else:
                q &= models.Q(olympiad__isnull=True)

            query |= q

        series_qs = CourseNotice.objects.filter(query).select_related("course", "olympiad")

        # change this query so it get correct coursenotice

        today = timezone.localdate()
        week_start = self.start_of_week_saturday(today)
        week_end = week_start + timedelta(days=7)
        week_days = [week_start + timedelta(days=i) for i in range(7)]

        # preload exceptions/overrides/moves for the week range
        series_ids = list(series_qs.values_list("id", flat=True))
        if series_ids:
            exc_set = set(
                CourseNoticeException.objects.filter(
                    series_id__in=series_ids,
                    date__gte=week_start,
                    date__lt=week_end,
                ).values_list("series_id", "date")
            )

            ov_map = {
                (o.series_id, o.date): o
                for o in CourseNoticeOverride.objects.filter(
                    series_id__in=series_ids,
                    date__gte=week_start,
                    date__lt=week_end,
                )
            }

            # moves affecting the visible week:
            # 1) original_date in week  (removes from that day)
            # 2) new_date in week       (adds to that day)
            moves = CourseNoticeMove.objects.filter(
                series_id__in=series_ids
            ).filter(
                models.Q(original_date__gte=week_start, original_date__lt=week_end)
                | models.Q(new_date__gte=week_start, new_date__lt=week_end)
            )

            move_by_original = {(m.series_id, m.original_date): m for m in moves}
            move_by_new = {(m.series_id, m.new_date): m for m in moves}
        else:
            exc_set = set()
            ov_map = {}
            move_by_original = {}
            move_by_new = {}

        # collect occurrences per day
        events_by_date = {d: [] for d in week_days}

        for series in series_qs:
            # normal occurrences inside week
            occs = self.occurs_in_range(series, week_start, week_end)
            for occ_date in occs:
                key = (series.id, occ_date)

                # If that occurrence was moved away from this original date -> skip here
                if key in move_by_original:
                    continue

                # deleted occurrence
                if key in exc_set:
                    continue

                ov = ov_map.get(key)
                base_vals = self.merge_effective_values(series, ov)
                obj = self.build_occurrence_obj(series, occ_date, base_vals)
                events_by_date[occ_date].append(obj)

            # moved-in occurrences (where new_date is inside week)
            for d in week_days:
                mv = move_by_new.get((series.id, d))
                if not mv:
                    continue

                # moved-to day could still be "deleted" on that new date if you want to support it:
                # (optional) if you consider exception on new date should hide it:
                if (series.id, d) in exc_set:
                    continue

                # base values should come from original occurrence's override if it existed
                ov = ov_map.get((series.id, mv.original_date))
                base_vals = self.merge_effective_values(series, ov)
                eff = self.apply_move_snapshot(base_vals, mv)

                obj = self.build_occurrence_obj(
                    series,
                    d,
                    eff,
                    is_moved=True,
                    moved_from=mv.original_date,
                )
                events_by_date[d].append(obj)

        # sort each day by starts_at (and then course/olympiad for stability)
        for d in week_days:
            events_by_date[d].sort(key=lambda o: (o.starts_at or timezone.datetime.min.time(), str(o.course), str(o.olympiad or "")))

        # build table rows (same style as your old code)
        n_row = 0
        for d in week_days:
            n_row = max(n_row, len(events_by_date[d]))
        if n_row <= 4:
            n_row = 4

        table = [["" for _ in range(7)] for _ in range(n_row)]
        for col, day in enumerate(week_days):
            for row, obj in enumerate(events_by_date[day]):
                table[row][col] = obj

        context["week"] = week_days
        context["table"] = table
        return context


PERSIAN_MONTHS = {
    1: "فروردین", 2: "اردیبهشت", 3: "خرداد", 4: "تیر",
    5: "مرداد", 6: "شهریور", 7: "مهر", 8: "آبان",
    9: "آذر", 10: "دی", 11: "بهمن", 12: "اسفند",
}

from datetime import time

def _minutes(t: time) -> int:
    return t.hour * 60 + t.minute

def layout_day_events(objs, day_start_min, day_end_min):
    """
    Google-Calendar-like layout:
    - assign each event a column index (col)
    - compute how many columns exist in its overlap group (cols)
    - return list of dicts with top/height/left/width in percentages
    """
    # clamp + prepare
    events = []
    for obj in objs:
        s = max(_minutes(obj.starts_at), day_start_min)
        e = min(_minutes(obj.ends_at), day_end_min)
        if e <= s:
            continue
        events.append({"obj": obj, "s": s, "e": e})

    # sort by start then longer first (like calendar)
    events.sort(key=lambda x: (x["s"], -(x["e"] - x["s"])))

    laid = []
    active = []  # list of events currently overlapping (with their assigned column)
    group = []   # events in current overlap cluster
    group_max_cols = 0

    def flush_group():
        nonlocal group, group_max_cols, laid
        if not group:
            return
        # set cols for all events in group
        for ev in group:
            ev["cols"] = group_max_cols
            laid.append(ev)
        group = []
        group_max_cols = 0

    for ev in events:
        # remove inactive from active list
        active = [a for a in active if a["e"] > ev["s"]]

        # if no active, previous overlap group ended => flush
        if not active:
            flush_group()

        # choose smallest free column index
        used_cols = {a["col"] for a in active}
        col = 0
        while col in used_cols:
            col += 1
        ev["col"] = col

        # add to active and group
        active.append(ev)
        group.append(ev)

        # update max columns in this group
        group_max_cols = max(group_max_cols, len({a["col"] for a in active}))

    # flush last group
    flush_group()

    return laid

import jdatetime
from urllib.parse import urlencode
from .models import CourseNoticeColor
from django.urls import reverse
from django.template.response import TemplateResponse
from django.contrib.auth.decorators import login_required

@login_required(login_url='/account/login/')
def calendar_view(request):
        start_hour = 8
        end_hour = 23
        day_start_min = start_hour * 60
        day_end_min = end_hour * 60
        total_minutes = day_end_min - day_start_min

        DAY_LABELS = {
            1: "شنبه", 2: "یکشنبه", 3: "دوشنبه", 4: "سه‌شنبه",
            5: "چهارشنبه", 6: "پنج‌شنبه", 7: "جمعه",
        }

        def model_day_num_from_date(gdate):
            py = gdate.weekday()
            return {5: 1, 6: 2, 0: 3, 1: 4, 2: 5, 3: 6, 4: 7}[py]

        def start_of_week_saturday(gdate):
            dnum = model_day_num_from_date(gdate)
            return gdate - timedelta(days=(dnum - 1))

        def shamsi_label_date(gdate):
            jdate = jdatetime.date.fromgregorian(date=gdate)
            month_fa = PERSIAN_MONTHS[jdate.month]
            return f"{jdate.day} {month_fa} {jdate.year}"

        def shamsi_title_date(gdate):
            jdate = jdatetime.date.fromgregorian(date=gdate)
            month_fa = PERSIAN_MONTHS[jdate.month]
            return f"{month_fa} {jdate.year}"

        def occurs_in_range(series, range_start, range_end):
            out = []
            if not series.repeat_weekly:
                if range_start <= series.start_date < range_end:
                    out.append(series.start_date)
                return out

            if series.start_date >= range_end:
                return out
            if series.repeat_until and series.repeat_until < range_start:
                return out

            occ = series.start_date
            if occ < range_start:
                delta_days = (range_start - occ).days
                weeks = (delta_days + 6) // 7
                occ = occ + timedelta(days=weeks * 7)

            while occ < range_end:
                if occ >= series.start_date and (not series.repeat_until or occ <= series.repeat_until):
                    out.append(occ)
                occ += timedelta(days=7)
            return out

        def build_occurrence(series, occ_date, ov):
            starts_at = ov.starts_at if (ov and ov.starts_at) else series.starts_at
            ends_at = ov.ends_at if (ov and ov.ends_at) else series.ends_at

            topic = (ov.topic if (ov and getattr(ov, "topic", None)) else series.topic)
            teacher = (ov.teacher if (ov and getattr(ov, "teacher", None)) else series.teacher)
            number_of_period = (
                ov.number_of_period
                if (ov and getattr(ov, "number_of_period", None) is not None)
                else series.number_of_period
            )

            return SimpleNamespace(
                id=series.id,
                pk=series.pk,
                series_id=series.id,
                occ_date=occ_date,
                course=series.course,
                olympiad=series.olympiad,
                repeat_weekly=series.repeat_weekly,
                repeat_until=series.repeat_until,
                start_date=series.start_date,
                starts_at=starts_at,
                ends_at=ends_at,
                topic=topic,
                teacher=teacher,
                number_of_period=number_of_period,
                has_override=bool(ov),
                is_moved=False,           # ✅ new
                original_date=None,       # ✅ new
                _series=series,
            )

        # ✅ new: build moved occurrence (uses CourseNoticeMove snapshot fields)
        def build_moved_occurrence(series, mv):
            starts_at = mv.starts_at or series.starts_at
            ends_at = mv.ends_at or series.ends_at
            topic = mv.topic or series.topic
            teacher = mv.teacher or series.teacher
            number_of_period = mv.number_of_period if mv.number_of_period is not None else series.number_of_period

            return SimpleNamespace(
                id=series.id,
                pk=series.pk,
                series_id=series.id,
                occ_date=mv.new_date,     # ✅ shown on the new date
                course=series.course,
                olympiad=series.olympiad,
                repeat_weekly=series.repeat_weekly,
                repeat_until=series.repeat_until,
                start_date=series.start_date,
                starts_at=starts_at,
                ends_at=ends_at,
                topic=topic,
                teacher=teacher,
                number_of_period=number_of_period,
                has_override=True,        # treat moved as “special”
                is_moved=True,            # ✅ new
                original_date=mv.original_date,
                _series=series,
            )
        
        # ---------------- Querystring (view + filters) ----------------
        view_mode = (request.GET.get("view") or "day").strip().lower()
        if view_mode not in ("week", "day", "month"):
            view_mode = "week"
        
        def build_url(params: dict):
            merged = {}
            merged.update(params)
            return "?" + urlencode(merged)
        
        # ---------------- Base queryset (profiles applied) ----------------

        profiles = Profile.objects.filter(user=request.user)

        query = models.Q()
        for course_id, olympiad_id in profiles.values_list("course_id", "olympiad_id"):
            query |= models.Q(course_id=course_id, olympiad_id=olympiad_id)

        if query:
            qs = CourseNotice.objects.filter(query).select_related("course", "olympiad")
        else:
            qs = CourseNotice.objects.none()
        
        colors = {(c.course, c.olympiad): c for c in CourseNoticeColor.objects.all()}

        today = timezone.localdate()
        today_gdate = today

        # ---------------- Common context (ALWAYS define urls) ----------------
        common = dict(
            add_url=reverse("admin:%s_%s_add" % (CourseNotice._meta.app_label, CourseNotice._meta.model_name)),
            change_url_name="admin:%s_%s_change" % (CourseNotice._meta.app_label, CourseNotice._meta.model_name),

            view_mode=view_mode,

            week_url=build_url({"view": "week"}),
            month_url=build_url({"view": "month"}),
            day_url=build_url({"view": "day", "date": today.strftime("%Y-%m-%d")}),
        )

        # ✅ Helper: fetch exceptions/overrides/moves for a visible range (bulk)
        def fetch_exceptions_overrides_moves(series_qs, range_start, range_end):
            series_ids = list(series_qs.values_list("id", flat=True))
            if not series_ids:
                return set(), {}, {}, []

            exc = set(
                CourseNoticeException.objects.filter(
                    series_id__in=series_ids,
                    date__gte=range_start,
                    date__lt=range_end,
                ).values_list("series_id", "date")
            )

            ovs = {
                (o.series_id, o.date): o
                for o in CourseNoticeOverride.objects.filter(
                    series_id__in=series_ids,
                    date__gte=range_start,
                    date__lt=range_end,
                )
            }

            # moves: we must consider both original_date and new_date possibly in range
            moves = list(
                CourseNoticeMove.objects.filter(series_id__in=series_ids).filter(
                    models.Q(original_date__gte=range_start, original_date__lt=range_end) |
                    models.Q(new_date__gte=range_start, new_date__lt=range_end)
                )
            )
            move_by_original = {(m.series_id, m.original_date): m for m in moves}
            moved_into_range = [m for m in moves if range_start <= m.new_date < range_end]

            return exc, ovs, move_by_original, moved_into_range
        
        # ======================= MONTH VIEW =======================
        if view_mode == "month":
            jy = request.GET.get("jy")
            jm = request.GET.get("jm")

            if jy and jm:
                try:
                    jy = int(jy)
                    jm = int(jm)
                except Exception:
                    j_today = jdatetime.date.fromgregorian(date=today)
                    jy, jm = j_today.year, j_today.month
            else:
                j_today = jdatetime.date.fromgregorian(date=today)
                jy, jm = j_today.year, j_today.month

            j_month_start = jdatetime.date(jy, jm, 1)
            if jm == 12:
                j_month_end = jdatetime.date(jy + 1, 1, 1) - timedelta(days=1)
            else:
                j_month_end = jdatetime.date(jy, jm + 1, 1) - timedelta(days=1)

            month_start = j_month_start.togregorian()
            month_end = j_month_end.togregorian()

            grid_start = start_of_week_saturday(month_start)
            grid_end = start_of_week_saturday(month_end) + timedelta(days=7)

            qs_month = qs.filter(
                models.Q(repeat_weekly=False, start_date__gte=grid_start, start_date__lt=grid_end)
                |
                models.Q(repeat_weekly=True, repeat_until__isnull=True, start_date__lt=grid_end)
                |
                models.Q(repeat_weekly=True, repeat_until__gte=grid_start)
            ).order_by("start_date", "starts_at")

            exceptions, overrides, move_by_original, moved_into_range = fetch_exceptions_overrides_moves(qs_month, grid_start, grid_end)

            grid_days = []
            d = grid_start
            while d < grid_end:
                grid_days.append(d)
                d += timedelta(days=1)

            events_by_date = {d: [] for d in grid_days}

            # map series for moved building
            series_by_id = {s.id: s for s in qs_month}

            # normal occurrences (skip moved originals)
            for series in qs_month:
                for occ in occurs_in_range(series, grid_start, grid_end):
                    key = (series.id, occ)

                    # ✅ if moved, skip original date
                    if key in move_by_original:
                        continue

                    if key in exceptions:
                        continue

                    ov = overrides.get(key)
                    occ_obj = build_occurrence(series, occ, ov)
                    events_by_date[occ].append(occ_obj)

            # ✅ add moved occurrences on their new_date
            for mv in moved_into_range:
                series = series_by_id.get(mv.series_id)
                if not series:
                    continue
                if mv.new_date in events_by_date:
                    events_by_date[mv.new_date].append(build_moved_occurrence(series, mv))

            weeks = []
            for w in range(0, len(grid_days), 7):
                row = []
                for d in grid_days[w:w+7]:
                    j = jdatetime.date.fromgregorian(date=d)
                    objs = []
                    for o in sorted(events_by_date[d], key=lambda o: (o.starts_at, o.ends_at)):
                        c = colors.get((o.course, o.olympiad)) or colors.get((o.course, None))
                        objs.append({
                            "obj": o,
                            "bg": c.bg_color if c else "var(--darkened-bg)",
                        })
                    row.append({
                        "date": d,
                        "is_current_month": (j.month == jm),
                        "is_today": (d == today),
                        "day_num": model_day_num_from_date(d),
                        "day_name": DAY_LABELS[model_day_num_from_date(d)],
                        "date_label_shamsi": shamsi_label_date(d),
                        "day_of_month": j.day,
                        "events": objs[:6],
                        "more_count": max(0, len(objs) - 6),
                    })
                weeks.append(row)

            if jm == 1:
                prev_jy, prev_jm = jy - 1, 12
            else:
                prev_jy, prev_jm = jy, jm - 1

            if jm == 12:
                next_jy, next_jm = jy + 1, 1
            else:
                next_jy, next_jm = jy, jm + 1

            j_today = jdatetime.date.fromgregorian(date=today)
            this_jy, this_jm = j_today.year, j_today.month
            month_start_day = jdatetime.date(jy, jm, 1).togregorian()

            ctx = dict(
                common,
                title="تقویم ماهانه",
                weeks=weeks,
                view_mode="month",
                month_title_shamsi=shamsi_title_date(month_start),

                prev_month_url=build_url({"view": "month", "jy": prev_jy, "jm": prev_jm}),
                this_month_url=build_url({"view": "month", "jy": this_jy, "jm": this_jm}),
                next_month_url=build_url({"view": "month", "jy": next_jy, "jm": next_jm}),
                clear_filters_url=build_url({"view": "month", "jy": jy, "jm": jm}),

                week_url=build_url({"view": "week", "week": month_start_day.strftime("%Y-%m-%d")}),
                day_url=build_url({"view": "day", "date": month_start_day.strftime("%Y-%m-%d")}),
                month_url=build_url({"view": "month", "jy": jy, "jm": jm}),

                jy=jy,
                jm=jm,
            )
            return TemplateResponse(request, "notices/student_calendar.html", ctx)
        
        # ======================= WEEK / DAY VIEW =======================
        date_param = (request.GET.get("date") or "").strip()
        week_param = (request.GET.get("week") or "").strip()

        if view_mode == "day":
            if date_param:
                try:
                    ref_date = timezone.datetime.strptime(date_param, "%Y-%m-%d").date()
                except Exception:
                    ref_date = today
            else:
                ref_date = today
        else:
            if week_param:
                try:
                    ref_date = timezone.datetime.strptime(week_param, "%Y-%m-%d").date()
                except Exception:
                    ref_date = today
            else:
                ref_date = today

        week_start = start_of_week_saturday(ref_date)
        week_end = week_start + timedelta(days=7)
        week_end_display = week_start + timedelta(days=6)

        prev_week_date = week_start - timedelta(days=7)
        next_week_date = week_start + timedelta(days=7)

        qs_week = qs.filter(
            models.Q(repeat_weekly=False, start_date__gte=week_start, start_date__lt=week_end)
            |
            models.Q(repeat_weekly=True, repeat_until__isnull=True, start_date__lt=week_end)
            |
            models.Q(repeat_weekly=True, repeat_until__gte=week_start)
        ).order_by("start_date", "starts_at")

        exceptions, overrides, move_by_original, moved_into_range = fetch_exceptions_overrides_moves(qs_week, week_start, week_end)
        series_by_id = {s.id: s for s in qs_week}

        week_days = []
        for i in range(7):
            d = week_start + timedelta(days=i)
            day_num = model_day_num_from_date(d)
            week_days.append({
                "date": d,
                "day_num": day_num,
                "day_name": DAY_LABELS[day_num],
                "date_label_shamsi": shamsi_label_date(d),
            })

        events_by_date = {wd["date"]: [] for wd in week_days}

        # normal occurrences (skip moved originals)
        for series in qs_week:
            for occ in occurs_in_range(series, week_start, week_end):
                key = (series.id, occ)

                if key in move_by_original:
                    continue

                if key in exceptions:
                    continue

                ov = overrides.get(key)
                events_by_date[occ].append(build_occurrence(series, occ, ov))

        # add moved occurrences
        for mv in moved_into_range:
            series = series_by_id.get(mv.series_id)
            if not series:
                continue
            if mv.new_date in events_by_date:
                events_by_date[mv.new_date].append(build_moved_occurrence(series, mv))

        week = []
        for wd in week_days:
            d = wd["date"]
            day_objs = sorted(events_by_date[d], key=lambda o: (o.starts_at, o.ends_at))
            laid = layout_day_events(day_objs, day_start_min, day_end_min)

            events = []
            for ev in laid:
                s, e = ev["s"], ev["e"]
                top_pct = ((s - day_start_min) / total_minutes) * 100.0
                height_pct = ((e - s) / total_minutes) * 100.0

                cols = max(ev["cols"], 1)
                col = ev["col"]
                width_pct = 100.0 / cols
                left_pct = col * width_pct

                obj = ev["obj"]
                c = colors.get((obj.course, obj.olympiad)) or colors.get((obj.course, None))

                events.append({
                    "bg": c.bg_color if c else "var(--darkened-bg)",
                    "obj": obj,
                    "top_pct": top_pct,
                    "height_pct": height_pct,
                    "left_pct": left_pct,
                    "width_pct": width_pct,
                    "label_time": f"{obj.starts_at.strftime('%H:%M')} - {obj.ends_at.strftime('%H:%M')}",
                })

            week.append({
                "date": d,
                "day_num": wd["day_num"],
                "day_name": wd["day_name"],
                "date_label_shamsi": wd["date_label_shamsi"],
                "events": events,
            })

        hours = list(range(start_hour, end_hour + 1))

        selected_date = ref_date
        selected_day_num = model_day_num_from_date(selected_date)

        if view_mode == "day":
            week = [w for w in week if w["date"] == selected_date]

            prev_date = selected_date - timedelta(days=1)
            next_date = selected_date + timedelta(days=1)

            prev_day_url = build_url({"view": "day", "date": prev_date.strftime("%Y-%m-%d")})
            today_url = build_url({"view": "day", "date": today.strftime("%Y-%m-%d")})
            next_day_url = build_url({"view": "day", "date": next_date.strftime("%Y-%m-%d")})
            clear_filters_url = build_url({"view": "day", "date": selected_date.strftime("%Y-%m-%d")})

            day_url = build_url({"view": "day", "date": selected_date.strftime("%Y-%m-%d")})
        else:
            prev_day_url = None
            today_url = None
            next_day_url = None
            clear_filters_url = build_url({"view": "week", "week": week_start.strftime("%Y-%m-%d")})
            day_url = build_url({"view": "day", "date": today.strftime("%Y-%m-%d")})

        now = timezone.localtime()
        now_min = now.hour * 60 + now.minute
        in_time_range = day_start_min <= now_min <= day_end_min

        is_today_in_day_view = (view_mode == "day" and selected_date == today)
        show_now_line = in_time_range and (view_mode == "week" or is_today_in_day_view)
        now_top_pct = ((now_min - day_start_min) / total_minutes) * 100.0 if show_now_line else None

        week_start_j = jdatetime.GregorianToJalali(week_start.year, week_start.month, week_start.day)
        jy = week_start_j.jyear
        jm = week_start_j.jmonth

        ctx = dict(
            common,
            title="تقویم هفتگی" if view_mode == "week" else "تقویم روزانه",
            week=week,
            hours=hours,

            today_gdate=today_gdate,
            days=[(i, DAY_LABELS[i]) for i in range(1, 8)],

            day_url=build_url({"view": "day", "date": week_start.strftime("%Y-%m-%d")}),
            week_url=build_url({"view": "week", "week": week_start.strftime("%Y-%m-%d")}),
            month_url=build_url({"view": "month", "jy": jy, "jm": jm}),

            prev_day_url=prev_day_url,
            today_url=today_url,
            next_day_url=next_day_url,
            clear_filters_url=clear_filters_url,

            selected_date_iso=selected_date.strftime("%Y-%m-%d"),
            selected_day_num=selected_day_num,

            week_start_iso=week_start.strftime("%Y-%m-%d"),

            show_now_line=show_now_line,
            now_top_pct=now_top_pct,
            now_time_label=now.strftime("%H:%M"),

            prev_week_url=build_url({"view": "week", "week": prev_week_date.strftime("%Y-%m-%d")}),
            next_week_url=build_url({"view": "week", "week": next_week_date.strftime("%Y-%m-%d")}),
            this_week_url=build_url({"view": "week"}),
            week_range_label=(f"{shamsi_label_date(week_start)} تا {shamsi_label_date(week_end_display)}"),
        )

        return TemplateResponse(request, "notices/student_calendar.html", ctx)


class TeacherNoticeView(LoginRequiredMixin, ListView):
    model = TeacherNotice
    template_name = "notices/home.html"
    context_object_name = "notices"
    login_url = '/account/login/'
    ordering = ["-created_at"]

    def get_queryset(self):
        response = []
        for notice in TeacherNotice.objects.all():
            if notice.show_to_all:
                if notice not in response:
                    response.append(notice)
            elif notice.user_mobile_number == self.request.user.username:
                if notice not in response:
                    response.append(notice)
            else:
                if notice.olympiad and notice.olympiad == Teacher.objects.filter(user=self.request.user).first().olympiad:
                    if notice not in response:
                        response.append(notice)
        return response
