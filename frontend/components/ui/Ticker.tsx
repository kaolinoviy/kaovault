"use client";

import { useEffect, useState } from "react";

/* ── Ticker item definition ───────────────────────────── */
interface TickerItem {
  label: string;
  value: string;
  delta?: string;
  up?: boolean;
  amber?: boolean;
}

/* ── Static protocol data — no fake TVL numbers ──────── */
const STATIC_ITEMS: TickerItem[] = [
  { label: "SOL/USD",        value: "—",                amber: true  },
  { label: "MARINADE APY",   value: "~7.2%",  delta: "+0.3%", up: true  },
  { label: "MARGINFI APY",   value: "~6.8%",  delta: "+0.1%", up: true  },
  { label: "JUP VOLUME",     value: "~$280M",             up: true  },
  { label: "PYTH FEED",      value: "LIVE",               up: true  },
  { label: "AI CYCLE",       value: "15 MIN",             amber: true },
  { label: "NETWORK",        value: "SOLANA",             up: true  },
  { label: "DECISIONS",      value: "ON-CHAIN",           up: true  },
  { label: "CUSTODY",        value: "NON-CUSTODIAL",      up: true  },
  { label: "FEE MODEL",      value: "10% PROFIT ONLY",    amber: true },
  { label: "CIRCUIT BREAKER",value: "ARMED",              up: true  },
];

function Sep() {
  return (
    <span className="mx-5 text-[hsl(var(--phosphor-dim))] opacity-15 font-terminal text-[8px] select-none">
      /
    </span>
  );
}

function Item({ label, value, delta, up, amber }: TickerItem) {
  return (
    <span className="inline-flex items-center gap-2 font-terminal text-[10px] uppercase tracking-[0.15em]">
      <span className="text-[hsl(var(--phosphor-dim))] opacity-50 text-[9px] tracking-[0.18em]">{label}</span>
      <span
        className={
          amber
            ? "text-[hsl(var(--amber))]"
            : up
            ? "text-[hsl(var(--phosphor))]"
            : "text-[hsl(var(--accent-red))]"
        }
        style={up && !amber ? { textShadow: "0 0 8px hsla(148,100%,60%,0.6)" } : {}}
      >
        {value}
      </span>
      {delta && (
        <span className={`text-[8px] tracking-[0.12em] ${up ? "text-[hsl(var(--phosphor-dim))] opacity-60" : "text-[hsl(var(--accent-red))] opacity-70"}`}>
          {up ? "▲" : "▼"}{delta}
        </span>
      )}
    </span>
  );
}

export function Ticker() {
  const [solPrice, setSolPrice] = useState<string>("—");

  useEffect(() => {
    const fetchPrice = async () => {
      try {
        const r = await fetch(
          "https://api.coingecko.com/api/v3/simple/price?ids=solana&vs_currencies=usd",
          { cache: "no-store" }
        );
        if (r.ok) {
          const d = await r.json();
          if (d?.solana?.usd) {
            setSolPrice(`$${d.solana.usd.toFixed(2)}`);
          }
        }
      } catch {
        /* silently fail — fallback to "—" */
      }
    };
    fetchPrice();
    const iv = setInterval(fetchPrice, 60_000);
    return () => clearInterval(iv);
  }, []);

  const items = STATIC_ITEMS.map((it) =>
    it.label === "SOL/USD" ? { ...it, value: solPrice } : it
  );

  /* Duplicate for seamless loop */
  const all = [...items, ...items];

  return (
    <div className="ticker-strip h-7 flex items-center overflow-hidden">
      {/* Brand mark — static, left-anchored */}
      <div className="flex-shrink-0 px-3 h-full flex items-center border-r border-[hsla(148,100%,60%,0.14)] bg-[hsla(148,100%,60%,0.05)] z-10 relative">
        <span className="font-terminal text-[9px] font-bold tracking-[0.1em]">
          <span style={{ color: "hsl(var(--phosphor-dim))" }}>kao</span><span
            style={{ color: "hsl(var(--phosphor-bright))", textShadow: "0 0 10px hsla(148,100%,60%,0.7)" }}>V</span>
        </span>
      </div>
      <div className="ticker-track">
        {all.map((item, i) => (
          <span key={i} className="inline-flex items-center">
            <Item {...item} />
            <Sep />
          </span>
        ))}
      </div>
    </div>
  );
}
