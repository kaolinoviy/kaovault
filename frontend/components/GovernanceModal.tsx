"use client";

import { useState, useEffect } from "react";
import { useWallet } from "@solana/wallet-adapter-react";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogTrigger } from "@radix-ui/react-dialog";
import { Button } from "@/components/ui/button";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@radix-ui/react-tabs";
import { 
  Vote, 
  Plus, 
  CheckCircle2, 
  Clock, 
  Users, 
  Shield,
  ExternalLink,
  Loader2,
  TrendingUp,
  AlertTriangle
} from "lucide-react";
import { api } from "@/lib/api";
import { explorerUrl, shortAddress } from "@/lib/solana";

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

interface GovernanceStats {
  total_supply: number;
  proposal_count: number;
  min_proposal_threshold: number;
  voting_period_days: number;
  quorum_threshold_bps: number;
  approval_threshold_bps: number;
}

export function GovernanceModal() {
  const { publicKey, connected } = useWallet();
  const [activeTab, setActiveTab] = useState("proposals");
  const [proposals, setProposals] = useState<Proposal[]>([]);
  const [stats, setStats] = useState<GovernanceStats | null>(null);
  const [loading, setLoading] = useState(false);
  const [userKaoBalance, setUserKaoBalance] = useState(0);

  useEffect(() => {
    if (connected) {
      fetchGovernanceData();
    }
  }, [connected]);

  const fetchGovernanceData = async () => {
    setLoading(true);
    try {
      // fetch governance stats and proposals from api
      const [governanceData, proposalsData] = await Promise.all([
        api.getGovernanceStats(),
        api.getProposals(),
      ]);
      setStats(governanceData);
      setProposals(proposalsData);
      
      // fetch user's kao balance
      if (publicKey) {
        const balance = await api.getKaoBalance(publicKey.toBase58());
        setUserKaoBalance(balance);
      }
    } catch (e) {
      console.error("Failed to fetch governance data:", e);
    } finally {
      setLoading(false);
    }
  };

  const handleVote = async (proposalId: string, voteFor: boolean) => {
    try {
      await api.castVote(proposalId, voteFor);
      await fetchGovernanceData();
    } catch (e) {
      console.error("Failed to cast vote:", e);
    }
  };

  if (!connected) {
    return null;
  }

  return (
    <Dialog>
      <DialogTrigger asChild>
        <Button variant="outline" className="gap-2">
          <Vote className="w-4 h-4" />
          Governance
        </Button>
      </DialogTrigger>
      <DialogContent className="sm:max-w-[700px] bg-background border border-border max-h-[90vh] overflow-y-auto">
        <DialogHeader>
          <DialogTitle className="text-xl font-bold flex items-center gap-2">
            <Shield className="w-5 h-5 text-[#9945ff]" />
            KAO Governance DAO
          </DialogTitle>
        </DialogHeader>

        <Tabs value={activeTab} onValueChange={setActiveTab} className="w-full">
          <TabsList className="grid w-full grid-cols-3 mb-4">
            <TabsTrigger value="proposals">Proposals</TabsTrigger>
            <TabsTrigger value="stats">DAO Stats</TabsTrigger>
            <TabsTrigger value="create">Create Proposal</TabsTrigger>
          </TabsList>

          <TabsContent value="proposals" className="space-y-4">
            {loading ? (
              <div className="flex items-center justify-center py-8">
                <Loader2 className="w-6 h-6 animate-spin text-[#9945ff]" />
              </div>
            ) : proposals.length === 0 ? (
              <div className="text-center py-8 text-muted-foreground">
                <Vote className="w-12 h-12 mx-auto mb-3 opacity-50" />
                <p>No active proposals</p>
                <p className="text-sm mt-1">Be the first to create one!</p>
              </div>
            ) : (
              proposals.map((proposal) => (
                <div 
                  key={proposal.id}
                  className="border border-border rounded-lg p-4 space-y-3"
                >
                  <div className="flex items-start justify-between">
                    <div>
                      <h4 className="font-semibold">{proposal.title}</h4>
                      <p className="text-xs text-muted-foreground">
                        By {shortAddress(proposal.proposer, 6)} • {proposal.proposal_type}
                      </p>
                    </div>
                    <span className={`px-2 py-1 rounded text-xs font-medium ${
                      proposal.status === "active" ? "bg-yellow-500/10 text-yellow-500" :
                      proposal.status === "passed" ? "bg-green-500/10 text-green-500" :
                      proposal.status === "executed" ? "bg-[#9945ff]/10 text-[#9945ff]" :
                      "bg-red-500/10 text-red-500"
                    }`}>
                      {proposal.status}
                    </span>
                  </div>

                  <p className="text-sm text-muted-foreground line-clamp-2">
                    {proposal.description}
                  </p>

                  {/* Vote Progress */}
                  <div className="space-y-2">
                    <div className="flex items-center justify-between text-sm">
                      <span className="text-green-500">
                        <CheckCircle2 className="w-4 h-4 inline mr-1" />
                        {proposal.votes_for.toLocaleString()} KAO
                      </span>
                      <span className="text-red-500">
                        <AlertTriangle className="w-4 h-4 inline mr-1" />
                        {proposal.votes_against.toLocaleString()} KAO
                      </span>
                    </div>
                    <div className="h-2 bg-secondary rounded-full overflow-hidden flex">
                      <div 
                        className="bg-green-500 h-full"
                        style={{ 
                          width: `${(proposal.votes_for / (proposal.votes_for + proposal.votes_against || 1)) * 100}%` 
                        }}
                      />
                      <div 
                        className="bg-red-500 h-full"
                        style={{ 
                          width: `${(proposal.votes_against / (proposal.votes_for + proposal.votes_against || 1)) * 100}%` 
                        }}
                      />
                    </div>
                  </div>

                  {/* Voting Actions */}
                  {proposal.status === "active" && (
                    <div className="flex gap-2 pt-2">
                      <Button 
                        variant="outline" 
                        className="flex-1 gap-2 text-green-500 hover:text-green-400 hover:bg-green-500/10"
                        onClick={() => handleVote(proposal.id, true)}
                      >
                        <CheckCircle2 className="w-4 h-4" />
                        Vote For
                      </Button>
                      <Button 
                        variant="outline" 
                        className="flex-1 gap-2 text-red-500 hover:text-red-400 hover:bg-red-500/10"
                        onClick={() => handleVote(proposal.id, false)}
                      >
                        <AlertTriangle className="w-4 h-4" />
                        Vote Against
                      </Button>
                    </div>
                  )}

                  <div className="flex items-center gap-2 text-xs text-muted-foreground pt-2 border-t border-border">
                    <Clock className="w-3 h-3" />
                    Voting ends: {new Date(proposal.voting_ends_at).toLocaleDateString()}
                  </div>
                </div>
              ))
            )}
          </TabsContent>

          <TabsContent value="stats" className="space-y-6">
            {stats ? (
              <>
                <div className="grid grid-cols-2 gap-4">
                  <div className="bg-card border border-border rounded-xl p-4 text-center">
                    <TrendingUp className="w-5 h-5 text-[#9945ff] mx-auto mb-2" />
                    <p className="text-2xl font-bold">{stats.total_supply.toLocaleString()}</p>
                    <p className="text-xs text-muted-foreground">Total KAO Supply</p>
                  </div>
                  <div className="bg-card border border-border rounded-xl p-4 text-center">
                    <Vote className="w-5 h-5 text-[#14f195] mx-auto mb-2" />
                    <p className="text-2xl font-bold">{stats.proposal_count}</p>
                    <p className="text-xs text-muted-foreground">Total Proposals</p>
                  </div>
                </div>

                <div className="space-y-3">
                  <h4 className="font-semibold flex items-center gap-2">
                    <Shield className="w-4 h-4" />
                    DAO Parameters
                  </h4>
                  <div className="bg-secondary/30 rounded-lg p-4 space-y-2 text-sm">
                    <div className="flex justify-between">
                      <span className="text-muted-foreground">Min Proposal Threshold</span>
                      <span className="font-medium">{stats.min_proposal_threshold.toLocaleString()} KAO</span>
                    </div>
                    <div className="flex justify-between">
                      <span className="text-muted-foreground">Voting Period</span>
                      <span className="font-medium">{stats.voting_period_days} days</span>
                    </div>
                    <div className="flex justify-between">
                      <span className="text-muted-foreground">Quorum Required</span>
                      <span className="font-medium">{stats.quorum_threshold_bps / 100}%</span>
                    </div>
                    <div className="flex justify-between">
                      <span className="text-muted-foreground">Approval Threshold</span>
                      <span className="font-medium">{stats.approval_threshold_bps / 100}%</span>
                    </div>
                  </div>
                </div>

                <div className="bg-[#9945ff]/10 border border-[#9945ff]/20 rounded-lg p-4">
                  <h4 className="font-semibold text-[#9945ff] mb-2 flex items-center gap-2">
                    <Users className="w-4 h-4" />
                    Your Voting Power
                  </h4>
                  <p className="text-2xl font-bold">{userKaoBalance.toLocaleString()} KAO</p>
                  <p className="text-xs text-muted-foreground mt-1">
                    {userKaoBalance >= stats.min_proposal_threshold 
                      ? "✓ You can create proposals" 
                      : `Need ${(stats.min_proposal_threshold - userKaoBalance).toLocaleString()} more KAO to create proposals`}
                  </p>
                </div>
              </>
            ) : (
              <div className="flex items-center justify-center py-8">
                <Loader2 className="w-6 h-6 animate-spin text-[#9945ff]" />
              </div>
            )}
          </TabsContent>

          <TabsContent value="create" className="space-y-4">
            {stats && userKaoBalance < stats.min_proposal_threshold ? (
              <div className="bg-yellow-500/10 border border-yellow-500/20 rounded-lg p-4 text-center">
                <AlertTriangle className="w-8 h-8 text-yellow-500 mx-auto mb-2" />
                <p className="font-medium text-yellow-500">Insufficient KAO Balance</p>
                <p className="text-sm text-muted-foreground mt-1">
                  You need {stats.min_proposal_threshold.toLocaleString()} KAO to create a proposal.
                  You currently have {userKaoBalance.toLocaleString()} KAO.
                </p>
              </div>
            ) : (
              <CreateProposalForm onSuccess={fetchGovernanceData} />
            )}
          </TabsContent>
        </Tabs>
      </DialogContent>
    </Dialog>
  );
}

function CreateProposalForm({ onSuccess }: { onSuccess: () => void }) {
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [proposalType, setProposalType] = useState("UpdateProtocolParams");
  const [submitting, setSubmitting] = useState(false);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setSubmitting(true);
    try {
      await api.createProposal({ title, description, proposal_type: proposalType });
      onSuccess();
      setTitle("");
      setDescription("");
    } catch (e) {
      console.error("Failed to create proposal:", e);
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <form onSubmit={handleSubmit} className="space-y-4">
      <div className="space-y-2">
        <label className="text-sm font-medium">Proposal Title</label>
        <input
          type="text"
          value={title}
          onChange={(e) => setTitle(e.target.value)}
          placeholder="e.g., Increase Performance Fee to 12%"
          className="w-full px-3 py-2 bg-background border border-border rounded-md text-sm"
          required
        />
      </div>

      <div className="space-y-2">
        <label className="text-sm font-medium">Description</label>
        <textarea
          value={description}
          onChange={(e) => setDescription(e.target.value)}
          placeholder="Detailed explanation of the proposal..."
          className="w-full px-3 py-2 bg-background border border-border rounded-md text-sm min-h-[100px]"
          required
        />
      </div>

      <div className="space-y-2">
        <label className="text-sm font-medium">Proposal Type</label>
        <select
          value={proposalType}
          onChange={(e) => setProposalType(e.target.value)}
          className="w-full px-3 py-2 bg-background border border-border rounded-md text-sm"
        >
          <option value="UpdateProtocolParams">Update Protocol Parameters</option>
          <option value="UpdateFeeStructure">Update Fee Structure</option>
          <option value="UpdateAgentKeypair">Update Agent Keypair</option>
          <option value="EmergencyAction">Emergency Action</option>
          <option value="TreasurySpend">Treasury Spend</option>
        </select>
      </div>

      <Button 
        type="submit" 
        className="w-full gap-2"
        disabled={submitting || !title || !description}
      >
        {submitting ? (
          <>
            <Loader2 className="w-4 h-4 animate-spin" />
            Creating...
          </>
        ) : (
          <>
            <Plus className="w-4 h-4" />
            Create Proposal
          </>
        )}
      </Button>
    </form>
  );
}
