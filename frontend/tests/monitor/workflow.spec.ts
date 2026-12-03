import { test, expect } from "@playwright/test";

test("live snapshots preserve graph, inspector focus and expanded evidence", async ({
  page,
}) => {
  // Observe the real SSE transport; do not replace the dashboard renderer.
  await page.addInitScript(() => {
    const Source = window.EventSource;
    Object.defineProperty(window, "EventSource", {
      value: class extends Source {
        constructor(url: string | URL) {
          super(url);
          this.addEventListener(
            "message",
            () =>
              (document.documentElement.dataset.frames = String(
                Number(document.documentElement.dataset.frames || 0) + 1,
              )),
          );
        }
      },
    });
  });
  await page.goto("/");
  await expect(page.locator("#node-api")).toBeVisible();
  await page.locator("#node-api").click();
  const details = page.locator(".inspector-details");
  await details.locator("summary").click();
  await page.getByRole("button", { name: "Zoom in", exact: true }).click();
  await details.locator("summary").focus();
  const saved = await page.evaluateHandle(() => ({
    node: document.querySelector("#node-api"),
    metric: document.querySelector("#overview .metric"),
    details: document.querySelector(".inspector-details"),
    focus: document.activeElement,
    transform: document.querySelector("#scene")!.getAttribute("transform"),
    frame: Number(document.documentElement.dataset.frames || 0),
  }));
  await expect
    .poll(() =>
      page.evaluate(() => Number(document.documentElement.dataset.frames || 0)),
    )
    .toBeGreaterThan(await saved.evaluate((value) => value.frame));
  expect(
    await saved.evaluate((value) => ({
      node: value.node === document.querySelector("#node-api"),
      metric: value.metric === document.querySelector("#overview .metric"),
      details: value.details === document.querySelector(".inspector-details"),
      focus: value.focus === document.activeElement,
      zoom:
        value.transform ===
        document.querySelector("#scene")!.getAttribute("transform"),
    })),
  ).toEqual({
    node: true,
    metric: true,
    details: true,
    focus: true,
    zoom: true,
  });
  await expect(details).toHaveAttribute("open", "");
});

for (const width of [375, 390, 768, 1024, 1440, 1920]) {
  test(`disconnected monitor stays truthful and usable at ${width}`, async ({
    page,
  }) => {
    await page.setViewportSize({ width, height: 900 });
    const errors: string[] = [];
    page.on("pageerror", (e) => errors.push(e.message));
    await page.goto("/");
    await expect(
      page.getByRole("heading", { name: "System workflow" }),
    ).toBeVisible();
    await expect(page.getByText("Disconnected", { exact: true })).toBeVisible();
    await expect(page.getByRole("button", { name: "HTTP API" })).toBeVisible();
    await page.getByRole("button", { name: "HTTP API" }).click();
    await expect(
      page.getByRole("heading", { name: "HTTP API", exact: true }),
    ).toBeVisible();
    await expect(
      page.getByText("No recent completed execution observed", { exact: true }),
    ).toBeVisible();
    if (width <= 760)
      await page
        .getByRole("button", { name: "Back to workflow", exact: true })
        .click();
    const before = await page.locator("#scene").getAttribute("transform");
    await page.getByRole("button", { name: "Zoom in" }).click();
    expect(await page.locator("#scene").getAttribute("transform")).not.toBe(
      before,
    );
    await page.getByRole("button", { name: "Fit workflow" }).click();
    expect(await page.locator("#scene").getAttribute("transform")).toBe(before);
    await page.getByLabel("Workflow section").selectOption("entry");
    await expect(page.locator("#nodes .node")).toHaveCount(5);
    await page.getByLabel("Workflow section").selectOption("all");
    await expect(page.locator("#nodes .node")).toHaveCount(14);
    await page.getByRole("button", { name: "Test center" }).click();
    await expect(
      page.getByText(
        "Checks do not create signals or change business records.",
        { exact: true },
      ),
    ).toBeVisible();
    expect(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= innerWidth,
      ),
    ).toBe(true);
    expect(errors).toEqual([]);
  });
}

test("failed operations expose correlation trace without executing business actions", async ({
  page,
}) => {
  let reads = 0;
  await page.route("**/api/events?trace=case-1", (route) =>
    route.fulfill({
      json:
        ++reads === 1
          ? []
          : [
              {
                node: "database",
                operation: "atomic_review",
                phase: "end",
                status: "failed",
                reason: "IntegrityError",
                correlation_id: "case-1",
                duration_ms: 8,
                timestamp: "2026-11-29T00:00:00Z",
              },
            ],
    }),
  );
  await page.goto("/");
  await page.getByRole("button", { name: "Activity logs" }).click();
  await page.getByLabel("Correlation ID").fill("case-1");
  await page.getByRole("button", { name: "Trace operation" }).click();
  await expect(page.getByText("IntegrityError", { exact: true })).toBeVisible();
  await expect(page.getByText("atomic_review", { exact: true })).toBeVisible();
});

for (const [width, height] of [
  [1024, 640],
  [1280, 620],
  [1366, 650],
  [1440, 900],
  [1920, 1080],
]) {
  test(`compact dashboard fits ${width}x${height} without document scrolling`, async ({
    page,
    request,
  }) => {
    await page.setViewportSize({ width, height });
    const value = await (await request.get("/api/state")).json();
    value.events = Array.from({ length: 150 }, (_, i) => ({
      node: "database",
      operation: "transaction",
      phase: "end",
      status: "failed",
      reason: "IntegrityError",
      correlation_id: `case-${i}`,
      span_id: `span-${i}`,
      duration_ms: 8,
      timestamp: "2026-11-29T00:00:00Z",
    }));
    value.errors = Array.from({ length: 30 }, () => ({
      module: "database",
      severity: "error",
      expected: "Transaction commit",
      actual: "IntegrityError",
      suggestion: "Inspect the correlated operation",
      timestamp: "2026-11-29T00:00:00Z",
    }));
    await page.route("**/api/state", (route) => route.fulfill({ json: value }));
    await page.route("**/api/stream", (route) => route.abort());
    await page.goto("/");
    await expect(
      page.getByRole("button", { name: "HTTP API", exact: true }),
    ).toBeVisible();
    await page.getByRole("button", { name: "HTTP API", exact: true }).click();
    expect(
      await page.evaluate(() => ({
        fitsHeight: document.documentElement.scrollHeight <= innerHeight + 1,
        fitsWidth: document.documentElement.scrollWidth <= innerWidth,
      })),
    ).toEqual({ fitsHeight: true, fitsWidth: true });
    const graph = await page.locator("#graph").boundingBox();
    expect(graph!.height).toBeGreaterThan(200);
    const last = await page
      .getByRole("button", { name: "Reports & exports", exact: true })
      .boundingBox();
    expect(last!.y + last!.height).toBeLessThanOrEqual(
      graph!.y + graph!.height + 1,
    );
    for (const label of [
      "Activity logs",
      "Error center",
      "Performance",
      "Test center",
      "Coverage & limits",
      "Workflow",
    ]) {
      await page.getByRole("button", { name: label, exact: true }).click();
      expect(
        await page.evaluate(
          () => document.documentElement.scrollHeight <= innerHeight + 1,
        ),
      ).toBe(true);
      const tab = await page
        .getByRole("button", { name: label, exact: true })
        .boundingBox();
      expect(tab!.y + tab!.height).toBeLessThanOrEqual(height);
    }
  });
}

test("stream loss clears previously passed module indicators", async ({
  page,
  request,
}) => {
  const value = await (await request.get("/api/state")).json();
  value.connected = true;
  value.nodes.forEach((node: { status: string }) => (node.status = "passed"));
  await page.route("**/api/state", (route) => route.fulfill({ json: value }));
  await page.route("**/api/stream", (route) => route.abort());
  await page.goto("/");
  await expect(page.getByText("Disconnected", { exact: true })).toBeVisible();
  await expect(page.locator("#nodes .node.passed")).toHaveCount(0);
});
