import assert from "node:assert/strict";

const calendar = "/notice/calendar/?view=week&date=2026-03-24";
const staffCalendar = "/staff/calendar/?date=2026-03-24";
const pages = [
  // Flag, role, bookmark, expected record, React marker, classic redirect (if any).
  ["STUDENT_CALENDAR", "student", calendar, "Rehearsal class", "#calendar-window"],
  ["STUDENT_NOTICES", "student", "/notice/list/?page=2", "Notice row 0", '[data-screen="notices"]'],
  ["TEACHER_NOTICES", "teacher", "/notice/teacher_list/?page=2", "TeacherNotice row 0", '[data-screen="teacher-notices"]'],
  ["COURSE_MATERIALS", "student", "/academic/sessions/", "Rehearsal worksheet", '[data-screen="materials"]'],
  ["STAFF_COURSES", "staff", "/staff/courses/", "Rehearsal course", "#staff-catalog", "/admin/academics/course/"],
  ["STAFF_OLYMPIADS", "staff", "/staff/olympiads/", "Rehearsal olympiad", "#staff-catalog", "/admin/academics/olympiad/"],
  ["STAFF_SESSIONS", "staff", "/staff/sessions/", "Rehearsal session", "#staff-materials", "/admin/academics/session/"],
  ["STAFF_IMPORTANT_FILES", "staff", "/staff/important-files/", "Rehearsal worksheet", "#staff-materials", "/admin/academics/importantfile/"],
  ["STAFF_PROFILES", "staff", "/staff/profiles/", "rehearsal-student", "#staff-records", "/admin/accounts/profile/"],
  ["STAFF_TEACHERS", "staff", "/staff/teachers/", "Rehearsal instructor", "#staff-records", "/admin/accounts/teacher/"],
  ["STAFF_STUDENT_NOTICES", "staff", "/staff/notices/", "Notice row 20", "#staff-publishing", "/admin/notices/notice/"],
  ["STAFF_TEACHER_NOTICES", "staff", "/staff/teacher/notices/", "TeacherNotice row 20", "#staff-publishing", "/admin/notices/teachernotice/"],
  ["STAFF_CALENDAR", "staff", staffCalendar, "Rehearsal class", "#staff-schedule", "/admin/notices/coursenotice/calendar/?week=2026-03-21"],
];

export const flags = ["LOGIN", "WORKSPACE", ...pages.map(([flag]) => flag)];

async function open(page, path, destination = path) {
  const response = await page.goto(path);
  assert.equal(response.status(), 200, path);
  const url = new URL(page.url());
  assert.equal(url.pathname + url.search, destination, path);
}

async function signIn(page, role, password, bookmark, react) {
  await page.goto(bookmark);
  const login = new URL(page.url());
  assert.equal(login.pathname, "/account/login/");
  assert.equal(login.searchParams.get("next"), bookmark);
  assert.equal(await page.locator('[data-portal-page="login"]').count(), Number(react));
  await page.getByLabel("نام کاربری").fill("rehearsal-" + role);
  await page.getByLabel("رمز عبور").fill(password);
  await page.getByLabel("رمز عبور").press("Enter");
  await page.waitForURL(new URL(bookmark, login.origin).href);
}

export async function createSessions(browser, origin, width, password) {
  const tabs = {};
  const failures = [];
  for (const role of ["guest", "student", "teacher", "dual", "staff"]) {
    const context = await browser.newContext({ baseURL: origin, viewport: { width, height: 840 } });
    await context.route("**/*", route => new URL(route.request().url()).origin === origin
      ? route.continue() : route.abort());
    const page = await context.newPage();
    page.setDefaultTimeout(10_000);
    page.on("pageerror", error => failures.push(error.message));
    page.on("response", response => {
      const path = new URL(response.url()).pathname;
      if (response.status() >= 500 || (path.startsWith("/static/") && response.status() >= 400)) {
        failures.push(response.status() + " " + path);
      }
    });
    tabs[role] = page;
    if (role !== "guest") {
      const bookmark = { student: calendar, dual: calendar, teacher: "/notice/teacher_list/", staff: staffCalendar }[role];
      await signIn(page, role, password, bookmark, true);
    }
  }
  return { tabs, failures, width };
}

async function checkStaffCalendarViews(page) {
  const course = page.locator('.schedule-filters input[name="course"]');
  const olympiad = page.locator('.schedule-filters input[name="olympiad"]');
  const courseSearch = page.locator("#filter-course");
  await courseSearch.click();
  await courseSearch.fill("Rehearsal");
  await page.getByRole("option", { name: /Rehearsal course/ }).waitFor();
  await courseSearch.press("ArrowDown");
  await courseSearch.press("Enter");
  await page.waitForURL(url => url.searchParams.has("course"));
  const courseId = new URL(page.url()).searchParams.get("course");
  await page.locator("#filter-olympiad").fill("Rehearsal");
  await page.getByRole("option", { name: "Rehearsal olympiad" }).click();
  await page.waitForURL(url => url.searchParams.has("olympiad"));
  const subjectId = new URL(page.url()).searchParams.get("olympiad");
  await page.getByRole("link", { name: "ماه", exact: true }).click();
  await page.locator(".month-cell").filter({ hasText: "Rehearsal course" }).first().click();
  await page.getByRole("button", { name: /Rehearsal class/ }).first().waitFor();
  assert.equal(await page.locator(".time-track").count(), 1);
  await page.getByRole("link", { name: "روز بعد" }).click();
  await page.locator(".time-track").waitFor();
  assert.equal(await course.inputValue(), courseId);
  assert.equal(await olympiad.inputValue(), subjectId);
  await page.getByRole("link", { name: "حذف فیلترها" }).click();
  await page.getByRole("link", { name: "هفته", exact: true }).click();
  await page.locator(".time-track").first().waitFor();
  assert.equal(await page.locator(".time-track").count(), 7);
  assert.equal(await course.inputValue(), "");
  assert.equal(await olympiad.inputValue(), "");
}

async function checkWorkspace(page, role, enabled, master) {
  const destinations = {
    dual: ["/notice/teacher_list/", "/notice/list/", "/notice/calendar/", "/academic/sessions/"],
    staff: ["/notice/list/", "/academic/sessions/",
      ...pages.filter(([, r]) => r === "staff").map(([, , path]) => path.split("?")[0]), "/admin/"],
  };
  if (!master) {
    await open(page, "/", role === "staff" ? "/notice/list/" : "/notice/teacher_list/");
    if (role === "staff") await page.getByText("Notice row 20", { exact: true }).waitFor();
    return;
  }
  await open(page, "/");
  assert.equal(await page.locator('[data-portal-page="workspace"]').count(), Number(enabled));
  const links = page.getByRole("navigation", { name: "بخش‌های سامانه" }).getByRole("link");
  await links.first().waitFor();
  assert.deepEqual((await links.evaluateAll(items => items.map(item => item.pathname))).sort(), destinations[role].sort());
  if (role === "staff") {
    await page.locator('nav a[href="/notice/list/"]').click();
    await page.getByText("Notice row 20", { exact: true }).waitFor();
    assert.equal(await page.getByText("Other recipient").count(), 0);
  }
}

export async function checkStage({ tabs, width, failures }, password, disabled, master) {
  const react = flag => master && !disabled.has(flag);
  for (const [flag, role, path, record, marker, classic] of pages) {
    try {
      const page = tabs[role];
      await open(page, path, (!react(flag) && classic) || path);
      assert.equal(await page.locator(marker).count(), Number(react(flag)));
      if (react(flag)) await page.locator("#root h1").waitFor();
      if (flag === "COURSE_MATERIALS") {
        await page.locator(react(flag) ? "summary" : ".course-header").filter({ hasText: "Rehearsal course" }).click();
        const staff = tabs.staff;
        await open(staff, path);
        await staff.locator(react(flag) ? "summary" : ".course-header").filter({ hasText: "Rehearsal course" }).click();
        await staff.getByText(record, { exact: false }).first().waitFor();
        await staff.getByText("Rehearsal session", { exact: false }).first().waitFor();
      }
      await page.getByText(record, { exact: false }).first().waitFor();
      if (flag === "STAFF_COURSES" && react(flag) && !disabled.size) {
        for (const [action, title, name] of [["افزودن کلاس", "افزودن کلاس", ""], ["ویرایش", "ویرایش کلاس", record]]) {
          await page.getByRole("button", { name: action, exact: true }).click();
          await page.getByRole("heading", { name: title }).waitFor();
          assert.equal(await page.getByLabel("نام", { exact: true }).inputValue(), name);
          await page.getByLabel("دوره", { exact: true }).waitFor();
          assert.equal(await page.getByLabel("کلاس رفع اشکال").count(), 0);
          assert.equal(await page.getByPlaceholder("بدون کلاس مرتبط").count(), 0);
          await page.getByRole("button", { name: "انصراف" }).click();
        }
      }
      if (react(flag) && (flag === "STUDENT_CALENDAR" || flag === "STAFF_CALENDAR")) {
        const lesson = page.getByRole("button", { name: /Rehearsal class/ }).first();
        await lesson.click();
        const details = page.getByRole("dialog");
        await details.getByText("Rehearsal instructor", { exact: false }).waitFor();
        await page.keyboard.press("Escape");
        await details.waitFor({ state: "detached" });
        assert.ok(await lesson.evaluate(button => button === document.activeElement), "class lost keyboard focus");
      }
      if (flag === "STAFF_PROFILES") {
        if (react(flag)) await page.getByRole("button", { name: "ورود از اکسل" }).click();
        else await page.locator('a[href$="/upload-excel/"]').click();
        await page.locator('input[type="file"][name="file"]').waitFor();
      }
      if (flag === "STAFF_CALENDAR") {
        if (master && !disabled.size) await checkStaffCalendarViews(page);
        if (react(flag)) await page.getByRole("button", { name: "رنگ کلاس‌ها" }).click();
        else await open(page, "/admin/notices/coursenoticecolor/");
        await page.getByText("#123456", { exact: true }).waitFor();
      }
    } catch (error) {
      throw new Error(flag + " at " + width + "px: " + error.message, { cause: error });
    }
  }
  for (const role of ["dual", "staff"]) await checkWorkspace(tabs[role], role, react("WORKSPACE"), master);

  // The guest signs in afresh, while the other four contexts keep their sessions across restarts.
  await signIn(tabs.guest, "student", password, calendar, react("LOGIN"));
  await tabs.guest.getByText("Rehearsal class").first().waitFor();
  await open(tabs.guest, "/", master ? "/" : "/notice/list/");
  await tabs.guest.getByRole("button", { name: /خروج/ }).click();
  await tabs.guest.waitForURL(url => url.pathname === "/account/login/");
  assert.equal((await (await tabs.guest.request.get("/api/v1/session/")).json()).authenticated, false);

  for (const [role, path] of [["student", "/staff/courses/"], ["teacher", "/notice/list/"],
                               ["student", "/notice/teacher_list/"], ["staff", "/admin/accounts/teacher/add/"]]) {
    assert.equal((await tabs[role].request.get(path, { maxRedirects: 0 })).status(), 403, role + " " + path);
  }
  const feed = await (await tabs.student.request.get("/api/v1/notices/")).json();
  assert.equal(feed.count, 21, "student audience changed");
  assert.deepEqual(failures, [], "browser or static asset errors");
}
