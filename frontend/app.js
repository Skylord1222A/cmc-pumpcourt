const form = document.getElementById("check-form");
const symbolInput = document.getElementById("symbol");
const mockBox = document.getElementById("mock");
const errorBox = document.getElementById("error");
const result = document.getElementById("result");

function fmtUsd(n) {
  if (n == null) return "—";
  const v = Number(n);
  if (!isFinite(v)) return "—";
  if (v === 0) return "$0.00";
  const abs = Math.abs(v);
  if (abs >= 1) return "$" + v.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  if (abs >= 0.01) return "$" + v.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 4 });
  if (abs >= 0.0001) return "$" + v.toLocaleString("en-US", { minimumFractionDigits: 4, maximumFractionDigits: 6 });
  // Below $0.0001: enough decimals for at least 4 significant figures, never rounds a nonzero price to $0.00.
  const decimals = Math.min(100, Math.max(4, Math.ceil(-Math.log10(abs)) + 3));
  let s = v.toFixed(decimals).replace(/(\.\d*?)0+$/, "$1").replace(/\.$/, "");
  if (Number(s) === 0) s = v.toExponential(3);
  return "$" + s;
}
const fmtPct = (n) => n == null ? "—" : (n >= 0 ? "+" : "") + Number(n).toFixed(2) + "%";
const fmtAcc = (n) => n == null ? "—" : (n * 100).toFixed(1) + "%";

function showError(msg) {
  errorBox.textContent = msg;
  errorBox.hidden = false;
  result.hidden = true;
}

form.addEventListener("submit", async (e) => {
  e.preventDefault();
  const symbol = symbolInput.value.trim().toUpperCase();
  if (!symbol) return showError("Enter a token symbol, e.g. BTC.");
  errorBox.hidden = true;
  result.hidden = true;
  hideNews();  // stale headlines never linger while the new check is in flight
  const url = `/api/check?symbol=${encodeURIComponent(symbol)}${mockBox.checked ? "&mock=1" : ""}`;
  let data;
  try {
    const resp = await fetch(url);
    data = await resp.json();
    if (!resp.ok) throw new Error(data.error || `Request failed (${resp.status})`);
  } catch (err) {
    return showError(err.message);
  }

  const badge = document.getElementById("badge");
  badge.textContent = data.verdict;
  badge.className = "badge " + data.verdict.toLowerCase();
  const direction = data.direction ||
    (data.percent_change_7d > 0 ? "UP" : data.percent_change_7d < 0 ? "DOWN" : "FLAT");
  const label = data.verdict_label || (data.verdict === "REAL"
    ? (direction === "DOWN" ? "Genuine decline" : direction === "UP" ? "Genuine rise" : "Genuine move")
    : data.verdict === "HYPE"
      ? (direction === "DOWN" ? "Hype collapse" : direction === "UP" ? "Hype pump" : "Hype move")
      : "Unclear — not enough evidence to call it");
  document.getElementById("verdict-line").textContent =
    `${data.name} (${data.symbol}): ${label} — ` +
    `${data.score_out_of_12 ?? data.total}/12 on the six criteria.`;
  const explainer = document.getElementById("explainer");
  explainer.textContent = data.explainer || "";
  explainer.hidden = !data.explainer;
  const note = document.getElementById("note");
  if (data.note) { note.textContent = data.note; note.hidden = false; } else { note.hidden = true; }

  document.getElementById("price").textContent = fmtUsd(data.price);
  document.getElementById("p24").textContent = fmtPct(data.percent_change_24h);
  document.getElementById("p7").textContent = fmtPct(data.percent_change_7d);
  document.getElementById("vol").textContent = fmtUsd(data.volume_24h);
  document.getElementById("volchg").textContent = fmtPct(data.volume_change_24h);
  document.getElementById("mcap").textContent = fmtUsd(data.market_cap);
  document.getElementById("rank").textContent = data.cmc_rank == null ? "—" : "#" + data.cmc_rank;
  document.getElementById("source").textContent = data.source === "mock" ? "Mock demo data — not real market data" : "CoinMarketCap API (live)";
  document.getElementById("updated").textContent = data.last_updated || "—";
  document.getElementById("total").textContent = data.total;

  const list = document.getElementById("criteria");
  list.innerHTML = "";
  for (const c of data.criteria) {
    const li = document.createElement("li");
    li.textContent = `${c.name.replaceAll("_", " ")}: ${c.score}/2 — ${c.reason}`;
    list.appendChild(li);
  }
  document.getElementById("judge-line").textContent =
    data.judge === "gemini"
      ? `Judged by Gemini (${data.model}).`
      : "Judged by the deterministic scorer (same rules, no Gemini call).";
  const ev = document.getElementById("evidence");
  if (data.evidence && data.evidence.length) {
    ev.textContent = data.evidence.map((call) =>
      `${call.endpoint} — HTTP ${call.http_status}, ${call.credit_count} credits, ${call.timestamp}`).join(" | ");
  } else {
    ev.textContent = "No live API call for this check (mock data).";
  }
  result.hidden = false;
  loadNews(data);
});

const newsSection = document.getElementById("news");
let newsSeq = 0;

function hideNews() {
  newsSeq++;  // invalidate any in-flight news fetch so it cannot repopulate the list
  const status = document.getElementById("news-status");
  newsSection.hidden = true;
  document.getElementById("news-list").innerHTML = "";
  status.hidden = true;
  status.textContent = "";
}

async function loadNews(data) {
  const seq = ++newsSeq;
  const list = document.getElementById("news-list");
  const status = document.getElementById("news-status");
  if (data.source !== "cmc") { hideNews(); return; }  // mock mode: no news at all
  newsSection.hidden = false;
  list.innerHTML = "";
  status.hidden = false;
  status.textContent = "Loading real headlines…";
  try {
    const resp = await fetch(`/api/news?symbol=${encodeURIComponent(data.symbol)}` +
      `&name=${encodeURIComponent(data.name)}` +
      `&p24=${encodeURIComponent(data.percent_change_24h ?? "")}` +
      `&p7=${encodeURIComponent(data.percent_change_7d ?? "")}`);
    const payload = await resp.json();
    if (seq !== newsSeq) return;  // a newer check (or a mock toggle) has started
    if (!resp.ok || payload.error) throw new Error(payload.error || `News request failed (${resp.status})`);
    if (!payload.headlines.length) {
      status.textContent = payload.note || "No recent news found for this token";
      return;
    }
    status.hidden = true;
    for (const h of payload.headlines) {
      const li = document.createElement("li");
      const a = document.createElement("a");
      a.href = h.url;
      a.target = "_blank";
      a.rel = "noopener noreferrer";
      a.textContent = h.title;  // verbatim, never rewritten
      const meta = document.createElement("span");
      meta.className = "news-meta";
      const date = h.published
        ? new Date(h.published).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" })
        : "";
      const age = Number.isFinite(h.age_days)
        ? (h.age_days === 0 ? "today" : h.age_days === 1 ? "1 day ago" : `${h.age_days} days ago`)
        : "";
      meta.textContent = h.source + (date ? " · " + date : "") + (age ? " · " + age : "");
      li.appendChild(a);
      li.appendChild(meta);
      if (h.rating) {
        const rating = document.createElement("span");
        rating.className = "news-rating " + h.rating.toLowerCase();
        rating.textContent = "likely " + h.rating;
        li.appendChild(rating);
        const reason = document.createElement("span");
        reason.className = "news-reason";
        reason.textContent = h.rating_reason || "";
        li.appendChild(reason);
      }
      list.appendChild(li);
    }
    if (payload.rating_note) {
      status.hidden = false;
      status.textContent = payload.rating_note;
    }
  } catch (err) {
    if (seq !== newsSeq) return;
    status.hidden = false;
    status.textContent = "News unavailable — live headlines could not be fetched.";
  }
}

function renderBacktest(result, summaryId, tableId, limitsId, sectionId) {
  const acc = result.accuracy;
  document.getElementById(summaryId).textContent =
    `n=${acc.n} (${acc.held} held, ${acc.retraced} retraced) — decided accuracy ${fmtAcc(acc.decided_accuracy)} ` +
    `(${acc.correct}/${acc.decided} decided, ${acc.abstentions} abstentions) · overall ${fmtAcc(acc.overall_accuracy)} · ` +
    `REAL precision ${fmtAcc(acc.real_precision)} (${acc.real_calls} calls) · HYPE accuracy ${fmtAcc(acc.hype_accuracy)} (${acc.hype_calls} calls) · ` +
    `baselines: always REAL ${fmtAcc(acc.baselines.always_real)}, always HYPE ${fmtAcc(acc.baselines.always_hype)}, random (expected) ${fmtAcc(acc.baselines.random_expected)}.`;
  const tbody = document.querySelector(`#${tableId} tbody`);
  tbody.innerHTML = "";
  for (const row of result.events) {
    const tr = document.createElement("tr");
    const mark = row.correct === true ? "correct" : (row.correct === false ? "wrong" : "abstain");
    tr.innerHTML = `<td>${row.event_date}</td><td>${row.symbol}</td><td>${row.verdict} ${row.total}/12</td>` +
      `<td>${row.outcome} (${row.outcome_7d_pct >= 0 ? "+" : ""}${row.outcome_7d_pct.toFixed(1)}%)</td><td>${mark}</td>`;
    tbody.appendChild(tr);
  }
  document.getElementById(limitsId).textContent = result.limits;
  document.getElementById(sectionId).hidden = false;
}

const LIVE_REGIME_ERROR = "Live regime unavailable — tick mock data to see demo regime";

let regimeSeq = 0;

async function loadRegime() {
  const seq = ++regimeSeq;
  const line = document.getElementById("regime-line");
  const mock = mockBox.checked;
  line.textContent = "Loading…";
  try {
    const resp = await fetch("/api/regime" + (mock ? "?mock=1" : ""));
    const data = await resp.json();
    if (seq !== regimeSeq) return;
    if (!resp.ok || data.error) {
      line.textContent = mock ? "Regime data unavailable." : LIVE_REGIME_ERROR;
      return;
    }
    line.textContent = data.source === "mock"
      ? `Mock regime data — BTC dominance ${data.btc_dominance}%, total market cap ${fmtUsd(data.total_market_cap_usd)}, Fear & Greed ${data.fear_and_greed} (${data.fear_and_greed_label}).`
      : `BTC dominance ${data.btc_dominance}%, total market cap ${fmtUsd(data.total_market_cap_usd)}, Fear & Greed ${data.fear_and_greed} (${data.fear_and_greed_label}).`;
  } catch (err) {
    if (seq !== regimeSeq) return;
    line.textContent = mock ? "Regime data unavailable." : LIVE_REGIME_ERROR;
  }
}

function renderLiveBacktest(data) {
  const events = data.live || [];
  const summary = document.getElementById("live-summary");
  const table = document.getElementById("live-table");
  const note = document.getElementById("live-note");
  const tbody = table.querySelector("tbody");
  tbody.innerHTML = "";
  if (!events.length) {
    summary.textContent = "";
    table.hidden = true;
    note.hidden = false;
    note.textContent = data.live_note ||
      "No live backtest events yet — run python3 scripts/run_backtest.py --live <SYMBOL> --date <YYYY-MM-DD>.";
    return;
  }
  const judges = [...new Set(events.map((e) => e.judge))].join(", ");
  summary.textContent = `n=${events.length} live CMC historical event(s) — judge: ${judges}. ` +
    "Real market data from CoinMarketCap; small-n evidence, not a proof.";
  note.hidden = true;
  for (const e of events) {
    const tr = document.createElement("tr");
    const mark = e.correct === true ? "correct" : (e.correct === false ? "wrong" : "abstain");
    const pct = `${e.outcome_7d_pct >= 0 ? "+" : ""}${Number(e.outcome_7d_pct).toFixed(1)}%`;
    tr.innerHTML = `<td>${e.event_date}</td><td>${e.symbol}</td><td>${e.verdict} ${e.total}/12</td>` +
      `<td>${e.outcome} (${pct})</td><td>${mark}</td><td>${e.judge}</td><td>${e.snapshot_last_updated}</td>`;
    tbody.appendChild(tr);
  }
  table.hidden = false;
}

let backtestSeq = 0;

async function loadBacktest() {
  const seq = ++backtestSeq;
  const loading = document.getElementById("backtest-loading");
  const heading = document.getElementById("backtest-heading");
  const sub = document.getElementById("backtest-sub");
  const demo = document.getElementById("backtest-demo");
  const live = document.getElementById("backtest-live");
  const mock = mockBox.checked;
  loading.hidden = false;
  loading.textContent = "Loading backtest…";
  demo.hidden = true;
  live.hidden = true;
  try {
    const resp = await fetch("/api/backtest" + (mock ? "" : "?mode=live"));
    const data = await resp.json();
    if (seq !== backtestSeq) return;
    loading.hidden = true;
    if (mock) {
      heading.hidden = false;
      heading.textContent = "Demo backtest — mock events, not real market history";
      sub.hidden = false;
      demo.hidden = false;
      renderBacktest(data.deterministic, "det-summary", "det-table", "det-limits", "backtest-det");
      if (data.gemini) {
        renderBacktest(data.gemini, "gem-summary", "gem-table", "gem-limits", "backtest-gem");
      } else if (data.gemini_note) {
        const note = document.getElementById("backtest-gem-note");
        note.textContent = data.gemini_note;
        note.hidden = false;
      }
    } else {
      heading.hidden = true;
      sub.hidden = true;
      live.hidden = false;
      renderLiveBacktest(data);
    }
  } catch (err) {
    if (seq !== backtestSeq) return;
    loading.hidden = false;
    loading.textContent = "Backtest unavailable.";
  }
}

mockBox.addEventListener("change", () => {
  hideNews();  // stale live headlines or any mock state must not survive a toggle
  loadRegime();
  loadBacktest();
});

loadRegime();
loadBacktest();
