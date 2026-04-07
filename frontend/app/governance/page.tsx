"use client";

import { useEffect, useState } from "react";
import { useWallet } from "@solana/wallet-adapter-react";
import { motion } from "framer-motion";
import Navbar from "@/components/Navbar";
import { api } from "@/lib/api";
import {
  Vote,
  Plus,
  RefreshCw,
  Loader2,
  CheckCircle2,
  XCircle,
  Clock,
  AlertCircle,
  ChevronDown,
  ChevronUp,
  Users,
  Coins,
  BarChart2,
  Shield,
} from "lucide-react";

interface GovernanceStats {
  total_supply: number;
  proposal_count: number;
  min_proposal_threshold: number;
  voting_period_days: number;
  quorum_threshold_bps: number;
  approval_threshold_bps: number;
}

interface Proposal {
  id: string;
  title: string;
  description: string;
  proposer: string;
  proposal_type: string;
  votes_for: number;
  votes_against: number;
  voting_ends_at: string;
  executed: boolean;
  status: "active" | "passed" | "failed" | "executed";
}

const STATUS_CONFIG = {
  active:   { label: "ACTIVE",   color: "hsl(148,76%,42%)",  bg: "hsla(148,76%,42%,0.10)", icon: Clock },
  passed:   { label: "PASSED",   color: "hsl(185,80%,52%)",  bg: "hsla(185,80%,52%,0.10)", icon: CheckCircle2 },
  failed:   { label: "FAILED",   color: "hsl(0,72%,51%)",    bg: "hsla(0,72%,51%,0.10)",   icon: XCircle },
  executed: { label: "EXECUTED", color: "hsl(258,89%,66%)",  bg: "hsla(258,89%,66%,0.10)", icon: CheckCircle2 },
};

const PROPOSAL_TYPE_LABELS: Record<string, string> = {
  UpdateAgentKeypair:   "AGENT_KEY_ROTATION",
  UpdateProtocolParams: "PROTOCOL_PARAMS",
  UpdateFeeStructure:   "FEE_STRUCTURE",
  EmergencyAction:      "EMERGENCY",
  TreasurySpend:        "TREASURY_SPEND",
};

function StatCard({ icon: Icon, label, value, sub }: { icon: any; label: string; value: string; sub?: string }) {
  return (
    <div
      className="border border-[hsla(148,100%,66%,0.16)] bg-[hsla(148,100%,66%,0.03)] p-4 hover:border-[hsla(148,100%,66%,0.38)] transition-colors"
      style={{ boxShadow: "0 0 24px hsla(148,100%,66%,0.04)" }}
    >
      <div className="flex items-center gap-2 mb-2">
        <Icon className="w-3.5 h-3.5 text-[hsl(var(--phosphor-dim))] opacity-70" />
        <span className="font-terminal text-[9px] uppercase tracking-[0.2em] text-[hsl(var(--muted-foreground))] opacity-75">{label}</span>
      </div>
      <div className="font-terminal text-[hsl(var(--phosphor))] text-xl font-bold"
        style={{ textShadow: "0 0 18px hsla(148,100%,66%,0.55)" }}>
        {value}
      </div>
      {sub && <div className="font-terminal text-[9px] text-[hsl(var(--muted-foreground))] opacity-55 mt-1">{sub}</div>}
    </div>
  );
}

function VoteBar({ votesFor, votesAgainst }: { votesFor: number; votesAgainst: number }) {
  const total = votesFor + votesAgainst;
  const forPct = total > 0 ? Math.round((votesFor / total) * 100) : 0;
  return (
    <div>
      <div className="flex justify-between mb-1">
        <span className="font-terminal text-[9px] text-[hsl(148,76%,42%)]">FOR {forPct}%</span>
        <span className="font-terminal text-[9px] text-[hsl(0,72%,51%)]">AGAINST {100 - forPct}%</span>
      </div>
      <div className="h-1 bg-[hsla(0,0%,100%,0.06)] rounded-sm overflow-hidden">
        <div
          className="h-full bg-[hsl(148,76%,42%)] transition-all duration-500"
          style={{ width: `${forPct}%`, boxShadow: "0 0 8px hsl(148,76%,42%)" }}
        />
      </div>
    </div>
  );
}

export default function GovernancePage() {
  const { publicKey } = useWallet();
  const [stats, setStats] = useState<GovernanceStats | null>(null);
  const [proposals, setProposals] = useState<Proposal[]>([]);
  const [kaoBalance, setKaoBalance] = useState<number | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [expandedId, setExpandedId] = useState<string | null>(null);
  const [voting, setVoting] = useState<string | null>(null);
  const [showCreate, setShowCreate] = useState(false);
  const [newTitle, setNewTitle] = useState("");
  const [newDesc, setNewDesc] = useState("");
  const [newType, setNewType] = useState("UpdateProtocolParams");

  const load = async () => {
    try {
      const [s, p] = await Promise.all([
        api.getGovernanceStats(),
        api.getProposals(),
      ]);
      setStats(s);
      setProposals(p);
      if (publicKey) {
        const bal = await api.getKaoBalance(publicKey.toBase58());
        setKaoBalance(bal);
      }
      setError(null);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to load governance data");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
    const iv = setInterval(load, 30_000);
    return () => clearInterval(iv);
  }, [publicKey]);

  const handleVote = async (proposalId: string, voteFor: boolean) => {
    if (!publicKey) return;
    setVoting(proposalId);
    try {
      await api.castVote(proposalId, voteFor);
      await load();
    } catch (e) {
      alert(`Vote failed: ${e instanceof Error ? e.message : "Unknown error"}`);
    } finally {
      setVoting(null);
    }
  };

  const handleCreateProposal = async () => {
    if (!newTitle.trim() || !newDesc.trim()) return;
    try {
      await api.createProposal({ title: newTitle, description: newDesc, proposal_type: newType });
      setShowCreate(false);
      setNewTitle("");
      setNewDesc("");
      await load();
    } catch (e) {
      alert(`Create failed: ${e instanceof Error ? e.message : "Unknown error"}`);
    }
  };

  const activeProposals = proposals.filter((p) => p.status === "active");
  const closedProposals = proposals.filter((p) => p.status !== "active");

  return (
    <div className="min-h-screen bg-[hsl(var(--bg-deep))] text-[hsl(var(--foreground))]">
      <Navbar />
      <main className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-10">

        {/* ── Header ── */}
        <div className="mb-8">
          <div className="flex items-start justify-between flex-wrap gap-4">
            <div>
              <div className="flex items-center gap-2 mb-1">
                <span className="font-terminal text-[9px] uppercase tracking-[0.24em] text-[hsl(var(--phosphor-dim))] opacity-75">
                  ──[DAO]──
                </span>
                <span className="font-terminal text-[9px] text-[hsl(var(--muted-foreground))] opacity-40">
                  (ﾉ◕ヮ◕)ﾉ*:･ﾟ✧
                </span>
              </div>
              <h1 className="font-terminal text-2xl font-bold text-[hsl(var(--phosphor))]"
                style={{ textShadow: "0 0 28px hsla(148,100%,66%,0.55)" }}>
                Governance
              </h1>
              <p className="font-terminal text-[11px] text-[hsl(var(--muted-foreground))] opacity-65 mt-1">
                KAO token voting · on-chain protocol control
              </p>
            </div>
            <div className="flex items-center gap-3">
              {publicKey && kaoBalance !== null && (
                <div className="border border-[hsla(148,100%,66%,0.24)] bg-[hsla(148,100%,66%,0.06)] px-3 py-2"
                  style={{ boxShadow: "0 0 16px hsla(148,100%,66%,0.07)" }}>
                  <div className="font-terminal text-[9px] text-[hsl(var(--muted-foreground))] opacity-65 mb-0.5">KAO BALANCE</div>
                  <div className="font-terminal text-[hsl(var(--phosphor))] font-bold text-sm"
                    style={{ textShadow: "0 0 14px hsla(148,100%,66%,0.55)" }}>
                    {(kaoBalance / 1e9).toLocaleString(undefined, { maximumFractionDigits: 0 })} KAO
                  </div>
                </div>
              )}
              <button
                onClick={() => setShowCreate(!showCreate)}
                className="flex items-center gap-2 border border-[hsla(148,100%,66%,0.32)] bg-[hsla(148,100%,66%,0.06)] hover:bg-[hsla(148,100%,66%,0.12)] px-3 py-2 font-terminal text-[10px] uppercase tracking-[0.15em] text-[hsl(var(--phosphor))] transition-all"
              >
                <Plus className="w-3.5 h-3.5" />
                New Proposal
              </button>
              <button onClick={load} className="p-2 text-[hsl(var(--muted-foreground))] hover:text-[hsl(var(--phosphor))] transition-colors">
                <RefreshCw className="w-4 h-4" />
              </button>
            </div>
          </div>
        </div>

        {loading && (
          <div className="flex items-center gap-3 font-terminal text-[11px] text-[hsl(var(--muted-foreground))] py-8">
            <Loader2 className="w-4 h-4 animate-spin" />
            <span>loading governance data...</span>
          </div>
        )}

        {error && (
          <div className="flex items-center gap-2 border border-[hsla(0,72%,51%,0.30)] bg-[hsla(0,72%,51%,0.06)] px-4 py-3 mb-6 font-terminal text-[11px] text-[hsl(0,72%,51%)]">
            <AlertCircle className="w-4 h-4 shrink-0" />
            <span>{error}</span>
          </div>
        )}

        {/* ── Stats ── */}
        {stats && (
          <div className="grid grid-cols-2 md:grid-cols-4 gap-3 mb-8">
            <StatCard icon={Coins}    label="Total Supply"      value={`${(stats.total_supply / 1e9).toLocaleString()} KAO`} />
            <StatCard icon={Vote}     label="Proposals"         value={String(stats.proposal_count)} />
            <StatCard icon={BarChart2} label="Quorum Required"  value={`${stats.quorum_threshold_bps / 100}%`} />
            <StatCard icon={Shield}   label="Approval Threshold" value={`${stats.approval_threshold_bps / 100}%`} sub={`${stats.voting_period_days}d voting window`} />
          </div>
        )}

        {/* ── Create Proposal ── */}
        {showCreate && (
          <motion.div
            initial={{ opacity: 0, y: -8 }}
            animate={{ opacity: 1, y: 0 }}
            className="border border-[hsla(148,100%,66%,0.24)] bg-[hsla(148,100%,66%,0.04)] p-5 mb-6"
          >
            <div className="font-terminal text-[10px] uppercase tracking-[0.2em] text-[hsl(var(--phosphor))] mb-4">
              ──[ NEW PROPOSAL ]──
            </div>
            <div className="space-y-3">
              <div>
                <label className="font-terminal text-[9px] uppercase tracking-[0.15em] text-[hsl(var(--muted-foreground))] opacity-70 block mb-1">Title (max 100 chars)</label>
                <input
                  value={newTitle}
                  onChange={(e) => setNewTitle(e.target.value.slice(0, 100))}
                  className="w-full bg-[hsla(0,0%,0%,0.40)] border border-[hsla(148,100%,66%,0.20)] text-[hsl(var(--foreground))] font-terminal text-sm px-3 py-2 focus:outline-none focus:border-[hsla(148,100%,66%,0.55)]"
                  placeholder="Proposal title..."
                />
              </div>
              <div>
                <label className="font-terminal text-[9px] uppercase tracking-[0.15em] text-[hsl(var(--muted-foreground))] opacity-70 block mb-1">Type</label>
                <select
                  value={newType}
                  onChange={(e) => setNewType(e.target.value)}
                  className="w-full bg-[hsla(0,0%,0%,0.40)] border border-[hsla(148,100%,66%,0.20)] text-[hsl(var(--foreground))] font-terminal text-sm px-3 py-2 focus:outline-none focus:border-[hsla(148,100%,66%,0.55)]"
                >
                  {Object.entries(PROPOSAL_TYPE_LABELS).map(([k, v]) => (
                    <option key={k} value={k}>{v}</option>
                  ))}
                </select>
              </div>
              <div>
                <label className="font-terminal text-[9px] uppercase tracking-[0.15em] text-[hsl(var(--muted-foreground))] opacity-70 block mb-1">Description (max 1000 chars)</label>
                <textarea
                  value={newDesc}
                  onChange={(e) => setNewDesc(e.target.value.slice(0, 1000))}
                  rows={4}
                  className="w-full bg-[hsla(0,0%,0%,0.40)] border border-[hsla(148,100%,66%,0.20)] text-[hsl(var(--foreground))] font-terminal text-sm px-3 py-2 focus:outline-none focus:border-[hsla(148,100%,66%,0.55)] resize-none"
                  placeholder="Detailed proposal description..."
                />
              </div>
              <div className="flex gap-2 justify-end">
                <button onClick={() => setShowCreate(false)} className="font-terminal text-[10px] uppercase tracking-[0.15em] text-[hsl(var(--muted-foreground))] hover:text-[hsl(var(--foreground))] px-4 py-2 border border-[hsla(255,255%,255%,0.10)] transition-colors">
                  Cancel
                </button>
                <button
                  onClick={handleCreateProposal}
                  disabled={!newTitle.trim() || !newDesc.trim()}
                  className="font-terminal text-[10px] uppercase tracking-[0.15em] text-[hsl(var(--phosphor))] border border-[hsla(148,100%,66%,0.40)] bg-[hsla(148,100%,66%,0.08)] hover:bg-[hsla(148,100%,66%,0.14)] disabled:opacity-40 disabled:cursor-not-allowed px-4 py-2 transition-all"
                >
                  Submit Proposal
                </button>
              </div>
            </div>
          </motion.div>
        )}

        {/* ── Active Proposals ── */}
        {activeProposals.length > 0 && (
          <div className="mb-6">
            <div className="font-terminal text-[9px] uppercase tracking-[0.2em] text-[hsl(var(--muted-foreground))] opacity-60 mb-3">
              active · {activeProposals.length}
            </div>
            <div className="space-y-3">
              {activeProposals.map((p) => (
                <ProposalCard
                  key={p.id}
                  proposal={p}
                  expanded={expandedId === p.id}
                  onToggle={() => setExpandedId(expandedId === p.id ? null : p.id)}
                  onVote={handleVote}
                  voting={voting}
                  connected={!!publicKey}
                />
              ))}
            </div>
          </div>
        )}

        {/* ── Closed Proposals ── */}
        {closedProposals.length > 0 && (
          <div>
            <div className="font-terminal text-[9px] uppercase tracking-[0.2em] text-[hsl(var(--muted-foreground))] opacity-60 mb-3">
              closed · {closedProposals.length}
            </div>
            <div className="space-y-3">
              {closedProposals.map((p) => (
                <ProposalCard
                  key={p.id}
                  proposal={p}
                  expanded={expandedId === p.id}
                  onToggle={() => setExpandedId(expandedId === p.id ? null : p.id)}
                  onVote={handleVote}
                  voting={voting}
                  connected={!!publicKey}
                />
              ))}
            </div>
          </div>
        )}

        {!loading && proposals.length === 0 && (
          <div className="border border-[hsla(148,100%,66%,0.10)] bg-[hsla(148,100%,66%,0.02)] p-10 text-center">
            <div className="font-terminal text-[hsl(var(--muted-foreground))] opacity-40 text-2xl mb-3">(・∀・)</div>
            <div className="font-terminal text-[11px] text-[hsl(var(--muted-foreground))] opacity-55">No proposals yet. Be the first to create one.</div>
          </div>
        )}
      </main>
    </div>
  );
}

function ProposalCard({ proposal, expanded, onToggle, onVote, voting, connected }: {
  proposal: Proposal;
  expanded: boolean;
  onToggle: () => void;
  onVote: (id: string, voteFor: boolean) => void;
  voting: string | null;
  connected: boolean;
}) {
  const cfg = STATUS_CONFIG[proposal.status];
  const StatusIcon = cfg.icon;
  const total = proposal.votes_for + proposal.votes_against;
  const isVoting = voting === proposal.id;
  const endsAt = new Date(proposal.voting_ends_at);
  const timeLeft = endsAt.getTime() - Date.now();
  const daysLeft = Math.max(0, Math.floor(timeLeft / 86_400_000));

  return (
    <motion.div
      layout
      className="border border-[hsla(148,100%,66%,0.16)] bg-[hsla(148,100%,66%,0.02)] hover:border-[hsla(148,100%,66%,0.30)] transition-all"
    >
      <div className="p-4 cursor-pointer" onClick={onToggle}>
        <div className="flex items-start justify-between gap-4">
          <div className="flex-1 min-w-0">
            <div className="flex items-center gap-2 flex-wrap mb-1">
              <span
                className="font-terminal text-[8px] uppercase tracking-[0.15em] px-1.5 py-0.5 border"
                style={{ color: cfg.color, borderColor: cfg.color, background: cfg.bg }}
              >
                {cfg.label}
              </span>
              <span className="font-terminal text-[8px] uppercase tracking-[0.12em] text-[hsl(var(--muted-foreground))] opacity-55 border border-[hsla(255,255%,255%,0.12)] px-1.5 py-0.5">
                {PROPOSAL_TYPE_LABELS[proposal.proposal_type] || proposal.proposal_type}
              </span>
              {proposal.status === "active" && (
                <span className="font-terminal text-[8px] text-[hsl(var(--muted-foreground))] opacity-45">
                  {daysLeft}d remaining
                </span>
              )}
            </div>
            <div className="font-terminal text-[13px] text-[hsl(var(--foreground))] truncate">{proposal.title}</div>
            <div className="font-terminal text-[9px] text-[hsl(var(--muted-foreground))] opacity-45 mt-0.5 truncate">
              {proposal.proposer.slice(0, 8)}...{proposal.proposer.slice(-6)}
            </div>
          </div>
          <div className="flex items-center gap-3 shrink-0">
            <div className="text-right">
              <div className="font-terminal text-[9px] text-[hsl(148,76%,42%)]">{(proposal.votes_for / 1e9).toFixed(0)}K for</div>
              <div className="font-terminal text-[9px] text-[hsl(0,72%,51%)]">{(proposal.votes_against / 1e9).toFixed(0)}K against</div>
            </div>
            {expanded ? <ChevronUp className="w-4 h-4 text-[hsl(var(--muted-foreground))] opacity-50" /> : <ChevronDown className="w-4 h-4 text-[hsl(var(--muted-foreground))] opacity-50" />}
          </div>
        </div>
        {total > 0 && (
          <div className="mt-3">
            <VoteBar votesFor={proposal.votes_for} votesAgainst={proposal.votes_against} />
          </div>
        )}
      </div>

      {expanded && (
        <motion.div
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          className="border-t border-[hsla(148,100%,66%,0.10)] px-4 pb-4 pt-3 space-y-3"
        >
          <p className="font-terminal text-[11px] text-[hsl(var(--muted-foreground))] opacity-75 leading-relaxed whitespace-pre-wrap">
            {proposal.description}
          </p>
          {proposal.status === "active" && connected && (
            <div className="flex gap-2 pt-1">
              <button
                onClick={() => onVote(proposal.id, true)}
                disabled={isVoting}
                className="flex items-center gap-2 font-terminal text-[10px] uppercase tracking-[0.15em] border border-[hsla(148,76%,42%,0.45)] bg-[hsla(148,76%,42%,0.07)] hover:bg-[hsla(148,76%,42%,0.14)] text-[hsl(148,76%,42%)] disabled:opacity-40 px-4 py-2 transition-all"
              >
                {isVoting ? <Loader2 className="w-3 h-3 animate-spin" /> : <CheckCircle2 className="w-3 h-3" />}
                Vote For
              </button>
              <button
                onClick={() => onVote(proposal.id, false)}
                disabled={isVoting}
                className="flex items-center gap-2 font-terminal text-[10px] uppercase tracking-[0.15em] border border-[hsla(0,72%,51%,0.45)] bg-[hsla(0,72%,51%,0.07)] hover:bg-[hsla(0,72%,51%,0.14)] text-[hsl(0,72%,51%)] disabled:opacity-40 px-4 py-2 transition-all"
              >
                {isVoting ? <Loader2 className="w-3 h-3 animate-spin" /> : <XCircle className="w-3 h-3" />}
                Vote Against
              </button>
            </div>
          )}
          {proposal.status === "active" && !connected && (
            <div className="font-terminal text-[10px] text-[hsl(var(--muted-foreground))] opacity-55">
              Connect wallet to vote
            </div>
          )}
        </motion.div>
      )}
    </motion.div>
  );
}

