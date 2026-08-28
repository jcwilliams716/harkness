import React, { useState, useMemo, useCallback } from "react";
import {
  LineChart, Line, XAxis, YAxis, CartesianGrid, Tooltip,
  ResponsiveContainer, ReferenceLine,
} from "recharts";

/* ---------- palette ---------- */
const C = {
  bg: "#EEF1F4",        // app background
  panel: "#FFFFFF",     // cards
  soft: "#F5F8FA",      // subtle fill / inactive segment
  grid: "#E7ECEF",      // chart gridlines
  ink: "#0F1B22",       // primary text
  mute: "#5E7079",      // secondary text
  faint: "#93A1A8",     // tertiary text
  line: "#E2E8EC",      // borders
  oxide: "#B23A2E",     // risk / negative
  deep: "#1F5A73",      // primary accent
  deepSoft: "#E7EEF2",  // accent tint
  gain: "#2F6B4F",      // positive
  warnBg: "#FBF4F1",
};
const SHADOW = "0 1px 2px rgba(15,27,34,.05), 0 1px 3px rgba(15,27,34,.04)";
const MONO = 'ui-monospace, "SF Mono", "JetBrains Mono", Menlo, monospace';
const SANS = 'Inter, "Helvetica Neue", system-ui, sans-serif';

/* ---------- black-scholes ---------- */
const ncdf = (x) => {
  const a = [0.31938153, -0.356563782, 1.781477937, -1.821255978, 1.330274429];
  const L = Math.abs(x), k = 1 / (1 + 0.2316419 * L);
  let s = 0, kp = k;
  for (let i = 0; i < 5; i++) { s += a[i] * kp; kp *= k; }
  const w = 1 - (Math.exp(-L * L / 2) / Math.sqrt(2 * Math.PI)) * s;
  return x < 0 ? 1 - w : w;
};

function bs(S, K, T, sigma, r, type) {
  if (T <= 0 || sigma <= 0 || S <= 0 || K <= 0) {
    const iv = type === "call" ? Math.max(S - K, 0) : Math.max(K - S, 0);
    return { price: iv, delta: type === "call" ? (S > K ? 1 : 0) : (S < K ? -1 : 0) };
  }
  const vt = sigma * Math.sqrt(T);
  const d1 = (Math.log(S / K) + (r + sigma * sigma / 2) * T) / vt;
  const d2 = d1 - vt;
  const df = Math.exp(-r * T);
  if (type === "call") {
    return { price: S * ncdf(d1) - K * df * ncdf(d2), delta: ncdf(d1) };
  }
  return { price: K * df * ncdf(-d2) - S * ncdf(-d1), delta: -ncdf(-d1) };
}

const intrinsic = (S, K, t) => (t === "call" ? Math.max(S - K, 0) : Math.max(K - S, 0));

/* ---------- strategies ---------- */
const STRATS = {
  protective_put: {
    name: "Protective put",
    what: "Buy puts against the shares. Sets a hard floor, keeps every dollar of upside.",
    when: "You want to hold through a catalyst but cannot take the downside.",
    cost: "Full premium, paid up front, gone if nothing happens.",
    legs: (p) => [{ type: "put", K: p.kPut, qty: 1, dir: 1 }],
    solvable: true,
  },
  collar: {
    name: "Collar",
    what: "Buy a put, sell a call above spot to pay for it. Often near zero net cost.",
    when: "You accept a ceiling on upside in exchange for cheap or free downside.",
    cost: "Little or no cash. You forfeit gains above the call strike.",
    legs: (p) => [
      { type: "put", K: p.kPut, qty: 1, dir: 1 },
      { type: "call", K: p.kCall, qty: 1, dir: -1 },
    ],
    solvable: true,
  },
  put_spread: {
    name: "Put spread",
    what: "Buy a put, sell a lower one. Protection over a defined band, at a fraction of the cost.",
    when: "You expect a normal drawdown, not a collapse.",
    cost: "Cheap, but protection stops at the lower strike.",
    legs: (p) => [
      { type: "put", K: p.kPut, qty: 1, dir: 1 },
      { type: "put", K: p.kPutLow, qty: 1, dir: -1 },
    ],
    solvable: true,
  },
  stock_replacement: {
    name: "Stock replacement",
    what: "Sell the shares. Buy calls with part of the proceeds. Same upside, capped loss.",
    when: "The concentration itself is the problem, not just the next print.",
    cost: "The premium is your entire downside. You give up the first few points of upside.",
    legs: () => [],
    solvable: false,
  },
  covered_call: {
    name: "Covered call",
    what: "Sell calls against the shares. Collects premium, caps upside.",
    when: "You are neutral and want income. This is not a hedge.",
    cost: "Buffer is limited to the premium collected. Downside is otherwise untouched.",
    legs: (p) => [{ type: "call", K: p.kCall, qty: 1, dir: -1 }],
    solvable: true,
  },
  index_put: {
    name: "Index put (QQQ)",
    what: "Buy index puts sized on beta. Hedges market risk only.",
    when: "You are worried about a broad drawdown, not company news.",
    cost: "Pays nothing when the stock moves on its own. Set the idiosyncratic slider and watch.",
    legs: () => [],
    solvable: true,
  },
};

/* ---------- formatters ---------- */
const usd = (n) => (n < 0 ? "-" : "") + "$" + Math.abs(n).toLocaleString(undefined, { maximumFractionDigits: 0 });
const usdC = (n) => (n < 0 ? "-" : "") + "$" + Math.abs(n).toFixed(2);
const pct = (n) => (n * 100).toFixed(1) + "%";
const toneColor = (tone) => (tone === "bad" ? C.oxide : tone === "good" ? C.gain : C.ink);

/* Optional backend for the "Pull last price" button. See fetchQuote below. */
const QUOTE_ENDPOINT = import.meta.env?.VITE_QUOTE_ENDPOINT || "";

/* ---------- ui atoms ---------- */
const Eyebrow = ({ children, style }) => (
  <div style={{ fontSize: 10, letterSpacing: "0.12em", textTransform: "uppercase",
    color: C.faint, fontFamily: SANS, fontWeight: 600, ...style }}>{children}</div>
);

const Card = ({ title, note, right, pad = 16, children, style }) => (
  <section style={{ background: C.panel, border: `1px solid ${C.line}`, borderRadius: 12,
    boxShadow: SHADOW, marginBottom: 16, ...style }}>
    {(title || right) && (
      <header style={{ display: "flex", alignItems: "center", justifyContent: "space-between",
        gap: 10, padding: "12px 16px", borderBottom: `1px solid ${C.line}` }}>
        <div style={{ display: "flex", alignItems: "baseline", gap: 10 }}>
          <h2 style={{ margin: 0, fontSize: 11.5, letterSpacing: "0.13em", textTransform: "uppercase",
            fontFamily: SANS, fontWeight: 700, color: C.ink }}>{title}</h2>
          {note && <span style={{ fontSize: 10.5, color: C.faint, fontFamily: MONO }}>{note}</span>}
        </div>
        {right}
      </header>
    )}
    <div style={{ padding: pad }}>{children}</div>
  </section>
);

const Kpi = ({ label, value, sub, tone, accent }) => (
  <div style={{ background: C.panel, border: `1px solid ${C.line}`, borderRadius: 12,
    boxShadow: SHADOW, padding: "12px 14px", position: "relative", overflow: "hidden" }}>
    <div style={{ position: "absolute", left: 0, top: 0, bottom: 0, width: 3,
      background: accent || "transparent" }} />
    <Eyebrow style={{ marginBottom: 6 }}>{label}</Eyebrow>
    <div style={{ fontFamily: MONO, fontSize: 22, fontWeight: 600, lineHeight: 1.05, color: toneColor(tone) }}>{value}</div>
    {sub && <div style={{ fontFamily: MONO, fontSize: 10.5, color: C.mute, marginTop: 4 }}>{sub}</div>}
  </div>
);

const Stat = ({ label, value, tone }) => (
  <div style={{ padding: "10px 12px", background: C.soft, border: `1px solid ${C.line}`, borderRadius: 8 }}>
    <Eyebrow style={{ fontSize: 9, marginBottom: 4 }}>{label}</Eyebrow>
    <div style={{ fontFamily: MONO, fontSize: 16, fontWeight: 500, color: toneColor(tone) }}>{value}</div>
  </div>
);

const Field = ({ label, value, onChange, prefix, suffix, step = "any", hint }) => (
  <label style={{ display: "block", marginBottom: 12 }}>
    <Eyebrow style={{ marginBottom: 5 }}>{label}</Eyebrow>
    <div className="hd-inputwrap" style={{ display: "flex", alignItems: "center", background: "#fff",
      border: `1px solid ${C.line}`, borderRadius: 8 }}>
      {prefix && <span style={{ padding: "0 2px 0 9px", color: C.faint, fontFamily: MONO, fontSize: 12 }}>{prefix}</span>}
      <input type="number" step={step} value={value}
        onChange={(e) => onChange(e.target.value === "" ? "" : parseFloat(e.target.value))}
        style={{ flex: 1, minWidth: 0, border: "none", outline: "none", background: "transparent",
          padding: "8px 8px", fontFamily: MONO, fontSize: 14, color: C.ink }} />
      {suffix && <span style={{ padding: "0 9px", color: C.faint, fontFamily: MONO, fontSize: 12 }}>{suffix}</span>}
    </div>
    {hint && <div style={{ fontSize: 10.5, color: C.mute, fontFamily: MONO, marginTop: 4 }}>{hint}</div>}
  </label>
);

const SliderRow = ({ label, value, display, sub, min, max, step, onChange, color = C.deep, disabled }) => (
  <div>
    <div style={{ display: "flex", alignItems: "baseline", justifyContent: "space-between", marginBottom: 6 }}>
      <Eyebrow>{label}</Eyebrow>
      <span style={{ fontFamily: MONO, fontSize: 18, color: C.ink, opacity: disabled ? 0.4 : 1 }}>{display}</span>
    </div>
    <input type="range" min={min} max={max} step={step} value={value} disabled={disabled}
      onChange={(e) => onChange(+e.target.value)}
      style={{ width: "100%", accentColor: color, opacity: disabled ? 0.4 : 1 }} />
    {sub && <div style={{ fontFamily: MONO, fontSize: 11, color: C.mute, marginTop: 2 }}>{sub}</div>}
  </div>
);

/* ---------- main ---------- */
export default function HedgeDesk() {
  const [ticker, setTicker] = useState("PL");
  const [spot, setSpot] = useState(21.55);
  const [basis, setBasis] = useState(23.0);
  const [mv, setMv] = useState(10000000);
  const [iv, setIv] = useState(80);
  const [days, setDays] = useState(22);
  const [rate, setRate] = useState(4.0);

  const [strat, setStrat] = useState("protective_put");
  const [kPut, setKPut] = useState(19);
  const [kPutLow, setKPutLow] = useState(15);
  const [kCall, setKCall] = useState(27);
  const [contracts, setContracts] = useState(0);
  const [manualQty, setManualQty] = useState(false);
  const [target, setTarget] = useState(50);
  const [stress, setStress] = useState(-30);

  // index leg
  const [qSpot, setQSpot] = useState(718.5);
  const [qStrike, setQStrike] = useState(700);
  const [qIv, setQIv] = useState(17.5);
  const [beta, setBeta] = useState(2.24);
  const [idio, setIdio] = useState(60);

  // replacement
  const [replPct, setReplPct] = useState(20);
  const [kRepl, setKRepl] = useState(22);

  const [fetching, setFetching] = useState(false);
  const [quoteNote, setQuoteNote] = useState("");

  const T = Math.max(days, 0) / 365;
  const sig = iv / 100;
  const r = rate / 100;
  const shares = spot > 0 ? mv / spot : 0;
  const fullContracts = shares / 100;
  const stressPx = spot * (1 + stress / 100);
  const S = STRATS[strat];

  /* premium and payoff per contract (100 shares) */
  const perContract = useCallback((priceAtExpiry) => {
    if (strat === "index_put") {
      const rPl = priceAtExpiry / spot - 1;
      const qRet = beta > 0 ? (rPl * (1 - idio / 100)) / beta : 0;
      const qEnd = qSpot * (1 + qRet);
      const prem = bs(qSpot, qStrike, T, qIv / 100, r, "put").price * 100;
      return { prem, payoff: intrinsic(qEnd, qStrike, "put") * 100 };
    }
    const legs = S.legs({ kPut, kPutLow, kCall });
    let prem = 0, payoff = 0;
    for (const l of legs) {
      const p = bs(spot, l.K, T, sig, r, l.type).price;
      prem += l.dir * l.qty * p * 100;
      payoff += l.dir * l.qty * intrinsic(priceAtExpiry, l.K, l.type) * 100;
    }
    return { prem, payoff };
  }, [strat, S, kPut, kPutLow, kCall, spot, T, sig, r, qSpot, qStrike, qIv, beta, idio]);

  const premPer = perContract(spot).prem;

  /* solve contracts for target coverage at the stress price */
  const solved = useMemo(() => {
    if (!S.solvable) return 0;
    const loss = shares * (stressPx - spot);
    if (loss >= 0) return 0;
    const { prem, payoff } = perContract(stressPx);
    const net = payoff - prem;
    if (net <= 0) return null;
    return ((target / 100) * -loss) / net;
  }, [S.solvable, shares, stressPx, spot, perContract, target]);

  const qty = manualQty ? contracts : (solved ?? 0);

  /* payoff curve */
  const data = useMemo(() => {
    const lo = spot * 0.4, hi = spot * 1.8, pts = [];
    for (let i = 0; i <= 90; i++) {
      const px = lo + ((hi - lo) * i) / 90;
      const unh = shares * (px - spot);
      let hed;
      if (strat === "stock_replacement") {
        const proceeds = shares * spot;
        const cPrice = bs(spot, kRepl, T, sig, r, "call").price;
        const spend = proceeds * (replPct / 100);
        const n = cPrice > 0 ? spend / (cPrice * 100) : 0;
        hed = n * intrinsic(px, kRepl, "call") * 100 - spend;
      } else {
        const { prem, payoff } = perContract(px);
        hed = unh + qty * (payoff - prem);
      }
      pts.push({ px: +px.toFixed(2), unh: Math.round(unh), hed: Math.round(hed) });
    }
    return pts;
  }, [spot, shares, strat, qty, perContract, kRepl, replPct, T, sig, r]);

  /* metrics */
  const M = useMemo(() => {
    const loss = shares * (stressPx - spot);
    let netCost, hedgedAtStress, coverage, floorPx = null, maxLoss;
    if (strat === "stock_replacement") {
      const proceeds = shares * spot;
      const spend = proceeds * (replPct / 100);
      const cPrice = bs(spot, kRepl, T, sig, r, "call").price;
      const n = cPrice > 0 ? spend / (cPrice * 100) : 0;
      netCost = spend;
      hedgedAtStress = n * intrinsic(stressPx, kRepl, "call") * 100 - spend;
      coverage = loss < 0 ? (hedgedAtStress - loss) / -loss : 0;
      maxLoss = -spend;
    } else {
      netCost = qty * premPer;
      const { prem, payoff } = perContract(stressPx);
      hedgedAtStress = loss + qty * (payoff - prem);
      coverage = loss < 0 ? (hedgedAtStress - loss) / -loss : 0;
      maxLoss = Math.min(...data.map((d) => d.hed));
      if (strat === "protective_put" || strat === "collar") {
        const cov = qty / (fullContracts || 1);
        if (cov > 0.98) floorPx = kPut;
      }
    }
    const costOfNav = mv > 0 ? netCost / mv : 0;
    return { netCost, coverage, maxLoss, floorPx, costOfNav, loss, hedgedAtStress };
  }, [shares, stressPx, spot, strat, qty, premPer, perContract, data, kPut,
      fullContracts, mv, replPct, kRepl, T, sig, r]);

  /* live quote.
   * Set VITE_QUOTE_ENDPOINT to your own backend (recommended): it receives
   * { ticker } and must return { underlying, qqq, asof }. Keep any API keys on
   * that server — never in the browser. If the var is unset, we fall back to a
   * direct Anthropic call, which is dev/demo only: browsers block
   * api.anthropic.com via CORS and you should not ship a key to the client.
   * Either way, if it fails you can just type the prices in by hand. */
  const fetchQuote = async () => {
    setFetching(true); setQuoteNote("");
    try {
      let j;
      if (QUOTE_ENDPOINT) {
        const res = await fetch(QUOTE_ENDPOINT, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ ticker }),
        });
        j = await res.json();
      } else {
        const res = await fetch("https://api.anthropic.com/v1/messages", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            model: "claude-sonnet-4-6",
            max_tokens: 1000,
            messages: [{ role: "user", content:
              `Search the web for the most recent share price of ${ticker} and of QQQ. Reply with ONLY this JSON, no prose, no markdown fences: {"underlying":<number>,"qqq":<number>,"asof":"<date and whether delayed>"}` }],
            tools: [{ type: "web_search_20250305", name: "web_search" }],
          }),
        });
        const d = await res.json();
        const txt = d.content.filter((b) => b.type === "text").map((b) => b.text).join("");
        j = JSON.parse(txt.replace(/```json|```/g, "").trim());
      }
      if (j.underlying > 0) setSpot(j.underlying);
      if (j.qqq > 0) { setQSpot(j.qqq); setQStrike(Math.round(j.qqq * 0.975 / 5) * 5); }
      setQuoteNote(`${j.asof || "quote"} · quote only, option prices are modeled`);
    } catch {
      setQuoteNote("Could not read a quote. Enter the price manually.");
    }
    setFetching(false);
  };

  const bump = strat === "index_put"
    ? [{ l: "QQQ spot", v: qSpot, s: setQSpot, st: 0.01 },
       { l: "QQQ strike", v: qStrike, s: setQStrike, st: 5 },
       { l: "QQQ IV", v: qIv, s: setQIv, st: 0.5, suf: "%" }]
    : [];

  const coverageNow = manualQty ? M.coverage : target / 100;

  return (
    <div style={{ background: C.bg, color: C.ink, fontFamily: SANS, minHeight: "100vh", padding: "20px 20px 40px" }}>
      <div style={{ maxWidth: 1220, margin: "0 auto" }}>

        {/* -------- top bar -------- */}
        <header style={{ display: "flex", alignItems: "center", justifyContent: "space-between",
          gap: 16, flexWrap: "wrap", background: C.panel, border: `1px solid ${C.line}`,
          borderRadius: 12, boxShadow: SHADOW, padding: "14px 18px", marginBottom: 16 }}>
          <div style={{ display: "flex", alignItems: "center", gap: 14 }}>
            <div style={{ width: 38, height: 38, borderRadius: 10, background: C.deep, color: "#fff",
              display: "grid", placeItems: "center", fontFamily: MONO, fontWeight: 700, fontSize: 16 }}>H</div>
            <div>
              <Eyebrow style={{ color: C.oxide }}>Single-name hedge desk</Eyebrow>
              <h1 style={{ margin: "1px 0 0", fontSize: 22, fontWeight: 600, letterSpacing: "-0.01em" }}>
                HedgeDesk
              </h1>
            </div>
          </div>
          <div style={{ display: "flex", alignItems: "flex-end", gap: 12, flexWrap: "wrap" }}>
            <div>
              <Eyebrow style={{ marginBottom: 5 }}>Ticker</Eyebrow>
              <input value={ticker} onChange={(e) => setTicker(e.target.value.toUpperCase())}
                style={{ width: 96, boxSizing: "border-box", border: `1px solid ${C.line}`, borderRadius: 8,
                  padding: "8px 10px", fontFamily: MONO, fontSize: 15, fontWeight: 600, background: "#fff", color: C.ink }} />
            </div>
            <button onClick={fetchQuote} disabled={fetching}
              style={{ padding: "9px 16px", background: fetching ? C.mute : C.deep, color: "#fff",
                border: "none", borderRadius: 8, fontSize: 11, letterSpacing: "0.06em", fontWeight: 600,
                textTransform: "uppercase", cursor: fetching ? "wait" : "pointer", fontFamily: SANS }}>
              {fetching ? "Reading…" : "Pull last price"}
            </button>
          </div>
        </header>

        {quoteNote && (
          <div style={{ fontSize: 11, color: C.mute, fontFamily: MONO, margin: "-4px 2px 12px" }}>{quoteNote}</div>
        )}

        {/* -------- KPI strip -------- */}
        <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(158px, 1fr))",
          gap: 12, marginBottom: 18 }}>
          <Kpi label="Position value" value={usd(mv)} sub={`${Math.round(shares).toLocaleString()} sh`} accent={C.deep} />
          <Kpi label="Spot" value={usdC(spot)} sub={`${pct(spot / basis - 1)} vs basis`} />
          <Kpi label={`Unhedged @ ${stress}%`} value={usd(M.loss)} tone="bad" sub={usdC(stressPx)} accent={C.oxide} />
          <Kpi label={`Hedged @ ${stress}%`} value={usd(M.hedgedAtStress)}
            tone={M.hedgedAtStress < 0 ? "bad" : "good"} sub={`avoids ${usd(M.hedgedAtStress - M.loss)}`} />
          <Kpi label="Coverage" value={pct(coverageNow)} accent={C.deep}
            sub={S.solvable ? "at stress price" : "sized by spend"} />
          <Kpi label="Net premium" value={usd(M.netCost)} tone={M.netCost > 0 ? "bad" : "good"}
            sub={`${pct(M.costOfNav)} of NAV`} />
        </div>

        {/* -------- body grid -------- */}
        <div className="hd-grid" style={{ display: "grid", gridTemplateColumns: "320px 1fr", gap: 18, alignItems: "start" }}>

          {/* -------- left rail -------- */}
          <div className="hd-rail">
            <Card title="Position">
              <Field label="Position value" value={mv} onChange={setMv} prefix="$" step="100000" />
              <Field label="Spot" value={spot} onChange={setSpot} prefix="$" step="0.01"
                hint={`${Math.round(shares).toLocaleString()} sh · ${fullContracts.toFixed(0)} contracts full size`} />
              <Field label="Cost basis" value={basis} onChange={setBasis} prefix="$" step="0.01"
                hint={`${pct(spot / basis - 1)} vs basis`} />
            </Card>

            <Card title="Contract terms">
              <Field label="Implied vol" value={iv} onChange={setIv} suffix="%" step="1" />
              <Field label="Days to expiry" value={days} onChange={setDays} suffix="d" step="1" />
              <Field label="Risk-free rate" value={rate} onChange={setRate} suffix="%" step="0.1" />
            </Card>

            <Card title="Stress case">
              <SliderRow label="Underlying move" value={stress} display={`${stress}%`}
                min={-70} max={-5} step={1} onChange={setStress} color={C.oxide}
                sub={`${usdC(stressPx)} · unhedged ${usd(M.loss)}`} />
            </Card>
          </div>

          {/* -------- right -------- */}
          <div>
            <Card title="Structure">
              <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(210px, 1fr))", gap: 10 }}>
                {Object.entries(STRATS).map(([k, s]) => {
                  const on = k === strat;
                  return (
                    <button key={k} onClick={() => setStrat(k)}
                      style={{ textAlign: "left", padding: "11px 12px", cursor: "pointer", borderRadius: 10,
                        background: on ? C.deep : C.soft, color: on ? "#fff" : C.ink,
                        border: `1px solid ${on ? C.deep : C.line}`, transition: "all .12s ease" }}>
                      <div style={{ display: "flex", alignItems: "center", gap: 6, marginBottom: 5 }}>
                        <span style={{ fontSize: 12.5, fontWeight: 600 }}>{s.name}</span>
                        {!s.solvable && (
                          <span style={{ fontSize: 8.5, letterSpacing: "0.06em", textTransform: "uppercase",
                            padding: "1px 5px", borderRadius: 999, fontWeight: 700,
                            background: on ? "rgba(255,255,255,.16)" : C.warnBg, color: on ? "#fff" : C.oxide }}>spend</span>
                        )}
                      </div>
                      <div style={{ fontSize: 10.5, lineHeight: 1.5, color: on ? "#CBD8DE" : C.mute }}>{s.what}</div>
                    </button>
                  );
                })}
              </div>
              <div style={{ marginTop: 12, padding: "10px 12px", background: C.deepSoft,
                borderLeft: `3px solid ${C.deep}`, borderRadius: 6, fontSize: 11.5, lineHeight: 1.6 }}>
                <strong>Use it when</strong> {S.when}<br />
                <strong>What it costs</strong> {S.cost}
              </div>
            </Card>

            <Card title="Legs">
              <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(150px, 1fr))", gap: 12 }}>
                {strat === "stock_replacement" ? (
                  <>
                    <Field label="Call strike" value={kRepl} onChange={setKRepl} prefix="$" step="0.5" />
                    <Field label="Proceeds spent" value={replPct} onChange={setReplPct} suffix="%" step="1"
                      hint={`${usd(mv * replPct / 100)} at risk`} />
                  </>
                ) : strat === "index_put" ? (
                  <>
                    {bump.map((b) => (
                      <Field key={b.l} label={b.l} value={b.v} onChange={b.s} step={b.st} suffix={b.suf} />
                    ))}
                    <Field label="Beta to QQQ" value={beta} onChange={setBeta} step="0.01" />
                  </>
                ) : (
                  <>
                    {["protective_put", "collar", "put_spread"].includes(strat) &&
                      <Field label="Put strike" value={kPut} onChange={setKPut} prefix="$" step="0.5"
                        hint={`${pct(kPut / spot - 1)} · ${usdC(bs(spot, kPut, T, sig, r, "put").price)}`} />}
                    {strat === "put_spread" &&
                      <Field label="Short put" value={kPutLow} onChange={setKPutLow} prefix="$" step="0.5"
                        hint={`${pct(kPutLow / spot - 1)} · ${usdC(bs(spot, kPutLow, T, sig, r, "put").price)}`} />}
                    {["collar", "covered_call"].includes(strat) &&
                      <Field label="Call strike" value={kCall} onChange={setKCall} prefix="$" step="0.5"
                        hint={`${pct(kCall / spot - 1)} · ${usdC(bs(spot, kCall, T, sig, r, "call").price)}`} />}
                  </>
                )}
              </div>

              {strat === "index_put" && (
                <div style={{ marginTop: 14, padding: "12px 13px", background: C.soft, border: `1px solid ${C.line}`, borderRadius: 8 }}>
                  <SliderRow label="Share of the move that is company-specific" value={idio} display={`${idio}%`}
                    min={0} max={100} step={5} onChange={setIdio} color={C.oxide} />
                  <div style={{ fontSize: 11, color: C.mute, lineHeight: 1.55, marginTop: 8 }}>
                    At 0% the whole drop is the market and the index put tracks it. At 100% the index
                    does not move and the put expires worthless. An after-close earnings gap is 100%.
                  </div>
                </div>
              )}
            </Card>

            <Card title="Sizing" note={S.solvable ? "solver on" : "sized by proceeds spent"}>
              {S.solvable ? (
                <>
                  <div style={{ display: "flex", gap: 18, alignItems: "flex-end", flexWrap: "wrap" }}>
                    <div style={{ flex: "1 1 260px" }}>
                      <SliderRow label={`Target coverage at ${stress}%`} value={target}
                        display={manualQty ? pct(M.coverage) : target + "%"} min={0} max={100} step={5}
                        onChange={setTarget} color={C.deep} disabled={manualQty} />
                      <div style={{ display: "flex", justifyContent: "space-between", fontSize: 10, color: C.faint, fontFamily: MONO, marginTop: 2 }}>
                        <span>0</span><span>50</span><span>100%</span>
                      </div>
                    </div>
                  </div>

                  <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(140px, 1fr))", gap: 8, marginTop: 14 }}>
                    <Stat label="Contracts" value={solved === null ? "n/a" : Math.round(qty).toLocaleString()} />
                    <Stat label="Vs full size" value={solved === null ? "—" : pct(qty / (fullContracts || 1))} />
                    <Stat label="Premium" value={usd(M.netCost)} tone={M.netCost > 0 ? "bad" : "good"} />
                    <Stat label="Cost of position" value={pct(M.costOfNav)} tone={M.costOfNav > 0.02 ? "bad" : undefined} />
                  </div>

                  {solved === null && (
                    <div style={{ marginTop: 10, padding: "9px 12px", background: C.warnBg,
                      borderLeft: `3px solid ${C.oxide}`, borderRadius: 6, fontSize: 11.5, color: C.oxide, lineHeight: 1.5 }}>
                      This structure pays nothing at {stress}%, so no contract count reaches the target.
                      Move the strike, extend the expiry, or lower the idiosyncratic share.
                    </div>
                  )}

                  <label style={{ display: "flex", gap: 7, alignItems: "center", marginTop: 12, fontSize: 11.5, color: C.mute }}>
                    <input type="checkbox" checked={manualQty} onChange={(e) => setManualQty(e.target.checked)} />
                    Override with my own contract count
                  </label>
                  {manualQty && (
                    <div style={{ maxWidth: 190, marginTop: 8 }}>
                      <Field label="Contracts" value={contracts} onChange={setContracts} step="1"
                        hint={`${pct(contracts / (fullContracts || 1))} of full size`} />
                    </div>
                  )}
                </>
              ) : (
                <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(140px, 1fr))", gap: 8 }}>
                  <Stat label="Capital freed" value={usd(mv * (1 - replPct / 100))} tone="good" />
                  <Stat label="At risk" value={usd(mv * replPct / 100)} tone="bad" />
                  <Stat label="Coverage" value={pct(M.coverage)} />
                  <Stat label="Cost of position" value={pct(M.costOfNav)} />
                </div>
              )}
            </Card>

            <Card title="Burdened payoff at expiry" note={`${days}d · net of premium`}
              right={(
                <div style={{ display: "flex", gap: 14, fontFamily: SANS, fontSize: 10.5, color: C.mute }}>
                  <span style={{ display: "inline-flex", alignItems: "center", gap: 5 }}>
                    <span style={{ width: 14, height: 0, borderTop: `2px dashed ${C.mute}` }} />Unhedged</span>
                  <span style={{ display: "inline-flex", alignItems: "center", gap: 5 }}>
                    <span style={{ width: 14, height: 0, borderTop: `3px solid ${C.deep}` }} />Hedged</span>
                </div>
              )}>
              <div style={{ background: "#fff", borderRadius: 8, padding: "8px 4px 2px" }}>
                <ResponsiveContainer width="100%" height={320}>
                  <LineChart data={data} margin={{ top: 6, right: 14, left: 4, bottom: 4 }}>
                    <CartesianGrid stroke={C.grid} strokeDasharray="2 4" vertical={false} />
                    <XAxis dataKey="px" tick={{ fontSize: 10, fontFamily: MONO, fill: C.mute }}
                      tickFormatter={(v) => "$" + v.toFixed(0)} stroke={C.line} minTickGap={28} />
                    <YAxis tick={{ fontSize: 10, fontFamily: MONO, fill: C.mute }}
                      tickFormatter={(v) => (v / 1e6).toFixed(1) + "M"} stroke={C.line} width={48} />
                    <Tooltip
                      contentStyle={{ fontFamily: MONO, fontSize: 11, border: `1px solid ${C.line}`, borderRadius: 8, boxShadow: SHADOW }}
                      formatter={(v, n) => [usd(v), n === "unh" ? "Unhedged" : "Hedged"]}
                      labelFormatter={(v) => "Underlying " + usdC(v)} />
                    <ReferenceLine y={0} stroke={C.ink} strokeWidth={1} />
                    <ReferenceLine x={data.reduce((a, b) => Math.abs(b.px - spot) < Math.abs(a.px - spot) ? b : a).px}
                      stroke={C.mute} strokeDasharray="3 3"
                      label={{ value: "spot", fontSize: 9, fill: C.mute, position: "top" }} />
                    <ReferenceLine x={data.reduce((a, b) => Math.abs(b.px - stressPx) < Math.abs(a.px - stressPx) ? b : a).px}
                      stroke={C.oxide} strokeDasharray="4 2"
                      label={{ value: "stress", fontSize: 9, fill: C.oxide, position: "top" }} />
                    <Line dataKey="unh" stroke={C.mute} strokeWidth={1.5} dot={false} strokeDasharray="5 3" name="unh" />
                    <Line dataKey="hed" stroke={C.deep} strokeWidth={2.6} dot={false} name="hed" />
                  </LineChart>
                </ResponsiveContainer>
              </div>

              <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(150px, 1fr))", gap: 8, marginTop: 12 }}>
                <Stat label={`Hedged at ${stress}%`} value={usd(M.hedgedAtStress)} tone={M.hedgedAtStress < 0 ? "bad" : "good"} />
                <Stat label="Loss avoided" value={usd(M.hedgedAtStress - M.loss)} tone="good" />
                <Stat label="Worst case" value={usd(M.maxLoss)} tone="bad" />
                <Stat label="Floor" value={M.floorPx ? usdC(M.floorPx) : "none"} />
              </div>
            </Card>

            <Card title="Scenarios" note="P&L on the position, net of premium" pad={0}>
              <div style={{ overflowX: "auto" }}>
                <table style={{ width: "100%", borderCollapse: "collapse", fontFamily: MONO, fontSize: 12 }}>
                  <thead>
                    <tr style={{ borderBottom: `1px solid ${C.line}` }}>
                      {["Move", "Price", "Unhedged", "Hedged", "Covered", "Vs basis"].map((h) => (
                        <th key={h} style={{ padding: "9px 14px", textAlign: h === "Move" ? "left" : "right",
                          fontFamily: SANS, fontSize: 9.5, letterSpacing: "0.09em",
                          textTransform: "uppercase", color: C.faint, fontWeight: 700, background: C.soft }}>{h}</th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {[-50, -40, -30, -20, -10, 0, 10, 25, 50].map((m) => {
                      const px = spot * (1 + m / 100);
                      const row = data.reduce((a, b) => Math.abs(b.px - px) < Math.abs(a.px - px) ? b : a);
                      const cov = row.unh < 0 ? (row.hed - row.unh) / -row.unh : null;
                      const tot = shares * (px - basis) + (row.hed - row.unh);
                      return (
                        <tr key={m} style={{ borderBottom: `1px solid ${C.grid}`,
                          background: m === stress ? C.warnBg : "transparent" }}>
                          <td style={{ padding: "7px 14px", fontWeight: m === stress ? 700 : 400 }}>{m > 0 ? "+" : ""}{m}%</td>
                          <td style={{ padding: "7px 14px", textAlign: "right" }}>{usdC(px)}</td>
                          <td style={{ padding: "7px 14px", textAlign: "right", color: row.unh < 0 ? C.oxide : C.gain }}>{usd(row.unh)}</td>
                          <td style={{ padding: "7px 14px", textAlign: "right", fontWeight: 600, color: row.hed < 0 ? C.oxide : C.gain }}>{usd(row.hed)}</td>
                          <td style={{ padding: "7px 14px", textAlign: "right", color: C.mute }}>{cov === null ? "—" : pct(cov)}</td>
                          <td style={{ padding: "7px 14px", textAlign: "right", color: tot < 0 ? C.oxide : C.gain }}>{usd(tot)}</td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            </Card>

            <p style={{ fontSize: 10.5, color: C.faint, lineHeight: 1.65, margin: "4px 2px 0" }}>
              Option values are Black-Scholes at a single implied vol, European exercise, no dividend.
              Real chains carry skew, so downside puts price above what this shows. Payoffs are held to
              expiry. Close early and you keep time value. Coverage is measured at the stress price
              only. Nothing here is investment advice.
            </p>
          </div>
        </div>
      </div>

      <style>{`
        * { box-sizing: border-box; }
        html, body { margin: 0; background: ${C.bg}; }
        @media (max-width: 980px) {
          .hd-grid { grid-template-columns: 1fr !important; }
        }
        @media (min-width: 981px) {
          .hd-rail { position: sticky; top: 20px; }
        }
        .hd-inputwrap:focus-within { border-color: ${C.deep}; box-shadow: 0 0 0 3px ${C.deepSoft}; }
        input[type=number]::-webkit-outer-spin-button,
        input[type=number]::-webkit-inner-spin-button { -webkit-appearance: none; margin: 0; }
        input[type=range] { height: 4px; border-radius: 999px; }
        button:focus-visible, input:focus-visible { outline: 2px solid ${C.deep}; outline-offset: 1px; }
      `}</style>
    </div>
  );
}
