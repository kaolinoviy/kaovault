"use client";

import { useState, useEffect } from "react";
import { useWallet } from "@solana/wallet-adapter-react";
import { Dialog, DialogContent, DialogTitle, DialogTrigger } from "@radix-ui/react-dialog";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@radix-ui/react-tabs";
import { 
  Shield, 
  Plus, 
  FileText, 
  CheckCircle2, 
  AlertTriangle,
  Loader2,
  Coins,
  Users,
  Clock,
  ExternalLink
} from "lucide-react";
import { api } from "@/lib/api";
import { formatSol, shortAddress } from "@/lib/solana";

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

export function InsuranceModal() {
  const { publicKey, connected } = useWallet();
  const [activeTab, setActiveTab] = useState("overview");
  const [fund, setFund] = useState<InsuranceFund | null>(null);
  const [claims, setClaims] = useState<InsuranceClaim[]>([]);
  const [loading, setLoading] = useState(false);
  const [userVaults, setUserVaults] = useState<string[]>([]);

  useEffect(() => {
    if (connected) {
      fetchInsuranceData();
    }
  }, [connected]);

  const fetchInsuranceData = async () => {
    setLoading(true);
    try {
      const [fundData, claimsData, vaultsData] = await Promise.all([
        api.getInsuranceFund(),
        api.getInsuranceClaims(),
        publicKey ? api.getVaults(publicKey.toBase58()) : Promise.resolve({ vaults: [] }),
      ]);
      setFund(fundData);
      setClaims(claimsData);
      setUserVaults(vaultsData.vaults.map((v: any) => v.pubkey));
    } catch (e) {
      console.error("Failed to fetch insurance data:", e);
    } finally {
      setLoading(false);
    }
  };

  if (!connected) {
    return null;
  }

  return (
    <Dialog>
      <DialogTrigger asChild>
        <button className="flex items-center gap-2 px-4 py-2 rounded-lg border border-border hover:bg-accent transition-colors text-sm font-medium">
          <Shield className="w-4 h-4" />
          Insurance
        </button>
      </DialogTrigger>
      <DialogContent className="sm:max-w-[700px] bg-background border border-border max-h-[90vh] overflow-y-auto">
        <div className="mb-4">
          <DialogTitle className="text-xl font-bold flex items-center gap-2">
            <Shield className="w-5 h-5 text-[#14f195]" />
            KaoVault Insurance (SAFU)
          </DialogTitle>
        </div>

        <Tabs value={activeTab} onValueChange={setActiveTab} className="w-full">
          <TabsList className="grid w-full grid-cols-3 mb-4">
            <TabsTrigger value="overview">Overview</TabsTrigger>
            <TabsTrigger value="claims">Claims</TabsTrigger>
            <TabsTrigger value="submit">Submit Claim</TabsTrigger>
          </TabsList>

          <TabsContent value="overview" className="space-y-6">
            {loading ? (
              <div className="flex items-center justify-center py-8">
                <Loader2 className="w-6 h-6 animate-spin text-[#14f195]" />
              </div>
            ) : fund ? (
              <>
                {/* Fund Stats */}
                <div className="grid grid-cols-2 gap-4">
                  <div className="bg-card border border-border rounded-xl p-4 text-center">
                    <Coins className="w-5 h-5 text-[#14f195] mx-auto mb-2" />
                    <p className="text-2xl font-bold">{formatSol(fund.total_capital)}</p>
                    <p className="text-xs text-muted-foreground">Total Fund Capital</p>
                  </div>
                  <div className="bg-card border border-border rounded-xl p-4 text-center">
                    <Shield className="w-5 h-5 text-[#9945ff] mx-auto mb-2" />
                    <p className="text-2xl font-bold">{formatSol(fund.total_paid_out)}</p>
                    <p className="text-xs text-muted-foreground">Total Paid Out</p>
                  </div>
                </div>

                {/* Coverage Info */}
                <div className="bg-[#14f195]/5 border border-[#14f195]/20 rounded-lg p-4">
                  <h4 className="font-semibold text-[#14f195] mb-3 flex items-center gap-2">
                    <CheckCircle2 className="w-4 h-4" />
                    Covered Risks
                  </h4>
                  <div className="grid grid-cols-2 gap-2 text-sm">
                    <div className="flex items-center gap-2">
                      <span className="w-2 h-2 rounded-full bg-[#14f195]" />
                      Smart Contract Exploits
                    </div>
                    <div className="flex items-center gap-2">
                      <span className="w-2 h-2 rounded-full bg-[#14f195]" />
                      Protocol Insolvency
                    </div>
                    <div className="flex items-center gap-2">
                      <span className="w-2 h-2 rounded-full bg-[#14f195]" />
                      Flash Loan Attacks
                    </div>
                    <div className="flex items-center gap-2">
                      <span className="w-2 h-2 rounded-full bg-[#14f195]" />
                      Oracle Manipulation
                    </div>
                  </div>
                </div>

                {/* Governance */}
                <div className="space-y-3">
                  <h4 className="font-semibold flex items-center gap-2">
                    <Users className="w-4 h-4" />
                    Insurance Council
                  </h4>
                  <div className="bg-secondary/30 rounded-lg p-4 space-y-2">
                    <div className="flex justify-between text-sm">
                      <span className="text-muted-foreground">Council Members</span>
                      <span className="font-medium">{fund.council_members.length}</span>
                    </div>
                    <div className="flex justify-between text-sm">
                      <span className="text-muted-foreground">Required Approvals</span>
                      <span className="font-medium">{fund.min_council_approvals} of {fund.council_members.length}</span>
                    </div>
                    <div className="flex justify-between text-sm">
                      <span className="text-muted-foreground">Premium Rate</span>
                      <span className="font-medium">{(fund.premium_rate_bps / 100).toFixed(2)}%</span>
                    </div>
                  </div>
                </div>

                {/* Active Claims Summary */}
                {claims.filter(c => c.status === "pending" || c.status === "under_review").length > 0 && (
                  <div className="bg-yellow-500/10 border border-yellow-500/20 rounded-lg p-4">
                    <h4 className="font-semibold text-yellow-500 mb-2 flex items-center gap-2">
                      <Clock className="w-4 h-4" />
                      Active Claims
                    </h4>
                    <p className="text-2xl font-bold text-yellow-500">
                      {claims.filter(c => c.status === "pending" || c.status === "under_review").length}
                    </p>
                  </div>
                )}
              </>
            ) : (
              <div className="text-center py-8 text-muted-foreground">
                <Shield className="w-12 h-12 mx-auto mb-3 opacity-50" />
                <p>Insurance fund data not available</p>
              </div>
            )}
          </TabsContent>

          <TabsContent value="claims" className="space-y-4">
            {loading ? (
              <div className="flex items-center justify-center py-8">
                <Loader2 className="w-6 h-6 animate-spin text-[#14f195]" />
              </div>
            ) : claims.length === 0 ? (
              <div className="text-center py-8 text-muted-foreground">
                <FileText className="w-12 h-12 mx-auto mb-3 opacity-50" />
                <p>No claims found</p>
              </div>
            ) : (
              claims.map((claim) => (
                <div 
                  key={claim.id}
                  className="border border-border rounded-lg p-4 space-y-3"
                >
                  <div className="flex items-start justify-between">
                    <div>
                      <h4 className="font-semibold">{claim.claim_type}</h4>
                      <p className="text-xs text-muted-foreground">
                        Vault: {shortAddress(claim.vault, 6)}
                      </p>
                    </div>
                    <span className={`px-2 py-1 rounded text-xs font-medium ${
                      claim.status === "pending" ? "bg-yellow-500/10 text-yellow-500" :
                      claim.status === "under_review" ? "bg-blue-500/10 text-blue-500" :
                      claim.status === "approved" ? "bg-green-500/10 text-green-500" :
                      claim.status === "paid" ? "bg-[#9945ff]/10 text-[#9945ff]" :
                      "bg-red-500/10 text-red-500"
                    }`}>
                      {claim.status}
                    </span>
                  </div>

                  <p className="text-sm text-muted-foreground">
                    {claim.description}
                  </p>

                  <div className="flex items-center justify-between text-sm">
                    <span className="font-medium">{formatSol(claim.claimed_amount)}</span>
                    <span className="text-muted-foreground">
                      Approvals: {claim.council_approvals}/{fund?.min_council_approvals || 3}
                    </span>
                  </div>

                  {/* Approval Progress */}
                  <div className="h-2 bg-secondary rounded-full overflow-hidden">
                    <div 
                      className="bg-[#14f195] h-full"
                      style={{ 
                        width: `${(claim.council_approvals / (fund?.min_council_approvals || 3)) * 100}%` 
                      }}
                    />
                  </div>

                  <div className="text-xs text-muted-foreground">
                    Submitted: {new Date(claim.submitted_at).toLocaleDateString()}
                  </div>
                </div>
              ))
            )}
          </TabsContent>

          <TabsContent value="submit" className="space-y-4">
            <SubmitClaimForm 
              userVaults={userVaults}
              onSuccess={fetchInsuranceData}
            />
          </TabsContent>
        </Tabs>
      </DialogContent>
    </Dialog>
  );
}

function SubmitClaimForm({ 
  userVaults, 
  onSuccess 
}: { 
  userVaults: string[]; 
  onSuccess: () => void;
}) {
  const [vault, setVault] = useState(userVaults[0] || "");
  const [claimType, setClaimType] = useState("SmartContractExploit");
  const [description, setDescription] = useState("");
  const [amount, setAmount] = useState("");
  const [evidence, setEvidence] = useState("");
  const [submitting, setSubmitting] = useState(false);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setSubmitting(true);
    try {
      await api.submitInsuranceClaim({
        vault_pubkey: vault,
        claim_type: claimType,
        description,
        claimed_amount: parseFloat(amount) * 1e9, // Convert SOL to lamports
        evidence_hash: evidence,
      });
      onSuccess();
      setDescription("");
      setAmount("");
      setEvidence("");
    } catch (e) {
      console.error("Failed to submit claim:", e);
    } finally {
      setSubmitting(false);
    }
  };

  if (userVaults.length === 0) {
    return (
      <div className="bg-yellow-500/10 border border-yellow-500/20 rounded-lg p-4 text-center">
        <AlertTriangle className="w-8 h-8 text-yellow-500 mx-auto mb-2" />
        <p className="font-medium text-yellow-500">No Vaults Found</p>
        <p className="text-sm text-muted-foreground mt-1">
          You need to have an active vault to submit an insurance claim.
        </p>
      </div>
    );
  }

  return (
    <form onSubmit={handleSubmit} className="space-y-4">
      <div className="space-y-2">
        <label className="text-sm font-medium">Select Vault</label>
        <select
          value={vault}
          onChange={(e) => setVault(e.target.value)}
          className="w-full px-3 py-2 bg-background border border-border rounded-md text-sm"
          required
        >
          {userVaults.map((v) => (
            <option key={v} value={v}>{shortAddress(v, 12)}</option>
          ))}
        </select>
      </div>

      <div className="space-y-2">
        <label className="text-sm font-medium">Claim Type</label>
        <select
          value={claimType}
          onChange={(e) => setClaimType(e.target.value)}
          className="w-full px-3 py-2 bg-background border border-border rounded-md text-sm"
        >
          <option value="SmartContractExploit">Smart Contract Exploit</option>
          <option value="ProtocolInsolvency">Protocol Insolvency</option>
          <option value="FlashLoanAttack">Flash Loan Attack</option>
          <option value="OracleManipulation">Oracle Manipulation</option>
          <option value="Other">Other</option>
        </select>
      </div>

      <div className="space-y-2">
        <label className="text-sm font-medium">Description</label>
        <textarea
          value={description}
          onChange={(e) => setDescription(e.target.value)}
          placeholder="Describe what happened and why you're submitting this claim..."
          className="w-full px-3 py-2 bg-background border border-border rounded-md text-sm min-h-[100px]"
          required
        />
      </div>

      <div className="space-y-2">
        <label className="text-sm font-medium">Claim Amount (SOL)</label>
        <input
          type="number"
          step="0.001"
          min="0.001"
          value={amount}
          onChange={(e) => setAmount(e.target.value)}
          placeholder="1.0"
          required
          className="w-full px-3 py-2 bg-background border border-border rounded-md text-sm"
        />
        <p className="text-xs text-muted-foreground">
          Maximum claim is 50% of the insurance fund per claim.
        </p>
      </div>

      <div className="space-y-2">
        <label className="text-sm font-medium">Evidence (IPFS Hash)</label>
        <input
          type="text"
          value={evidence}
          onChange={(e) => setEvidence(e.target.value)}
          placeholder="QmXxx... (IPFS hash of evidence files)"
          className="w-full px-3 py-2 bg-background border border-border rounded-md text-sm"
        />
        <p className="text-xs text-muted-foreground">
          Upload evidence to IPFS and provide the hash here.
        </p>
      </div>

      <button
        type="submit"
        className="w-full flex items-center justify-center gap-2 px-4 py-2 rounded-lg bg-[#14f195]/10 border border-[#14f195]/30 text-[#14f195] font-medium text-sm hover:bg-[#14f195]/20 transition-colors disabled:opacity-40 disabled:cursor-not-allowed"
        disabled={submitting || !description || !amount}
      >
        {submitting ? (
          <>
            <Loader2 className="w-4 h-4 animate-spin" />
            Submitting...
          </>
        ) : (
          <>
            <Plus className="w-4 h-4" />
            Submit Claim
          </>
        )}
      </button>
    </form>
  );
}
