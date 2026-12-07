import assert from "node:assert/strict";
import { execFileSync, spawn } from "node:child_process";
import { randomBytes } from "node:crypto";
import { mkdtemp, readFile, rm } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { createInterface } from "node:readline/promises";
import { fileURLToPath } from "node:url";
import { parseArgs } from "node:util";
import { chromium } from "playwright";
import { checkStage, createSessions, flags } from "./journeys.mjs";

const { values } = parseArgs({ options: { staging: { type: "string" } } });
const here = fileURLToPath(new URL(".", import.meta.url));
const python = process.env.PYTHON || "python3";
const password = values.staging ? process.env.REHEARSAL_PASSWORD : randomBytes(24).toString("hex");
const prefix = "DJANGO_REACT_";
const env = { ...process.env, DJANGO_SECRET_KEY: randomBytes(40).toString("hex"), REHEARSAL_PASSWORD: password };
const states = [
  ["React baseline", [], true],
  ...flags.map(flag => ["Roll back " + flag, [flag], true]),
  ["All individual switches off", flags, true],
  ["Whole portal off", [], false],
  ["Restore all React workflows", [], true],
];

async function startServer(directory, port, settings) {
  const child = spawn(python, [join(here, "local.py"), "serve", directory, String(port)], {
    env: { ...env, ...settings }, stdio: ["pipe", "pipe", "inherit"],
  });
  const done = new Promise((resolve, reject) => {
    child.once("error", reject);
    child.once("close", resolve);
  });
  const lines = createInterface({ input: child.stdout });
  const timer = setTimeout(() => child.kill(), 30_000);
  try {
    const ready = lines[Symbol.asyncIterator]().next();
    const line = await Promise.race([ready, done.then(code => { throw Error("Server exited: " + code); })]);
    assert.match(line.value || "", /^\d+$/, "Django did not announce its listening port");
    return { port: Number(line.value), stop: async () => { child.stdin.end(); await done; } };
  } catch (error) {
    child.kill();
    await done;
    throw error;
  } finally {
    clearTimeout(timer);
    lines.close();
  }
}

async function editLocalCourse(page) {
  const api = "/api/v1/staff/courses/?search=Rehearsal%20course";
  const { results: [course] } = await (await page.request.get(api)).json();
  await page.goto("/staff/courses/");
  await page.getByRole("link", { name: "Rehearsal course", exact: true }).click();
  await page.locator('[name="semester"]').fill("1406");
  await page.locator('[name="_save"]').click();
  await page.waitForURL(url => url.pathname === "/admin/academics/course/");
  return "/api/v1/staff/courses/" + course.id + "/";
}

async function run() {
  let directory, prompt, browser, origin, sessions, editedCourse;
  let port = 0;
  // Fail visibly if a newly documented switch has no journey.
  const example = await readFile(new URL("../../.env.example", import.meta.url), "utf8");
  const documented = [...example.matchAll(/^DJANGO_REACT_(\w+)=/gm)].map(match => match[1]).filter(x => x !== "PORTAL");
  assert.deepEqual([...flags].sort(), documented.sort(), "workflow coverage differs from .env.example");
  try {
    if (values.staging !== undefined) {
      const url = new URL(values.staging);
      assert.ok(url.protocol === "https:" && url.href === url.origin + "/", "--staging requires an HTTPS origin");
      assert.ok(password && process.stdin.isTTY, "Hosted rehearsal needs REHEARSAL_PASSWORD and an interactive terminal");
      origin = url.origin;
      prompt = createInterface({ input: process.stdin, output: process.stdout });
    } else {
      directory = await mkdtemp(join(tmpdir(), "olympiad-rehearsal-"));
      execFileSync(python, [join(here, "local.py"), "prepare", directory], {
        env: { ...env, DJANGO_REACT_PORTAL: "True" }, stdio: "inherit",
      });
    }
    browser = await chromium.launch({ channel: process.env.REHEARSAL_BROWSER_CHANNEL || undefined });
    let previous = {};
    for (const [label, off, master] of states) {
      const disabled = new Set(off);
      const settings = { DJANGO_REACT_PORTAL: String(master),
        ...Object.fromEntries(flags.map(flag => [prefix + flag, String(!disabled.has(flag))])) };
      console.log("\n" + label);
      let server;
      try {
        if (prompt) {
          const changes = Object.entries(settings).filter(([key, value]) => previous[key] !== value);
          console.log(changes.map(([key, value]) => key + "=" + value).join("\n"));
          await prompt.question("Apply these values on staging, restart all Django workers, then press Enter. ");
        } else {
          server = await startServer(directory, port, settings);
          port = server.port;
          origin = "http://127.0.0.1:" + port;
        }
        if (!sessions) {
          sessions = [];
          for (const width of [390, 1280]) sessions.push(await createSessions(browser, origin, width, password));
        }
        for (const session of sessions) await checkStage(session, password, disabled, master);
        if (directory && label === "Roll back STAFF_COURSES") editedCourse = await editLocalCourse(sessions[0].tabs.staff);
        if (editedCourse) {
          const row = await (await sessions[0].tabs.staff.request.get(editedCourse)).json();
          assert.equal(row.semester, 1406, "classic edit lost during restart");
        }
        console.log("PASS " + label + " (390px, 1280px)");
        previous = settings;
      } finally {
        if (server) await server.stop();
      }
    }
  } finally {
    prompt?.close();
    await browser?.close();
    if (directory) await rm(directory, { recursive: true, force: true });
  }
}

run().catch(error => { console.error(error); process.exitCode = 1; });
