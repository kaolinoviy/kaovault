"use client";

import { useEffect, useState } from "react";
import { useWallet } from "@solana/wallet-adapter-react";
import { motion } from "framer-motion";
import Navbar from "@/components/Navbar";
import { api } from "@/lib/api";
import {
  Shield,
  AlertCircle,
  CheckCircle2,
  XCircle,
  Clock,
  Plus,
  Loader2,
  RefreshCw,
  Users,
  TrendingDown,
  Coins,
  FileText,
} from "lucide-react";

interface InsuranceFund {
  pubkey: string;
  total_capital: number;
  total_paid_out: number;
  active_claims: number;
  claim_count: number;
  council_members: string[];
  min_council_approvals: number;
  premium_rate_bps: number;
  is_active: boolean;
}

interface InsuranceClaim {
  id: string;
  claimant: string;
  vault: string;
  claim_type: string;
  description: string;
  claimed_amount: number;
  status: "pending" | "under_review" | "approved" | "rejected" | "paid";
  council_approvals: number;
  submitted_at: string;
}

const STATUS_CFG = {
  pending:      { label: "PENDING",      color: "hsl(45,90%,55%)",   bg: "hsla(45,90%,55%,0.10)",  icon: Clock },
  under_review: { label: "UNDER_REVIEW", color: "hsl(185,80%,52%)",  bg: "hsla(185,80%,52%,0.10)", icon: FileText },
  approved:     { label: "APPROVED",     color: "hsl(148,76%,42%)",  bg: "hsla(148,76%,42%,0.10)", icon: CheckCircle2 },
  rejected:     { label: "REJECTED",     color: "hsl(0,72%,51%)",    bg: "hsla(0,72%,51%,0.10)",   icon: XCircle },
  paid:         { label: "PAID",         color: "hsl(258,89%,66%)",  bg: "hsla(258,89%,66%,0.10)", icon: CheckCircle2 },
};

const CLAIM_TYPES = [
  "SmartContractExploit",
  "ProtocolInsolvency",
  "FlashLoanAttack",
  "OracleManipulation",
  "Other",
];

const CLAIM_TYPE_LABELS: Record<string, string> = {
  SmartContractExploit: "SMART_CONTRACT_EXPLOIT",
  ProtocolInsolvency:   "PROTOCOL_INSOLVENCY",
  FlashLoanAttack:      "FLASH_LOAN_ATTACK",
  OracleManipulation:   "ORACLE_MANIPULATION",
  Other:                "OTHER",
};

function StatCard({ icon: Icon, label, value, sub, alert }: {
  icon: any; label: string; value: string; sub?: string; alert?: boolean;
}) {
  return (
    <div
      className="border bg-[hsla(148,100%,66%,0.02)] p-4 transition-colors hover:border-[hsla(148,100%,66%,0.34)]"
      style={{
        borderColor: alert ? "hsla(0,72%,51%,0.30)" : "hsla(148,100%,66%,0.16)",
        boxShadow: "0 0 24px hsla(148,100%,66%,0.04)",
      }}
    >
      <div className="flex items-center gap-2 mb-2">
        <Icon className="w-3.5 h-3.5 opacity-55" style={{ color: alert ? "hsl(0,72%,51%)" : "hsl(var(--phosphor-dim))" }} />
        <span className="font-terminal text-[9px] uppercase tracking-[0.2em] text-[hsl(var(--muted-foreground))] opacity-70">{label}</span>
      </div>
      <div className="font-terminal font-bold text-xl" style={{
        color: alert ? "hsl(0,72%,51%)" : "hsl(var(--phosphor))",
        textShadow: alert ? "0 0 18px hsla(0,72%,51%,0.45)" : "0 0 18px hsla(148,100%,66%,0.50)",
      }}>
        {value}
      </div>
      {sub && <div className="font-terminal text-[9px] text-[hsl(var(--muted-foreground))] opacity-50 mt-1">{sub}</div>}
    </div>
  );
}

export default function InsurancePage() {
  const { publicKey } = useWallet();
  const [fund, setFund] = useState<InsuranceFund | null>(null);
  const [claims, setClaims] = useState<InsuranceClaim[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [showSubmit, setShowSubmit] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [form, setForm] = useState({
    vault_pubkey: "",
    claim_type: "SmartContractExploit",
    description: "",
    claimed_amount: "",
    evidence_hash: "",
  });

  const load = async () => {
    try {
      const [f, c] = await Promise.all([
        api.getInsuranceFund(),
        api.getInsuranceClaims(),
      ]);
      setFund(f);
      setClaims(c);
      setError(null);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to load insurance data");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
    const iv = setInterval(load, 30_000);
    return () => clearInterval(iv);
  }, []);

  const handleSubmitClaim = async () => {
    const amount = parseFloat(form.claimed_amount);
    if (!form.vault_pubkey || !form.description || isNaN(amount) || amount <= 0) return;
    setSubmitting(true);
    try {
      await api.submitInsuranceClaim({
        vault_pubkey: form.vault_pubkey,
        claim_type: form.claim_type,
        description: form.description,
        claimed_amount: Math.round(amount * 1e9),
        evidence_hash: form.evidence_hash || undefined,
      });
      setShowSubmit(false);
      setForm({ vault_pubkey: "", claim_type: "SmartContractExploit", description: "", claimed_amount: "", evidence_hash: "" });
      await load();
    } catch (e) {
      alert(`Submission failed: ${e instanceof Error ? e.message : "Unknown error"}`);
    } finally {
      setSubmitting(false);
    }
  };

  const activeClaims   = claims.filter((c) => c.status === "pending" || c.status === "under_review");
  const resolvedClaims = claims.filter((c) => c.status === "approved" || c.status === "rejected" || c.status === "paid");

  return (
    <div className="min-h-screen bg-[hsl(var(--bg-deep))] text-[hsl(var(--foreground))]">
      <Navbar />
      <main className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-10">

        {/* ── Header ── */}
        <div className="mb-8 flex items-start justify-between flex-wrap gap-4">
          <div>
            <div className="flex items-center gap-2 mb-1">
              <span className="font-terminal text-[9px] uppercase tracking-[0.24em] text-[hsl(var(--phosphor-dim))] opacity-70">
                ──[SAFU]──
              </span>
              <span className="font-terminal text-[9px] text-[hsl(var(--muted-foreground))] opacity-35">(ง •̀_•́)ง</span>
            </div>
            <h1 className="font-terminal text-2xl font-bold text-[hsl(var(--phosphor))]"
              style={{ textShadow: "0 0 28px hsla(148,100%,66%,0.50)" }}>
              Insurance Fund
            </h1>
            <p className="font-terminal text-[11px] text-[hsl(var(--muted-foreground))] opacity-60 mt-1">
              SAFU · secure asset fund for users · on-chain coverage
            </p>
          </div>
          <div className="flex items-center gap-3">
            <button
              onClick={() => setShowSubmit(!showSubmit)}
              className="flex items-center gap-2 border border-[hsla(148,100%,66%,0.30)] bg-[hsla(148,100%,66%,0.06)] hover:bg-[hsla(148,100%,66%,0.12)] px-3 py-2 font-terminal text-[10px] uppercase tracking-[0.15em] text-[hsl(var(--phosphor))] transition-all"
            >
              <Plus className="w-3.5 h-3.5" />
              Submit Claim
            </button>
            <button onClick={load} className="p-2 text-[hsl(var(--muted-foreground))] hover:text-[hsl(var(--phosphor))] transition-colors">
              <RefreshCw className="w-4 h-4" />
            </button>
          </div>
        </div>

        {loading && (
          <div className="flex items-center gap-3 font-terminal text-[11px] text-[hsl(var(--muted-foreground))] py-8">
            <Loader2 className="w-4 h-4 animate-spin" />
            <span>loading insurance data...</span>
          </div>
        )}

        {error && (
          <div className="flex items-center gap-2 border border-[hsla(0,72%,51%,0.30)] bg-[hsla(0,72%,51%,0.06)] px-4 py-3 mb-6 font-terminal text-[11px] text-[hsl(0,72%,51%)]">
            <AlertCircle className="w-4 h-4 shrink-0" />
            {error}
          </div>
        )}

        {/* ── Stats ── */}
        {fund && (
          <div className="grid grid-cols-2 md:grid-cols-4 gap-3 mb-8">
            <StatCard
              icon={Coins} label="Total Capital"
              value={`${(fund.total_capital / 1e9).toFixed(4)} SOL`}
              sub={`${(fund.total_capital / 1e9 * 100).toFixed(1)} USD est.`}
            />
            <StatCard
              icon={TrendingDown} label="Total Paid Out"
              value={`${(fund.total_paid_out / 1e9).toFixed(4)} SOL`}
            />
            <StatCard
              icon={FileText} label="Active Claims"
              value={String(fund.active_claims)}
              alert={fund.active_claims > 0}
            />
            <StatCard
              icon={Users} label="Council"
              value={`${fund.min_council_approvals}/${fund.council_members.filter(m => m !== "11111111111111111111111111111111").length}`}
              sub={`${fund.premium_rate_bps / 100}% deposit premium`}
            />
          </div>
        )}

        {/* ── Fund Status Badge ── */}
        {fund && (
          <div className="flex items-center gap-3 mb-6">
            <div
              className="flex items-center gap-2 font-terminal text-[9px] uppercase tracking-[0.18em] px-3 py-1.5 border"
              style={
                fund.is_active
                  ? { color: "hsl(148,76%,42%)", borderColor: "hsla(148,76%,42%,0.35)", background: "hsla(148,76%,42%,0.07)" }
                  : { color: "hsl(0,72%,51%)", borderColor: "hsla(0,72%,51%,0.35)", background: "hsla(0,72%,51%,0.07)" }
              }
            >
              <Shield className="w-3 h-3" />
              {fund.is_active ? "FUND ACTIVE · coverage enabled" : "FUND INACTIVE"}
            </div>
            <div className="font-terminal text-[9px] text-[hsl(var(--muted-foreground))] opacity-45">
              {fund.claim_count} total claims processed
            </div>
          </div>
        )}

        {/* ── Submit Claim Form ── */}
        {showSubmit && (
          <motion.div
            initial={{ opacity: 0, y: -8 }}
            animate={{ opacity: 1, y: 0 }}
            className="border border-[hsla(148,100%,66%,0.22)] bg-[hsla(148,100%,66%,0.03)] p-5 mb-6"
          >
            <div className="font-terminal text-[10px] uppercase tracking-[0.2em] text-[hsl(var(--phosphor))] mb-4">
              ──[ SUBMIT CLAIM ]──
            </div>
            <div className="space-y-3">
              <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                <div>
                  <label className="font-terminal text-[9px] uppercase tracking-[0.14em] text-[hsl(var(--muted-foreground))] opacity-65 block mb-1">Vault Pubkey</label>
                  <input
                    value={form.vault_pubkey}
                    onChange={(e) => setForm((f) => ({ ...f, vault_pubkey: e.target.value }))}
                    className="w-full bg-[hsla(0,0%,0%,0.40)] border border-[hsla(148,100%,66%,0.18)] text-[hsl(var(--foreground))] font-terminal text-sm px-3 py-2 focus:outline-none focus:border-[hsla(148,100%,66%,0.50)]"
                    placeholder="Vault PDA address..."
                  />
                </div>
                <div>
                  <label className="font-terminal text-[9px] uppercase tracking-[0.14em] text-[hsl(var(--muted-foreground))] opacity-65 block mb-1">Claim Type</label>
                  <select
                    value={form.claim_type}
                    onChange={(e) => setForm((f) => ({ ...f, claim_type: e.target.value }))}
                    className="w-full bg-[hsla(0,0%,0%,0.40)] border border-[hsla(148,100%,66%,0.18)] text-[hsl(var(--foreground))] font-terminal text-sm px-3 py-2 focus:outline-none focus:border-[hsla(148,100%,66%,0.50)]"
                  >
                    {CLAIM_TYPES.map((t) => (
                      <option key={t} value={t}>{CLAIM_TYPE_LABELS[t]}</option>
                    ))}
                  </select>
                </div>
              </div>
              <div>
                <label className="font-terminal text-[9px] uppercase tracking-[0.14em] text-[hsl(var(--muted-foreground))] opacity-65 block mb-1">Claimed Amount (SOL)</label>
                <input
                  type="number"
                  step="0.001"
                  min="0"
                  value={form.claimed_amount}
                  onChange={(e) => setForm((f) => ({ ...f, claimed_amount: e.target.value }))}
                  className="w-full bg-[hsla(0,0%,0%,0.40)] border border-[hsla(148,100%,66%,0.18)] text-[hsl(var(--foreground))] font-terminal text-sm px-3 py-2 focus:outline-none focus:border-[hsla(148,100%,66%,0.50)]"
                  placeholder="0.000"
                />
              </div>
              <div>
                <label className="font-terminal text-[9px] uppercase tracking-[0.14em] text-[hsl(var(--muted-foreground))] opacity-65 block mb-1">Description</label>
                <textarea
                  value={form.description}
                  onChange={(e) => setForm((f) => ({ ...f, description: e.target.value }))}
                  rows={4}
                  className="w-full bg-[hsla(0,0%,0%,0.40)] border border-[hsla(148,100%,66%,0.18)] text-[hsl(var(--foreground))] font-terminal text-sm px-3 py-2 focus:outline-none focus:border-[hsla(148,100%,66%,0.50)] resize-none"
                  placeholder="Detailed description of the incident and the loss suffered..."
                />
              </div>
              <div>
                <label className="font-terminal text-[9px] uppercase tracking-[0.14em] text-[hsl(var(--muted-foreground))] opacity-65 block mb-1">Evidence Hash (optional — TX signature or IPFS CID)</label>
                <input
                  value={form.evidence_hash}
                  onChange={(e) => setForm((f) => ({ ...f, evidence_hash: e.target.value }))}
                  className="w-full bg-[hsla(0,0%,0%,0.40)] border border-[hsla(148,100%,66%,0.18)] text-[hsl(var(--foreground))] font-terminal text-sm px-3 py-2 focus:outline-none focus:border-[hsla(148,100%,66%,0.50)]"
                  placeholder="Optional: TX sig, IPFS CID, or other evidence reference"
                />
              </div>
              <div className="flex gap-2 justify-end">
                <button onClick={() => setShowSubmit(false)} className="font-terminal text-[10px] uppercase tracking-[0.15em] text-[hsl(var(--muted-foreground))] hover:text-[hsl(var(--foreground))] px-4 py-2 border border-[hsla(255,255%,255%,0.10)] transition-colors">
                  Cancel
                </button>
                <button
                  onClick={handleSubmitClaim}
                  disabled={submitting || !form.vault_pubkey || !form.description || !form.claimed_amount}
                  className="flex items-center gap-2 font-terminal text-[10px] uppercase tracking-[0.15em] text-[hsl(var(--phosphor))] border border-[hsla(148,100%,66%,0.40)] bg-[hsla(148,100%,66%,0.07)] hover:bg-[hsla(148,100%,66%,0.13)] disabled:opacity-40 disabled:cursor-not-allowed px-4 py-2 transition-all"
                >
                  {submitting && <Loader2 className="w-3 h-3 animate-spin" />}
                  Submit Claim
                </button>
              </div>
            </div>
          </motion.div>
        )}

        {/* ── Active Claims ── */}
        {activeClaims.length > 0 && (
          <div className="mb-6">
            <div className="font-terminal text-[9px] uppercase tracking-[0.2em] text-[hsl(var(--muted-foreground))] opacity-55 mb-3">
              under review · {activeClaims.length}
            </div>
            <div className="space-y-2">
              {activeClaims.map((c) => <ClaimRow key={c.id} claim={c} />)}
            </div>
          </div>
        )}

        {/* ── Resolved Claims ── */}
        {resolvedClaims.length > 0 && (
          <div>
            <div className="font-terminal text-[9px] uppercase tracking-[0.2em] text-[hsl(var(--muted-foreground))] opacity-55 mb-3">
              resolved · {resolvedClaims.length}
            </div>
            <div className="space-y-2">
              {resolvedClaims.map((c) => <ClaimRow key={c.id} claim={c} />)}
            </div>
          </div>
        )}

        {!loading && claims.length === 0 && (
          <div className="border border-[hsla(148,100%,66%,0.10)] p-10 text-center">
            <div className="font-terminal text-[hsl(var(--muted-foreground))] opacity-35 text-2xl mb-3">(◕‿◕)</div>
            <div className="font-terminal text-[11px] text-[hsl(var(--muted-foreground))] opacity-50">No claims submitted. The fund is at full capacity.</div>
          </div>
        )}
      </main>
    </div>
  );
}

function ClaimRow({ claim }: { claim: InsuranceClaim }) {
  const cfg = STATUS_CFG[claim.status];
  const StatusIcon = cfg.icon;
  return (
    <div className="border border-[hsla(148,100%,66%,0.14)] bg-[hsla(148,100%,66%,0.02)] px-4 py-3 flex items-start gap-4 hover:border-[hsla(148,100%,66%,0.28)] transition-colors">
      <div className="mt-0.5 shrink-0">
        <StatusIcon className="w-4 h-4" style={{ color: cfg.color }} />
      </div>
      <div className="flex-1 min-w-0">
        <div className="flex items-center gap-2 flex-wrap mb-0.5">
          <span className="font-terminal text-[8px] uppercase tracking-[0.14em] px-1.5 py-0.5 border" style={{ color: cfg.color, borderColor: cfg.color, background: cfg.bg }}>
            {cfg.label}
          </span>
          <span className="font-terminal text-[8px] uppercase tracking-[0.12em] text-[hsl(var(--muted-foreground))] opacity-55 border border-[hsla(255,255%,255%,0.12)] px-1.5 py-0.5">
            {CLAIM_TYPE_LABELS[claim.claim_type] || claim.claim_type}
          </span>
        </div>
        <div className="font-terminal text-[11px] text-[hsl(var(--foreground))] truncate">{claim.description.slice(0, 120)}{claim.description.length > 120 ? "…" : ""}</div>
        <div className="font-terminal text-[9px] text-[hsl(var(--muted-foreground))] opacity-40 mt-0.5">
          {claim.claimant.slice(0, 8)}…{claim.claimant.slice(-6)} · {new Date(claim.submitted_at).toLocaleDateString()}
        </div>
      </div>
      <div className="text-right shrink-0">
        <div className="font-terminal text-[hsl(var(--phosphor))] font-bold text-sm"
          style={{ textShadow: "0 0 10px hsla(148,100%,66%,0.40)" }}>
          {(claim.claimed_amount / 1e9).toFixed(4)} SOL
        </div>
        <div className="font-terminal text-[9px] text-[hsl(var(--muted-foreground))] opacity-45 mt-0.5">
          {claim.council_approvals} council approval{claim.council_approvals !== 1 ? "s" : ""}
        </div>
      </div>
    </div>
  );
}
