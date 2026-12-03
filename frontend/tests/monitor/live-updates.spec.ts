import { test, expect, type Page } from "@playwright/test";

async function snapshot(page: Page, value: unknown) {
  await page.evaluate(
    (data) =>
      window.dispatchEvent(
        new MessageEvent("monitor-fixture", { data: JSON.stringify(data) }),
      ),
    value,
  );
}

test.beforeEach(async ({ page }) => {
  // Replace only the stream transport to deliver deterministic snapshots.
  // All DOM rendering, controls and animation behavior use the real application.
  await page.addInitScript(() => {
    Object.defineProperty(window, "EventSource", {
      value: class {
        onmessage: ((event: MessageEvent) => void) | null = null;
        constructor() {
          window.addEventListener("monitor-fixture", (event) =>
            this.onmessage?.(event as MessageEvent),
          );
        }
      },
    });
  });
});

test("changed operations update in place and trace the newest evidence", async ({
  page,
  request,
}) => {
  const data = await (await request.get("/api/state")).json();
  await page.goto("/");
  await expect(page.locator("#node-api")).toBeVisible();
  data.connected = true;
  data.last_received = new Date().toISOString();
  const node = data.nodes.find((row: { id: string }) => row.id === "api");
  node.status = "passed";
  node.last_event = {
    node: "api",
    operation: "quote",
    phase: "end",
    status: "passed",
    span_id: "first",
    seq: 1,
    correlation_id: "first-trace",
    timestamp: data.last_received,
    duration_ms: 4,
  };
  data.events = [node.last_event];
  await snapshot(page, data);
  await page.locator("#node-api").click();
  const saved = await page.locator("#node-api").elementHandle();
  node.status = "failed";
  node.failures = 1;
  node.detail = "Recorded failure";
  node.last_event = {
    ...node.last_event,
    span_id: "second",
    seq: 2,
    status: "failed",
    correlation_id: "newest-trace",
  };
  data.events.unshift(node.last_event);
  await snapshot(page, data);
  expect(
    await saved!.evaluate(
      (element) => element === document.querySelector("#node-api"),
    ),
  ).toBe(true);
  await expect(page.locator("#node-api")).toHaveClass(/failed/);
  await expect(page.locator("#inspection .inspector-detail")).toHaveText(
    "Recorded failure",
  );
  await expect(page.locator("#inspection dd").nth(1)).toHaveText("1");
  await expect(
    page.locator("#overview .metric").nth(3).locator("strong"),
  ).toHaveText("1");
  await page.route("**/api/events?trace=newest-trace", (route) =>
    route.fulfill({ json: [node.last_event] }),
  );
  await page.getByRole("button", { name: "Trace this operation" }).click();
  await expect(page.getByLabel("Correlation ID")).toHaveValue("newest-trace");
  await expect(page.locator("#event-rows tr")).toHaveCount(1);
});

test("recorded traffic expires and duplicate snapshots do not restart its pulse", async ({
  page,
  request,
}) => {
  const data = await (await request.get("/api/state")).json();
  await page.clock.install();
  await page.goto("/");
  await expect(page.locator("#node-api")).toBeVisible();
  data.connected = true;
  data.last_received = new Date().toISOString();
  const parent = {
    node: "api",
    operation: "request",
    phase: "start",
    status: "processing",
    span_id: "parent",
    seq: 1,
    correlation_id: "activity",
    timestamp: data.last_received,
  };
  const child = {
    ...parent,
    node: "database",
    span_id: "child",
    parent_id: "parent",
    phase: "end",
    status: "passed",
    seq: 2,
  };
  data.events = [child, parent];
  data.nodes.find((row: { id: string }) => row.id === "database").last_event =
    child;
  await snapshot(page, data);
  await expect(page.locator(".edge.active")).toHaveCount(1);
  const animation = await page
    .locator("#node-database .activity-mark")
    .evaluateHandle((element) => element.getAnimations()[0]);
  expect(await animation.evaluate((value) => !!value)).toBe(true);
  // Browser CSS timelines are not advanced by Playwright's JavaScript clock.
  // Finish this real animation, then verify a duplicate cannot restart it.
  await animation.evaluate((value) => value.finish());
  await page.clock.runFor(4500);
  await expect(page.locator(".edge.active")).toHaveCount(0);
  await snapshot(page, data);
  expect(await animation.evaluate((value) => value.playState)).toBe("finished");
  expect(
    await page
      .locator("#node-database .activity-mark")
      .evaluate((element) =>
        element.getAnimations().some((item) => item.playState === "running"),
      ),
  ).toBe(false);
});

test("a silent stream becomes unverified and recovers on fresh telemetry", async ({
  page,
  request,
}) => {
  const data = await (await request.get("/api/state")).json();
  await page.clock.install();
  await page.goto("/");
  await expect(page.locator("#node-api")).toBeVisible();
  data.connected = true;
  data.last_received = new Date().toISOString();
  data.nodes.forEach((row: { status: string }) => (row.status = "passed"));
  await snapshot(page, data);
  await expect(page.getByText("Connected", { exact: true })).toBeVisible();
  await expect(page.locator("#stream-status")).toHaveText("Live telemetry");
  await page.clock.runFor(13000);
  await expect(page.getByText("Disconnected", { exact: true })).toBeVisible();
  await expect(page.locator("#nodes .node.passed")).toHaveCount(0);
  await expect(page.locator("#stream-status")).toHaveText("Stream delayed");
  data.last_received = await page.evaluate(() => new Date().toISOString());
  await snapshot(page, data);
  await expect(page.getByText("Connected", { exact: true })).toBeVisible();
  await expect(page.locator("#nodes .node.passed")).toHaveCount(14);
  await expect(page.locator("#stream-status")).toHaveText("Live telemetry");
});

test("late bootstrap data cannot overwrite a newer streamed state", async ({
  page,
  request,
}) => {
  const initial = await (await request.get("/api/state")).json();
  let release!: () => void;
  const pending = new Promise<void>((resolve) => {
    release = resolve;
  });
  await page.route("**/api/state", async (route) => {
    await pending;
    await route.fulfill({ json: initial });
  });
  await page.goto("/");
  const live = {
    ...initial,
    connected: true,
    last_received: new Date().toISOString(),
  };
  await snapshot(page, live);
  await expect(page.getByText("Connected", { exact: true })).toBeVisible();
  const response = page.waitForResponse("**/api/state");
  release();
  await response;
  await expect(page.getByText("Connected", { exact: true })).toBeVisible();
});

test("reading activity retains the same row and keyboard focus when new events arrive", async ({
  page,
  request,
}) => {
  const data = await (await request.get("/api/state")).json();
  await page.goto("/");
  await expect(page.locator("#node-api")).toBeVisible();
  data.events = Array.from({ length: 40 }, (_, i) => ({
    node: "database",
    operation: "transaction",
    phase: "end",
    status: "passed",
    correlation_id: `reading-${i}`,
    span_id: `span-${i}`,
    seq: i,
    timestamp: "2026-11-29T00:00:00Z",
    duration_ms: 4,
  }));
  await snapshot(page, data);
  await page
    .getByRole("button", { name: "Activity logs", exact: true })
    .click();
  const row = page.locator("#event-rows tr").nth(10);
  await row.locator("button").focus();
  const saved = await row.evaluateHandle((element) => ({
    element,
    focus: document.activeElement,
  }));
  data.events.unshift({
    ...data.events[0],
    seq: 41,
    correlation_id: "new-reading",
    span_id: "new-span",
  });
  await snapshot(page, data);
  expect(
    await saved.evaluate((value) => ({
      row: value.element === document.querySelectorAll("#event-rows tr")[11],
      focus: value.focus === document.activeElement,
    })),
  ).toEqual({ row: true, focus: true });
});

test("reduced motion keeps recorded activity readable without animations", async ({
  page,
  request,
}) => {
  await page.emulateMedia({ reducedMotion: "reduce" });
  const data = await (await request.get("/api/state")).json();
  await page.goto("/");
  await expect(page.locator("#node-api")).toBeVisible();
  data.connected = true;
  data.last_received = new Date().toISOString();
  const parent = {
    node: "api",
    operation: "request",
    span_id: "reduced-parent",
    phase: "start",
    status: "processing",
    correlation_id: "reduced",
    seq: 1,
    timestamp: data.last_received,
  };
  const child = {
    ...parent,
    node: "database",
    span_id: "reduced-child",
    parent_id: "reduced-parent",
    seq: 2,
    phase: "end",
    status: "passed",
  };
  data.events = [child, parent];
  data.nodes.find((node: { id: string }) => node.id === "database").last_event =
    child;
  await snapshot(page, data);
  await expect(page.locator(".edge.active")).toHaveCount(1);
  expect(
    await page
      .locator(".edge.active")
      .evaluate((element) => getComputedStyle(element).animationName),
  ).toBe("none");
  expect(
    await page
      .locator("#node-database .activity-mark")
      .evaluate((element) => getComputedStyle(element).animationName),
  ).toBe("none");
  await expect(page.locator("#latest-operation")).toContainText(
    "database / request · passed",
  );
});
