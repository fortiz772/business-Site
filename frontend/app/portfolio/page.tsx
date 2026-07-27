"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { api, PortfolioSummary, ProposeTradeResult } from "@/lib/api";
import { StatusRegion } from "@/components/StatusRegion";

const money = new Intl.NumberFormat("en-US", { style: "currency", currency: "USD" });

const fieldStyle: React.CSSProperties = {
  minHeight: 44,
  padding: "0 10px",
  borderRadius: "var(--radius-sm)",
  border: "1px solid var(--border)",
  background: "var(--bg-elevated)",
};

export default function PortfolioPage() {
  const [summary, setSummary] = useState<PortfolioSummary | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);

  const [ticker, setTicker] = useState("");
  const [side, setSide] = useState<"buy" | "sell">("buy");
  const [quantity, setQuantity] = useState("1");
  const [orderType, setOrderType] = useState<"market" | "limit">("market");
  const [limitPrice, setLimitPrice] = useState("");
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [messageIsError, setMessageIsError] = useState(false);

  function load() {
    api
      .get<PortfolioSummary>("/portfolio/summary")
      .then(setSummary)
      .catch((err) => setLoadError(String(err)));
  }

  useEffect(load, []);

  async function submitTrade(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setMessage(null);
    setMessageIsError(false);
    try {
      const result = await api.post<ProposeTradeResult>("/portfolio/trade", {
        ticker,
        side,
        quantity: Number(quantity),
        order_type: orderType,
        limit_price: orderType === "limit" && limitPrice ? Number(limitPrice) : null,
      });
      setMessage(
        `Proposed: ${result.payload.side} ${result.payload.quantity} ${result.payload.ticker}. Nothing executes until you approve it on the Approvals page.`
      );
      setTicker("");
      setQuantity("1");
      setLimitPrice("");
    } catch (err) {
      setMessageIsError(true);
      setMessage(`Could not propose that trade: ${String(err)}`);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">Portfolio</h1>
          <p className="page-subtitle">
            Read-only holdings from your connected brokerage, via the Portfolio Agent. Proposing a trade only ever
            creates an approval — there is no path that executes one directly.
          </p>
        </div>
      </div>

      <StatusRegion message={message} tone={messageIsError ? "assertive" : "polite"} />

      {loadError && !summary && <div className="card">Could not reach the backend yet: {loadError}</div>}
      {!summary && !loadError && <div className="card">Loading your portfolio…</div>}

      {summary && !summary.connected && (
        <div className="card">
          <div className="empty-state">
            {summary.message || "No brokerage account connected yet."}{" "}
            <Link href="/connections" style={{ color: "var(--accent)", fontWeight: 600 }}>
              Connect one in Connections →
            </Link>
          </div>
        </div>
      )}

      {summary && summary.connected && (
        <>
          <h2 className="section-title">Holdings</h2>
          <div className="card">
            {summary.holdings.length === 0 ? (
              <div className="empty-state">No holdings reported by your connected account.</div>
            ) : (
              summary.holdings.map((h, i) => (
                <div className="list-item" key={i}>
                  <div>
                    <div className="list-item-title">{h.ticker || h.security_name || "Unknown security"}</div>
                    <div className="list-item-meta">
                      {h.security_name && h.ticker ? `${h.security_name} · ` : ""}
                      {h.quantity} sh{h.account_name ? ` · ${h.account_name}` : ""}
                    </div>
                  </div>
                  <div style={{ textAlign: "right" }}>
                    <div className="list-item-title">
                      {h.institution_value != null ? money.format(h.institution_value) : "—"}
                    </div>
                    {h.institution_price != null && (
                      <div className="list-item-meta">{money.format(h.institution_price)}/sh</div>
                    )}
                  </div>
                </div>
              ))
            )}
            {typeof summary.total_value_usd === "number" && (
              <div className="list-item" style={{ borderTop: "2px solid var(--border)", marginTop: 4, paddingTop: 12 }}>
                <div className="list-item-title">Total</div>
                <div className="list-item-title">{money.format(summary.total_value_usd)}</div>
              </div>
            )}
          </div>

          <h2 className="section-title">Propose a Trade</h2>
          <div className="card">
            <form onSubmit={submitTrade} style={{ display: "flex", flexWrap: "wrap", gap: 12, alignItems: "flex-end" }}>
              <label style={{ display: "flex", flexDirection: "column", gap: 4, fontSize: 13 }}>
                Ticker
                <input
                  value={ticker}
                  onChange={(e) => setTicker(e.target.value.toUpperCase())}
                  required
                  maxLength={10}
                  style={{ ...fieldStyle, width: 100 }}
                />
              </label>
              <label style={{ display: "flex", flexDirection: "column", gap: 4, fontSize: 13 }}>
                Side
                <select value={side} onChange={(e) => setSide(e.target.value as "buy" | "sell")} style={fieldStyle}>
                  <option value="buy">Buy</option>
                  <option value="sell">Sell</option>
                </select>
              </label>
              <label style={{ display: "flex", flexDirection: "column", gap: 4, fontSize: 13 }}>
                Quantity
                <input
                  type="number"
                  min="0.0001"
                  step="any"
                  value={quantity}
                  onChange={(e) => setQuantity(e.target.value)}
                  required
                  style={{ ...fieldStyle, width: 100 }}
                />
              </label>
              <label style={{ display: "flex", flexDirection: "column", gap: 4, fontSize: 13 }}>
                Order type
                <select
                  value={orderType}
                  onChange={(e) => setOrderType(e.target.value as "market" | "limit")}
                  style={fieldStyle}
                >
                  <option value="market">Market</option>
                  <option value="limit">Limit</option>
                </select>
              </label>
              {orderType === "limit" && (
                <label style={{ display: "flex", flexDirection: "column", gap: 4, fontSize: 13 }}>
                  Limit price
                  <input
                    type="number"
                    min="0.01"
                    step="0.01"
                    value={limitPrice}
                    onChange={(e) => setLimitPrice(e.target.value)}
                    required
                    style={{ ...fieldStyle, width: 110 }}
                  />
                </label>
              )}
              <button className="btn btn-primary" type="submit" disabled={busy}>
                Propose trade
              </button>
            </form>
            <p className="list-item-meta" style={{ marginTop: 12 }}>
              This never places a real order — it creates an approval you review on the{" "}
              <Link href="/approvals" style={{ color: "var(--accent)", fontWeight: 600 }}>
                Approvals
              </Link>{" "}
              page. Trade execution is not available in this deployment (Plaid is read-only).
            </p>
          </div>
        </>
      )}
    </div>
  );
}
