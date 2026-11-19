import http from "k6/http";
import exec from "k6/execution";
import { check } from "k6";
import { Counter, Rate, Trend } from "k6/metrics";
import { SharedArray } from "k6/data";

const base = __ENV.BASE || "http://localhost:8080";
const mode = __ENV.MODE || "mixed";
const rate = Number(__ENV.RATE || 1);
const duration = __ENV.DURATION || "30s";
const match = /^(\d+)(s|m)$/.exec(duration);
if (!match || !["mixed", "heavy"].includes(mode) || !Number.isInteger(rate) || rate < 1) {
  throw new Error("Нужны MODE=mixed|heavy, RATE >= 1 и DURATION в секундах или минутах");
}
const seconds = Number(match[1]) * (match[2] === "m" ? 60 : 1);
const fixturePath = __ENV.FIXTURES || "./results/fixtures.json";
const slotIds = new SharedArray("slot-ids", () => JSON.parse(open(fixturePath)).slot_ids);
const bookingIds = new SharedArray("booking-ids", () => JSON.parse(open(fixturePath)).booking_ids);
const profile = [
  { name: "list", weight: 25, method: "GET", path: "/api/bookings?page=1&size=20" },
  { name: "filtered", weight: 10, method: "GET", path: "/api/bookings?status=active&specialistId=1&from=2026-10-01&to=2026-10-31&page=1&size=20" },
  { name: "card", weight: 25, method: "GET", path: "/api/bookings/100" },
  { name: "services", weight: 8, method: "GET", path: "/api/services" },
  { name: "free", weight: 20, method: "GET", path: "/api/services/1/free-slots?from=2026-10-12&to=2026-10-18&page=1&size=20" },
  { name: "book", weight: 7, method: "POST", path: "/api/bookings" },
  { name: "cancel", weight: 3, method: "POST", path: "" },
  { name: "summary", weight: 2, method: "GET", path: "/api/summary?from=2026-09-01&to=2026-09-30" },
];
const logicalFailures = new Rate("contract_failures");
const workRequests = new Counter("work_requests");
const withinWindow = new Counter("completed_in_window");
const conflicts = new Counter("rule_conflicts");
const elapsed = new Trend("completion_elapsed_s");
const serverTime = new Trend("server_time_ms");
const dbTime = new Trend("db_time_ms");
const sqlQueries = new Trend("sql_queries");
const operations = Object.fromEntries(profile.map(p => [p.name, new Counter(`operation_${p.name}`)]));
const thresholds = {
  "http_req_duration{phase:load}": ["p(95)<500"],
  "http_req_failed{phase:load}": ["rate<0.01"],
  contract_failures: ["rate<0.01"],
};

export const options = {
  scenarios: {
    [mode]: {
      executor: "constant-arrival-rate",
      exec: mode,
      rate,
      timeUnit: "1s",
      duration,
      preAllocatedVUs: Number(__ENV.PRE_VUS || 100),
      maxVUs: Number(__ENV.MAX_VUS || 1000),
      gracefulStop: "30s",
    },
  },
  thresholds,
  summaryTrendStats: ["med", "p(95)", "max"],
};

export function setup() {
  if (mode === "mixed") {
    if (slotIds.length < Math.ceil(rate * seconds * 0.07) + 7 ||
        bookingIds.length < Math.ceil(rate * seconds * 0.03) + 3) {
      throw new Error("Недостаточно неповторяющихся идентификаторов для этой ступени");
    }
  }
  const response = http.post(`${base}/api/auth/login`, JSON.stringify({
    login: __ENV.LOGIN || "admin", password: __ENV.PASSWORD || "demo",
  }), { headers: { "Content-Type": "application/json" }, tags: { phase: "setup" } });
  if (response.status !== 200) throw new Error(`Вход: HTTP ${response.status}`);
  return { token: response.json("token") };
}

function issue(operation, ordinal, data) {
  let path = operation.path;
  let body = null;
  if (operation.name === "book") {
    body = JSON.stringify({ slotId: slotIds[ordinal], serviceId: 1 });
  }
  if (operation.name === "cancel") path = `/api/bookings/${bookingIds[ordinal]}/cancel`;
  const expected = operation.name === "book" ? [201, 409] : operation.name === "cancel" ? [200, 409] : [200];
  const response = http.request(operation.method, base + path, body, {
    headers: { Authorization: `Bearer ${data.token}`, "Content-Type": "application/json" },
    tags: { phase: "load", operation: operation.name, name: operation.name },
    timeout: "30s",
    redirects: 0,
    responseCallback: http.expectedStatuses(...expected),
  });
  let payload;
  try { payload = response.json(); } catch (_) { payload = null; }
  let valid = expected.includes(response.status) && payload !== null;
  if (response.status === 409) {
    valid = valid && payload.error === (operation.name === "book" ? "Слот уже занят" : "Запись уже отменена");
    conflicts.add(1);
  } else if (["list", "filtered", "free"].includes(operation.name)) {
    valid = valid && Array.isArray(payload.items) && typeof payload.total === "number";
  } else if (operation.name === "services") {
    valid = valid && Array.isArray(payload);
  } else if (operation.name === "summary") {
    valid = valid && Array.isArray(payload.specialists) && typeof payload.cancelledShare === "number";
  } else {
    valid = valid && typeof payload.id === "number" && payload.slot && payload.client;
  }
  const took = (Date.now() - exec.scenario.startTime) / 1000;
  workRequests.add(1);
  if (took <= seconds) withinWindow.add(1);
  elapsed.add(took);
  operations[operation.name].add(1);
  logicalFailures.add(!valid);
  check(response, { "ожидаемый статус и форма JSON": () => Boolean(valid) });
  for (const [header, metric] of [["X-Response-Time-Ms", serverTime], ["X-Db-Time-Ms", dbTime], ["X-Db-Queries", sqlQueries]]) {
    if (response.headers[header] !== undefined) metric.add(Number(response.headers[header]));
  }
  if (!valid) console.error(JSON.stringify({ operation: operation.name, status: response.status,
    error: response.error || "", body: response.body?.slice(0, 300) }));
}

export function mixed(data) {
  const iteration = exec.scenario.iterationInTest;
  const bucket = (iteration * 37 + 17) % 100;
  let start = 0;
  for (const operation of profile) {
    if (bucket < start + operation.weight) {
      issue(operation, Math.floor(iteration / 100) * operation.weight + bucket - start, data);
      return;
    }
    start += operation.weight;
  }
}

export function heavy(data) {
  issue(profile[0], 0, data);
}

export function handleSummary(data) {
  const values = key => data.metrics[key]?.values || {};
  const timing = values("http_req_duration{phase:load}");
  const errors = values("http_req_failed{phase:load}").rate ?? 0;
  const malformed = values("contract_failures").rate ?? 0;
  const actual = (values("completed_in_window").count || 0) / seconds;
  const result = {
    meta: { mode, group: __ENV.RUN_GROUP || mode, rate, duration_s: seconds,
      at_utc: new Date().toISOString(), commit: __ENV.COMMIT || "", pool_size: Number(__ENV.POOL_SIZE || 10), profile_weights: profile.map(({ name, weight }) => ({ name, weight })),
      pre_vus: Number(__ENV.PRE_VUS || 100), max_vus: Number(__ENV.MAX_VUS || 1000) },
    result: { p50_ms: timing.med ?? null, p95_ms: timing["p(95)"] ?? null, max_ms: timing.max ?? null,
      error_pct: malformed * 100, http_error_pct: errors * 100, contract_error_pct: malformed * 100,
      dropped_iterations: values("dropped_iterations").count || 0,
      actual_rps_window: actual, completed_total: values("work_requests").count || 0,
      drain_s: Math.max(0, (values("completion_elapsed_s").max || 0) - seconds),
      expected_409: values("rule_conflicts").count || 0,
      passed: timing["p(95)"] != null && timing["p(95)"] < 500 && errors < 0.01 && malformed < 0.01,
      operation_counts: Object.fromEntries(profile.map(p => [p.name, values(`operation_${p.name}`).count || 0])) },
    raw_summary: data,
  };
  const r = result.result;
  const text = `${mode}: задано ${rate} запр/с, ${seconds} с\n` +
    `p50=${r.p50_ms} мс; p95=${r.p95_ms} мс; max=${r.max_ms} мс\n` +
    `Неожиданные ошибки=${r.error_pct.toFixed(3)} %; из них HTTP=${r.http_error_pct.toFixed(3)} %\n` +
    `dropped_iterations=${r.dropped_iterations}; фактически в окне=${actual.toFixed(3)} запр/с\n` +
    `Всего завершено=${r.completed_total}; завершение после окна=${r.drain_s.toFixed(3)} с; ожидаемые 409=${r.expected_409}\n` +
    `Операции: ${JSON.stringify(r.operation_counts)}\nПорог: ${r.passed ? "ПРОЙДЕН" : "НАРУШЕН"}\n`;
  return { stdout: text, [(__ENV.RESULT_PREFIX || "load/results/last") + ".json"]: JSON.stringify(result, null, 2) };
}
