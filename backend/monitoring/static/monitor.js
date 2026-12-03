"use strict";
const $ = (id) => document.getElementById(id);
const known = new Set([
  "passed",
  "warning",
  "failed",
  "processing",
  "unverified",
  "skipped",
]);
const tone = (value) => (known.has(value) ? value : "unverified");
const el = (tag, text, cls) => {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  if (cls) node.className = cls;
  return node;
};
const time = (value) =>
  value ? new Date(value).toLocaleTimeString([], { hour12: false }) : "—";
const number = (value, suffix = "") =>
  typeof value === "number" && Number.isFinite(value)
    ? value.toFixed(1) + suffix
    : "Unavailable";
let state = null,
  selected = null,
  inspectorExpanded = false,
  tracing = false,
  streamFailed = false,
  traceRequest = 0,
  zoom = 1,
  pan = { x: 0, y: 0 },
  drag = null,
  ignoreClickUntil = 0;
const positions = new Map();
const rendered = new Map();
let inspectorId = null;
let receivedAt = Date.now();
let streamSeen = false;
let activityExpiry = null;
const sections = {
  entry: ["frontend", "api", "controls", "source", "sources"],
  research: ["collector", "research", "analysts", "publication", "database"],
  evidence: ["history", "validation", "stream", "reports"],
};
function metric(label, value, cls = "") {
  const node = el("div", undefined, "metric");
  node.append(el("span", label), el("strong", String(value), cls));
  return node;
}
function text(node, value) {
  const next = String(value);
  if (node.textContent !== next) node.textContent = next;
}
function metrics(id, values) {
  const target = $(id);
  values.forEach(([label, value, cls = ""], index) => {
    let row = target.children[index];
    if (!row) {
      row = metric(label, value, cls);
      target.append(row);
    }
    text(row.firstElementChild, label);
    text(row.lastElementChild, value);
    row.lastElementChild.className = cls;
  });
}
function changed(key, value) {
  const signature = JSON.stringify(value);
  if (rendered.get(key) === signature) return false;
  rendered.set(key, signature);
  return true;
}
function eventKey(event) {
  return `${event.span_id || event.correlation_id}|${event.phase}|${event.seq ?? event.timestamp}`;
}
function keyedList(target, items, keyOf, create) {
  const old = new Map(
    [...target.children].map((row) => [row.dataset.key, row]),
  );
  items.forEach((item, index) => {
    const key = keyOf(item);
    let row = old.get(key);
    if (!row) {
      row = create(item);
      row.dataset.key = key;
    }
    old.delete(key);
    if (target.children[index] !== row)
      target.insertBefore(row, target.children[index] || null);
  });
  old.forEach((row) => row.remove());
}
function badge(status) {
  return el("span", status, `badge ${tone(status)}`);
}
function notice(message) {
  $("notice").hidden = !message;
  $("notice").textContent = message || "";
}
function svg(tag, attrs = {}) {
  const node = document.createElementNS("http://www.w3.org/2000/svg", tag);
  Object.entries(attrs).forEach(([k, v]) => node.setAttribute(k, String(v)));
  return node;
}
function positionNodes() {
  if (!state) return;
  const mobile = innerWidth < 760,
    columns = mobile ? 2 : 4;
  $("graph").setAttribute("viewBox", mobile ? "0 0 560 560" : "0 0 1080 392");
  state.nodes.forEach((node, i) => {
    if (!positions.has(node.id))
      positions.set(node.id, {
        x: 25 + (i % columns) * 260,
        y: 20 + Math.floor(i / columns) * (mobile ? 76 : 96),
      });
  });
}
function draw() {
  if (!state) return;
  positionNodes();
  const filter = $("group").value,
    visible = new Set(
      filter === "all" ? state.nodes.map((n) => n.id) : sections[filter],
    );
  const spanNodes = new Map(state.events.map((e) => [e.span_id, e.node]));
  const activeEdges = new Set();
  state.events.forEach((e) => {
    const parent = spanNodes.get(e.parent_id);
    if (
      state.connected &&
      parent &&
      Date.now() - Date.parse(e.timestamp) >= 0 &&
      Date.now() - Date.parse(e.timestamp) < 4000
    )
      activeEdges.add(`${parent}|${e.node}`);
  });
  const edges = new Map(state.edges.map(([a, b]) => [`${a}|${b}`, [a, b]]));
  for (const key of activeEdges) {
    const [a, b] = key.split("|");
    if (a !== b) edges.set(key, [a, b]);
  }
  const oldEdges = new Map(
    [...$("edges").children].map((path) => [path.dataset.key, path]),
  );
  edges.forEach(([a, b], key) => {
    if (!visible.has(a) || !visible.has(b)) return;
    const p = positions.get(a),
      q = positions.get(b);
    if (!p || !q) return;
    const x = p.x + 115,
      y = p.y + 64,
      xx = q.x + 115,
      yy = q.y;
    let path = oldEdges.get(key);
    if (!path) {
      path = svg("path");
      path.dataset.key = key;
      path.append(svg("title"));
      $("edges").append(path);
    }
    oldEdges.delete(key);
    path.setAttribute(
      "d",
      `M${x},${y} C${x},${y + 35} ${xx},${yy - 35} ${xx},${yy}`,
    );
    path.classList.toggle("edge", true);
    path.classList.toggle("active", activeEdges.has(key));
    text(
      path.firstElementChild,
      `${a} → ${b}${activeEdges.has(key) ? ": recorded parent–child activity" : ": mapped dependency only"}`,
    );
  });
  oldEdges.forEach((path) => path.remove());
  const oldNodes = new Map(
    [...$("nodes").children].map((node) => [node.id, node]),
  );
  state.nodes.forEach((node) => {
    if (!visible.has(node.id)) return;
    const p = positions.get(node.id);
    let group = oldNodes.get(`node-${node.id}`);
    if (!group) {
      group = svg("g", {
        role: "button",
        tabindex: 0,
        id: `node-${node.id}`,
      });
      group.append(
        svg("rect", { width: 230, height: 64 }),
        svg("circle", { cx: 18, cy: 21, r: 4 }),
        svg("text", { x: 31, y: 26, class: "node-title" }),
        svg("text", { x: 16, y: 48, class: "sub" }),
        svg("path", { d: "M197 44h4l3-6 4 12 3-6h4", class: "activity-mark" }),
      );
      group.addEventListener("click", () => {
        if (Date.now() > ignoreClickUntil) inspect(node.id);
      });
      group.addEventListener("keydown", (e) => {
        if (e.key === "Enter" || e.key === " ") {
          e.preventDefault();
          inspect(node.id);
        }
      });
      group.addEventListener("pointerdown", (e) => beginDrag(e, node.id));
      $("nodes").append(group);
    }
    oldNodes.delete(group.id);
    group.setAttribute("transform", `translate(${p.x} ${p.y})`);
    group.setAttribute("aria-label", node.title);
    // Keep the DOM and running animations intact between telemetry frames.
    const classes = `node ${tone(node.status)}${selected === node.id ? " selected" : ""}`;
    if (group.getAttribute("class") !== classes)
      group.setAttribute("class", classes);
    text(group.querySelector(".node-title"), node.title);
    text(group.querySelector(".sub"), node.status.toUpperCase());
    const recent =
      node.last_event && Date.now() - Date.parse(node.last_event.timestamp);
    const key = node.last_event ? eventKey(node.last_event) : "";
    if (group.dataset.event !== key) {
      group.dataset.event = key || "";
      if (state.connected && recent >= 0 && recent < 4000 && key) {
        const mark = group.querySelector(".activity-mark");
        mark.classList.remove("observed");
        // Restart this small mark only for a newly recorded operation.
        void mark.getBoundingClientRect();
        mark.classList.add("observed");
      }
    }
    if (!state.connected)
      group.querySelector(".activity-mark").classList.remove("observed");
  });
  oldNodes.forEach((node) => node.remove());
  $("scene").setAttribute(
    "transform",
    `translate(${pan.x} ${pan.y}) scale(${zoom})`,
  );
  clearTimeout(activityExpiry);
  const remaining = state.connected
    ? state.events
        .map((event) => 4000 - (Date.now() - Date.parse(event.timestamp)))
        .filter((age) => age > 0 && age <= 4000)
    : [];
  if (remaining.length)
    activityExpiry = setTimeout(draw, Math.min(...remaining) + 20);
}
function beginDrag(event, id) {
  if (event.button !== 0) return;
  event.stopPropagation();
  const p = id ? positions.get(id) : pan;
  drag = {
    id,
    x: event.clientX,
    y: event.clientY,
    origin: { ...p },
    moved: false,
  };
  $("graph").setPointerCapture(event.pointerId);
}
$("graph").addEventListener("pointerdown", (e) => beginDrag(e, null));
$("graph").addEventListener("pointermove", (e) => {
  if (!drag) return;
  const box = $("graph").getBoundingClientRect(),
    factor = $("graph").viewBox.baseVal.width / box.width;
  const dx = (e.clientX - drag.x) * factor,
    dy = (e.clientY - drag.y) * factor;
  if (Math.abs(dx) + Math.abs(dy) > 4) drag.moved = true;
  if (drag.id)
    positions.set(drag.id, {
      x: drag.origin.x + dx / zoom,
      y: drag.origin.y + dy / zoom,
    });
  else pan = { x: drag.origin.x + dx, y: drag.origin.y + dy };
  draw();
});
$("graph").addEventListener("pointerup", () => {
  const ended = drag;
  drag = null;
  if (ended?.moved) ignoreClickUntil = Date.now() + 300;
  else if (ended?.id) inspect(ended.id);
});
$("graph").addEventListener("pointercancel", () => {
  drag = null;
});
$("zoom-in").onclick = () => {
  zoom = Math.min(2, zoom + 0.15);
  draw();
};
$("zoom-out").onclick = () => {
  zoom = Math.max(0.45, zoom - 0.15);
  draw();
};
$("fit").onclick = () => {
  zoom = 1;
  pan = { x: 0, y: 0 };
  positions.clear();
  draw();
};
$("group").onchange = draw;
window.addEventListener("resize", () => {
  positions.clear();
  draw();
});
function inspect(id, reveal = true) {
  if (selected !== id) inspectorExpanded = false;
  selected = id;
  const node = state.nodes.find((n) => n.id === id);
  if (!node) return;
  const panel = $("inspection");
  if (inspectorId !== id) {
    inspectorId = id;
    const back = el("button", "Back to workflow", "inspector-back");
    back.onclick = () => {
      document.querySelector(".workspace").classList.remove("inspector-open");
      $(`node-${id}`)?.focus({ preventScroll: true });
    };
    const title = el("div", undefined, "inspector-title");
    title.append(el("h2", node.title), badge(node.status));
    const detail = el("p", undefined, "inspector-detail");
    panel.replaceChildren(
      back,
      el("p", "MODULE INSPECTOR", "eyebrow"),
      title,
      detail,
    );
    const facts = el("dl");
    [
      ["Passed operations", node.successes],
      ["Failed operations", node.failures],
      ["Average duration", number(node.average_ms, " ms")],
      ["Active spans", node.active],
    ].forEach(([k, v]) => {
      const d = el("div");
      d.append(el("dt", k), el("dd", String(v)));
      facts.append(d);
    });
    panel.append(facts);
    panel.append(el("p", undefined, "mono inspector-operation"));
    const b = el("button", "Trace this operation", "trace-operation");
    b.onclick = () => {
      const event = state.nodes.find((n) => n.id === id)?.last_event;
      if (!event) return;
      showTab("activity");
      $("trace-id").value = event.correlation_id;
      loadTrace();
    };
    panel.append(b);
    const details = el("details", undefined, "inspector-details");
    details.open = inspectorExpanded;
    details.ontoggle = () => {
      if (details.isConnected) inspectorExpanded = details.open;
    };
    details.append(
      el("summary", "Connections & technical details"),
      el("p", node.description),
      el("h3", "API boundaries"),
    );
    node.endpoints.forEach((p) => details.append(el("code", p)));
    details.append(
      el("h3", "Storage dependencies"),
      el("p", node.tables.join(", ") || "No direct table dependency mapped"),
    );
    details.append(
      el("h3", "Connected modules"),
      el(
        "p",
        state.edges
          .filter(([a, b]) => a === id || b === id)
          .map(([a, b]) => (a === id ? b : a))
          .join(", ") || "None mapped",
      ),
    );
    details.append(
      el(
        "small",
        "Counts reflect the recent event window, not lifetime success rates.",
      ),
    );
    panel.append(details);
  }
  text(panel.querySelector("h2"), node.title);
  const status = panel.querySelector(".badge");
  text(status, node.status);
  status.className = `badge ${tone(node.status)}`;
  text(panel.querySelector(".inspector-detail"), node.detail);
  [
    node.successes,
    node.failures,
    number(node.average_ms, " ms"),
    node.active,
  ].forEach((value, index) => text(panel.querySelectorAll("dd")[index], value));
  const operation = panel.querySelector(".inspector-operation");
  operation.hidden = !node.last_event;
  panel.querySelector(".trace-operation").hidden = !node.last_event;
  if (node.last_event)
    text(
      operation,
      `${time(node.last_event.timestamp)} · ${node.last_event.operation}`,
    );
  if (reveal)
    document.querySelector(".workspace").classList.add("inspector-open");
  if (reveal) draw();
}
function renderEvents(events) {
  const target = $("event-rows");
  if (!changed("events", events)) return;
  if (!events.length) {
    const row = el("tr"),
      cell = el("td", "No execution evidence received.", "empty");
    cell.colSpan = 6;
    row.append(cell);
    target.replaceChildren(row);
    return;
  }
  keyedList(target, events, eventKey, (e) => {
    const row = el("tr");
    row.append(el("td", time(e.timestamp)));
    const op = el("td");
    op.append(
      el("strong", e.node),
      el("div", e.operation),
      el("small", e.phase),
    );
    row.append(op);
    const status = el("td");
    status.append(badge(e.status));
    row.append(status, el("td", number(e.duration_ms, " ms")));
    const trace = el("td"),
      button = el("button", e.correlation_id.slice(0, 12));
    button.title = e.correlation_id;
    button.onclick = () => {
      $("trace-id").value = e.correlation_id;
      loadTrace();
    };
    trace.append(button);
    row.append(trace, el("td", e.reason || "—"));
    return row;
  });
}
function showTab(id) {
  document
    .querySelectorAll(".tab-content")
    .forEach((n) => (n.hidden = n.id !== id));
  document.querySelectorAll("[data-tab]").forEach((n) => {
    n.classList.toggle("selected", n.dataset.tab === id);
    n.setAttribute("aria-pressed", String(n.dataset.tab === id));
  });
  if (id !== "workflow")
    document.querySelector(".workspace").classList.remove("inspector-open");
}
document
  .querySelectorAll("[data-tab]")
  .forEach((b) => (b.onclick = () => showTab(b.dataset.tab)));
async function loadTrace() {
  const id = $("trace-id").value.trim(),
    ticket = ++traceRequest;
  tracing = !!id;
  try {
    const r = await fetch(`/api/events?trace=${encodeURIComponent(id)}`);
    if (!r.ok) throw new Error(`HTTP ${r.status}`);
    const rows = await r.json();
    if (ticket !== traceRequest || id !== $("trace-id").value.trim()) return;
    renderEvents(rows.slice().reverse());
    $("trace-status").textContent = id
      ? `${rows.length} recorded spans/events for ${id}. Listening for new events; older parents may have left retention.`
      : "";
  } catch (e) {
    if (ticket === traceRequest)
      $("trace-status").textContent = `Trace unavailable: ${e.message}`;
  }
}
$("trace-form").onsubmit = (e) => {
  e.preventDefault();
  loadTrace();
};
$("clear-trace").onclick = () => {
  tracing = false;
  traceRequest++;
  $("trace-id").value = "";
  $("trace-status").textContent = "";
  if (state) renderEvents(state.events);
};
function renderChecks() {
  if (!changed("checks", [state.checks, state.last_check_at])) return;
  $("check-results").replaceChildren();
  state.checks.forEach((row) => {
    const item = el("div", undefined, "check"),
      content = el("div");
    content.append(el("strong", row.name), el("p", row.reason));
    item.append(badge(row.status), content);
    $("check-results").append(item);
  });
  $("check-time").textContent = state.last_check_at
    ? `Last completed check: ${new Date(state.last_check_at).toLocaleString()}`
    : "No checks executed this session.";
}
function renderTestReport() {
  const box = $("test-report"),
    report = state?.test_report;
  if (!changed("test-report", report)) return;
  box.replaceChildren();
  if (!report) {
    box.append(el("p", "No isolated regression run recorded this session."));
    return;
  }
  box.append(
    el("h3", `${report.suite}: ${report.status}`),
    el(
      "p",
      `${report.passed ?? 0} passed · ${report.failed ?? 0} failed · ${report.skipped ?? 0} skipped · ${number(report.duration_ms, " ms")}`,
    ),
    el("p", report.limitation || report.reason),
  );
  if (report.cases) {
    const details = el("details");
    details.append(el("summary", `${report.cases.length} test results`));
    report.cases.forEach((row) =>
      details.append(
        el(
          "div",
          `${row.status.toUpperCase()} · ${row.name}`,
          tone(row.status),
        ),
      ),
    );
    box.append(details);
  }
}
$("run-tests").onclick = async () => {
  const button = $("run-tests");
  button.disabled = true;
  button.textContent = "Running…";
  try {
    const r = await fetch(
      `/api/tests/${encodeURIComponent($("test-suite").value)}`,
      { method: "POST" },
    );
    if (!r.ok) throw new Error(`HTTP ${r.status}`);
    state.test_report = await r.json();
    renderTestReport();
  } catch (e) {
    notice(`Isolated tests did not complete: ${e.message}`);
  } finally {
    button.disabled = false;
    button.textContent = "Run isolated tests";
  }
};
$("run-checks").onclick = async () => {
  const b = $("run-checks");
  b.disabled = true;
  b.textContent = "Checking…";
  showTab("tests");
  try {
    const r = await fetch("/api/checks", { method: "POST" });
    if (!r.ok) throw new Error(`HTTP ${r.status}`);
    state.checks = await r.json();
    state.last_check_at = new Date().toISOString();
    renderChecks();
    notice("");
  } catch (e) {
    notice(`Health checks could not complete: ${e.message}`);
  } finally {
    b.disabled = false;
    b.textContent = "Run health checks";
  }
};
$("check-history").onclick = async () => {
  try {
    const r = await fetch("/api/check-history");
    if (!r.ok) throw new Error(`HTTP ${r.status}`);
    const rows = await r.json();
    const box = $("check-history-results");
    box.replaceChildren(el("h3", "Saved health checks"));
    rows.forEach((row) =>
      box.append(
        el(
          "p",
          `${new Date(row.at).toLocaleString()} · ${row.results.filter((t) => t.status === "passed").length} passed / ${row.results.filter((t) => t.status === "failed").length} failed / ${row.results.filter((t) => t.status === "skipped").length} skipped`,
        ),
      ),
    );
    if (!rows.length) box.append(el("p", "No saved checks."));
  } catch (e) {
    notice(`Check history unavailable: ${e.message}`);
  }
};
function performance() {
  const trends = state.trends,
    last = trends.at(-1),
    previous = trends.at(-2),
    metrics = last?.metrics || {};
  let cpu = null;
  if (
    previous &&
    metrics.pid === previous.metrics?.pid &&
    typeof metrics.cpu_time_seconds === "number" &&
    typeof previous.metrics.cpu_time_seconds === "number"
  ) {
    const seconds = (Date.parse(last.at) - Date.parse(previous.at)) / 1000;
    if (
      seconds > 0 &&
      metrics.cpu_time_seconds >= previous.metrics.cpu_time_seconds
    )
      cpu =
        ((metrics.cpu_time_seconds - previous.metrics.cpu_time_seconds) /
          seconds /
          Math.max(1, metrics.logical_processors || 1)) *
        100;
  }
  updatePerformanceMetrics(last, metrics, cpu);
  const graph = $("trend");
  if (!changed("trends", trends)) return;
  if (!trends.length) {
    graph.replaceChildren();
    return;
  }
  const max = Math.max(1, ...trends.map((t) => t.latency_ms || 0));
  const points = trends
    .map(
      (t, i) =>
        `${(i / Math.max(1, trends.length - 1)) * 980 + 10},${115 - ((t.latency_ms || 0) / max) * 90}`,
    )
    .join(" ");
  if (!graph.firstElementChild)
    graph.append(
      svg("polyline", { fill: "none", "stroke-width": 2 }),
      svg("text", { x: 12, y: 14, "font-size": 12 }),
    );
  graph.firstElementChild.setAttribute("points", points);
  text(graph.lastElementChild, `Peak ${max.toFixed(1)} ms`);
}
function updatePerformanceMetrics(last, values, cpu) {
  metrics("performance-metrics", [
    ["Observer round trip", number(last?.latency_ms, " ms")],
    ["DB diagnostic", number(last?.database_ms, " ms")],
    ["Main process memory", number(values.working_set_mb, " MB")],
    ["CPU sampled", number(cpu, "%")],
    ["Disk used", number(values.disk_used_percent, "%")],
    ["Disk free", number(values.disk_free_gb, " GB")],
  ]);
}
function streamStatus() {
  const delayed = Date.now() - receivedAt > 10000;
  const live = streamSeen && !streamFailed;
  text(
    $("stream-status"),
    live
      ? "Live telemetry"
      : delayed
        ? "Stream delayed"
        : streamFailed
          ? "Reconnecting"
          : "Awaiting telemetry",
  );
  $("stream-status").className = live ? "live" : streamFailed ? "delayed" : "";
  const age = state?.last_received
    ? Math.max(
        0,
        Math.floor((Date.now() - Date.parse(state.last_received)) / 1000),
      )
    : null;
  text(
    $("updated"),
    age === null
      ? "No runtime evidence yet"
      : `Runtime ${time(state.last_received)} · ${age}s ago`,
  );
}
function render(data) {
  if (streamFailed) {
    data = {
      ...data,
      connected: false,
      active: [],
      nodes: data.nodes.map((node) => ({
        ...node,
        status: "unverified",
        active: 0,
        detail:
          "Monitoring stream unavailable; previous executions are historical.",
      })),
    };
  }
  state = data;
  $("connection").textContent = data.connected ? "Connected" : "Disconnected";
  $("connection").className = `badge ${data.connected ? "passed" : "warning"}`;
  streamStatus();
  $("workstation").href = data.target;
  const counts = {};
  data.nodes.forEach((n) => (counts[n.status] = (counts[n.status] || 0) + 1));
  metrics("overview", [
    ["Mapped modules", data.nodes.length],
    ["Passed / observed", counts.passed || 0, "passed"],
    ["Warnings", counts.warning || 0, "warning"],
    ["Failed / unavailable", counts.failed || 0, "failed"],
    ["Unverified", counts.unverified || 0, "unverified"],
    ["Active operations", data.active.length, "processing"],
  ]);
  $("event-count").textContent =
    `${data.events.length} recent events · ${data.dropped_events} outside runtime buffer`;
  const latest = data.events.find((event) => event.phase === "end");
  if (latest) {
    text(
      $("latest-operation"),
      `${time(latest.timestamp)} · ${latest.node} / ${latest.operation} · ${latest.status}`,
    );
  } else text($("latest-operation"), "Waiting for recorded operations");
  $("latest-operation").classList.toggle(
    "recorded",
    data.connected && !!latest,
  );
  if (!data.connected)
    notice(
      `Main runtime unavailable${data.connection_error ? ` (${data.connection_error})` : ""}. Previous events are historical; module health is unverified.`,
    );
  else if (data.storage_error)
    notice(`Monitoring history unavailable: ${data.storage_error}`);
  else notice("");
  draw();
  if (selected && !drag) inspect(selected, false);
  if (!tracing) renderEvents(data.events);
  else loadTrace();
  const errors = $("error-list");
  if (changed("errors", data.errors)) {
    errors.replaceChildren();
    data.errors.slice(0, 30).forEach((e) => {
      const item = el("div", undefined, "error"),
        text = el("div");
      text.append(
        el("strong", `${e.module} · ${e.actual}`),
        el("p", `Expected: ${e.expected}`),
        el("p", `${time(e.timestamp)} · ${e.suggestion}`),
      );
      item.append(badge(e.severity === "warning" ? "warning" : "failed"), text);
      if (e.trace) {
        const button = el("button", "Trace");
        button.onclick = () => {
          showTab("activity");
          $("trace-id").value = e.trace;
          loadTrace();
        };
        item.append(button);
      }
      errors.append(item);
    });
    if (!data.errors.length)
      errors.append(
        el(
          "p",
          "No confirmed errors in the retained event window. This is not proof that all features work.",
        ),
      );
  }
  if (changed("gaps", data.gaps))
    $("gaps").replaceChildren(...data.gaps.map((g) => el("li", g)));
  text(
    $("endpoints"),
    data.endpoints.map((e) => `${e.methods.join(" / ")} ${e.path}`).join("\n"),
  );
  text($("retention"), data.retention);
  renderChecks();
  renderTestReport();
  performance();
}
const stream = new EventSource("/api/stream");
stream.onmessage = (e) => {
  try {
    const data = JSON.parse(e.data);
    streamFailed = false;
    streamSeen = true;
    receivedAt = Date.now();
    render(data);
  } catch {
    notice(
      "Monitoring payload could not be rendered; see browser diagnostics.",
    );
  }
};
stream.onerror = () => {
  streamFailed = true;
  if (state) {
    state.connected = false;
    render(state);
  }
  notice(
    "Monitoring stream disconnected. Reconnecting automatically; displayed executions are historical.",
  );
};
setInterval(() => {
  if (state && !streamFailed && Date.now() - receivedAt > 10000) {
    streamFailed = true;
    if (state) render(state);
    notice(
      "Telemetry delayed. Waiting for stream recovery; displayed executions are historical.",
    );
  }
  streamStatus();
}, 1000);
fetch("/api/state")
  .then((r) => {
    if (!r.ok) throw new Error();
    return r.json();
  })
  // A slow bootstrap response must not overwrite a newer streamed snapshot.
  .then((data) => {
    if (!streamSeen) render(data);
  })
  .catch(() =>
    notice(
      "Initial monitor state unavailable; waiting for stream reconnection.",
    ),
  );
