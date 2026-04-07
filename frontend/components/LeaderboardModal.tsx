"use client";

import { useState, useEffect } from "react";
import { useWallet } from "@solana/wallet-adapter-react";
import { Dialog, DialogContent, DialogTitle, DialogTrigger } from "@radix-ui/react-dialog";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@radix-ui/react-tabs";
import { 
  Trophy, 
  TrendingUp, 
  TrendingDown,
  Target,
  Activity,
  Shield,
  Loader2,
  ExternalLink,
  Filter
} from "lucide-react";
import { api } from "@/lib/api";
import { shortAddress } from "@/lib/solana";

interface LeaderboardVault {
  rank: number;
  vault_pubkey: string;
  risk_profile: string;
  total_return_pct: number;
  sharpe_ratio: number;
  max_drawdown_pct: number;
  win_rate_pct: number;
  total_decisions: number;
  rank_score: number;
}

export function LeaderboardModal() {
  const { connected } = useWallet();
  const [activeTab, setActiveTab] = useState("all");
  const [vaults, setVaults] = useState<LeaderboardVault[]>([]);
  const [loading, setLoading] = useState(false);
  const [userRank, setUserRank] = useState<number | null>(null);

  useEffect(() => {
    fetchLeaderboard();
  }, [activeTab]);

  const fetchLeaderboard = async () => {
    setLoading(true);
    try {
      const data = await api.getLeaderboard(activeTab === "all" ? "all" : activeTab);
      setVaults(data.vaults);
      
      // check if user has a vault in the leaderboard
      // this would need to be implemented with actual user vault lookup
    } catch (e) {
      console.error("Failed to fetch leaderboard:", e);
    } finally {
      setLoading(false);
    }
  };

  const getRiskColor = (profile: string) => {
    switch (profile.toLowerCase()) {
      case "conservative": return "text-[#14f195]";
      case "balanced": return "text-[#9945ff]";
      case "aggressive": return "text-[#f97316]";
      default: return "text-muted-foreground";
    }
  };

  const getRiskBg = (profile: string) => {
    switch (profile.toLowerCase()) {
      case "conservative": return "bg-[#14f195]/10";
      case "balanced": return "bg-[#9945ff]/10";
      case "aggressive": return "bg-[#f97316]/10";
      default: return "bg-secondary";
    }
  };

  return (
    <Dialog>
      <DialogTrigger asChild>
        <button className="flex items-center gap-2 px-4 py-2 rounded-lg border border-border hover:bg-accent transition-colors text-sm font-medium">
          <Trophy className="w-4 h-4" />
          Leaderboard
        </button>
      </DialogTrigger>
      <DialogContent className="sm:max-w-[800px] bg-background border border-border max-h-[90vh] overflow-y-auto">
        <div className="mb-4">
          <DialogTitle className="text-xl font-bold flex items-center gap-2">
            <Trophy className="w-5 h-5 text-yellow-500" />
            Social Trading Leaderboard
          </DialogTitle>
        </div>

        <div className="space-y-4">
          {/* Description */}
          <p className="text-sm text-muted-foreground">
            Top-performing vaults ranked by risk-adjusted returns. 
            Filter by risk profile to find strategies that match your goals.
          </p>

          {/* Risk Filter Tabs */}
          <Tabs value={activeTab} onValueChange={setActiveTab}>
            <TabsList className="grid w-full grid-cols-4">
              <TabsTrigger value="all" className="gap-2">
                <Filter className="w-4 h-4" />
                All
              </TabsTrigger>
              <TabsTrigger value="conservative" className="text-[#14f195]">
                Conservative
              </TabsTrigger>
              <TabsTrigger value="balanced" className="text-[#9945ff]">
                Balanced
              </TabsTrigger>
              <TabsTrigger value="aggressive" className="text-[#f97316]">
                Aggressive
              </TabsTrigger>
            </TabsList>
          </Tabs>

          {/* Leaderboard Table */}
          {loading ? (
            <div className="flex items-center justify-center py-12">
              <Loader2 className="w-8 h-8 animate-spin text-[#9945ff]" />
            </div>
          ) : vaults.length === 0 ? (
            <div className="text-center py-12 text-muted-foreground">
              <Trophy className="w-12 h-12 mx-auto mb-3 opacity-50" />
              <p>No public vaults on the leaderboard yet</p>
              <p className="text-sm mt-1">
                Make your vault public in settings to appear here
              </p>
            </div>
          ) : (
            <div className="border border-border rounded-lg overflow-hidden">
              {/* Header */}
              <div className="grid grid-cols-12 gap-2 p-3 bg-muted/50 text-xs font-medium text-muted-foreground border-b border-border">
                <div className="col-span-1">#</div>
                <div className="col-span-3">Vault</div>
                <div className="col-span-2 text-right">Return</div>
                <div className="col-span-2 text-right">Sharpe</div>
                <div className="col-span-2 text-right">Win Rate</div>
                <div className="col-span-2 text-right">Risk</div>
              </div>

              {/* Rows */}
              <div className="divide-y divide-border">
                {vaults.map((vault) => (
                  <div 
                    key={vault.vault_pubkey}
                    className="grid grid-cols-12 gap-2 p-3 items-center hover:bg-accent/50 transition-colors"
                  >
                    {/* Rank */}
                    <div className="col-span-1">
                      {vault.rank <= 3 ? (
                        <span className={`inline-flex items-center justify-center w-6 h-6 rounded-full text-xs font-bold ${
                          vault.rank === 1 ? "bg-yellow-500/20 text-yellow-500" :
                          vault.rank === 2 ? "bg-gray-400/20 text-gray-400" :
                          "bg-orange-600/20 text-orange-600"
                        }`}>
                          {vault.rank}
                        </span>
                      ) : (
                        <span className="text-muted-foreground text-sm">{vault.rank}</span>
                      )}
                    </div>

                    {/* Vault */}
                    <div className="col-span-3">
                      <p className="font-medium text-sm">{shortAddress(vault.vault_pubkey, 8)}</p>
                      <p className="text-xs text-muted-foreground">
                        {vault.total_decisions} decisions
                      </p>
                    </div>

                    {/* Return */}
                    <div className="col-span-2 text-right">
                      <p className={`font-semibold ${vault.total_return_pct >= 0 ? "text-[#14f195]" : "text-red-500"}`}>
                        {vault.total_return_pct >= 0 ? "+" : ""}
                        {vault.total_return_pct.toFixed(2)}%
                      </p>
                      <p className="text-xs text-muted-foreground">
                        30d return
                      </p>
                    </div>

                    {/* Sharpe */}
                    <div className="col-span-2 text-right">
                      <p className="font-medium">{vault.sharpe_ratio.toFixed(2)}</p>
                      <p className="text-xs text-muted-foreground">
                        risk-adjusted
                      </p>
                    </div>

                    {/* Win Rate */}
                    <div className="col-span-2 text-right">
                      <p className="font-medium">{vault.win_rate_pct.toFixed(1)}%</p>
                      <p className="text-xs text-muted-foreground">
                        profitable trades
                      </p>
                    </div>

                    {/* Risk Profile */}
                    <div className="col-span-2 text-right">
                      <span className={`inline-flex items-center gap-1 px-2 py-1 rounded text-xs font-medium ${getRiskBg(vault.risk_profile)} ${getRiskColor(vault.risk_profile)}`}>
                        <Target className="w-3 h-3" />
                        {vault.risk_profile}
                      </span>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* Stats Summary */}
          {!loading && vaults.length > 0 && (
            <div className="grid grid-cols-4 gap-4 pt-4 border-t border-border">
              <div className="text-center">
                <p className="text-2xl font-bold text-[#14f195]">
                  {vaults.filter(v => v.total_return_pct > 0).length}
                </p>
                <p className="text-xs text-muted-foreground">Profitable Vaults</p>
              </div>
              <div className="text-center">
                <p className="text-2xl font-bold">
                  {(vaults.reduce((acc, v) => acc + v.total_return_pct, 0) / vaults.length).toFixed(2)}%
                </p>
                <p className="text-xs text-muted-foreground">Avg Return</p>
              </div>
              <div className="text-center">
                <p className="text-2xl font-bold">
                  {(vaults.reduce((acc, v) => acc + v.sharpe_ratio, 0) / vaults.length).toFixed(2)}
                </p>
                <p className="text-xs text-muted-foreground">Avg Sharpe</p>
              </div>
              <div className="text-center">
                <p className="text-2xl font-bold">
                  {vaults.reduce((acc, v) => acc + v.total_decisions, 0).toLocaleString()}
                </p>
                <p className="text-xs text-muted-foreground">Total Decisions</p>
              </div>
            </div>
          )}

          {/* CTA */}
          <div className="bg-[#9945ff]/10 border border-[#9945ff]/20 rounded-lg p-4">
            <div className="flex items-start gap-3">
              <Activity className="w-5 h-5 text-[#9945ff] shrink-0 mt-0.5" />
              <div>
                <p className="font-medium text-[#9945ff]">Want to appear on the leaderboard?</p>
                <p className="text-sm text-muted-foreground mt-1">
                  Enable &quot;Public Strategy&quot; in your vault settings to share your 
                  performance and compete for the top spot.
                </p>
              </div>
            </div>
          </div>
        </div>
      </DialogContent>
    </Dialog>
  );
}
