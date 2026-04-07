"use client";

import { useState, useEffect } from "react";
import { api } from "@/lib/api";
import { 
  Building2, 
  TrendingUp, 
  Shield, 
  Zap, 
  Leaf, 
  DollarSign,
  Info,
  ArrowUpRight,
  Filter,
  CheckCircle2,
  AlertCircle,
  Home,
  Sun,
  Wind
} from "lucide-react";

interface RWAAsset {
  symbol: string;
  name: string;
  asset_type: string;
  yield_apy: number;
  price_usd: number;
  issuer: string;
  suitability_score: number;
  recommendation: string;
}

interface RealEstateProperty {
  property_id: string;
  address: string;
  city: string;
  country: string;
  type: string;
  rental_yield_apy: number;
  total_value_usd: number;
  token_price_usd: number;
  risk_score: number;
  platform: string;
}

interface EnergyProject {
  contract_id: string;
  project_name: string;
  type: string;
  location: string;
  yield_apy: number;
  esg_score: number;
  carbon_offset_tons: number;
  capacity_mw: number;
  energy_price_per_mwh?: number;
}

interface TradFiYield {
  instrument: string;
  provider: string;
  yield_apy: number;
  minimum_deposit: number;
  fdic_insured: boolean;
  liquidity: string;
  risk_level: string;
}

export default function RWADashboard() {
  const [activeTab, setActiveTab] = useState<"treasuries" | "realestate" | "energy" | "tradfi">("treasuries");
  const [loading, setLoading] = useState(true);
  const [rwaData, setRwaData] = useState<{
    treasuries: RWAAsset[];
    real_estate: RealEstateProperty[];
    energy: EnergyProject[];
    tradfi: TradFiYield[];
  } | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [riskProfile, setRiskProfile] = useState("balanced");

  useEffect(() => {
    fetchRWAData();
  }, [riskProfile]);

  const fetchRWAData = async () => {
    try {
      setLoading(true);
      const [rwaResponse, tradfiResponse] = await Promise.all([
        api.getRWAOpportunities(riskProfile),
        api.getTradFiYields()
      ]);

      setRwaData({
        treasuries: rwaResponse.categories?.treasuries || [],
        real_estate: rwaResponse.categories?.real_estate || [],
        energy: rwaResponse.categories?.energy || [],
        tradfi: tradfiResponse.yields || []
      });
      setError(null);
    } catch (e) {
      setError("Failed to load RWA data");
    } finally {
      setLoading(false);
    }
  };

  if (loading) {
    return (
      <div className="bg-card border border-border rounded-2xl p-8">
        <div className="flex items-center justify-center gap-3">
          <div className="w-5 h-5 border-2 border-[#9945ff] border-t-transparent rounded-full animate-spin" />
          <span className="text-muted-foreground">Loading RWA opportunities...</span>
        </div>
      </div>
    );
  }

  if (error) {
    return (
      <div className="bg-red-500/10 border border-red-500/30 rounded-2xl p-6">
        <div className="flex items-center gap-2 text-red-400">
          <AlertCircle className="w-5 h-5" />
          <span>{error}</span>
        </div>
      </div>
    );
  }

  const tabs = [
    { id: "treasuries", label: "Treasuries", icon: Shield, count: rwaData?.treasuries?.length || 0 },
    { id: "realestate", label: "Real Estate", icon: Home, count: rwaData?.real_estate?.length || 0 },
    { id: "energy", label: "Energy/ESG", icon: Sun, count: rwaData?.energy?.length || 0 },
    { id: "tradfi", label: "TradFi", icon: DollarSign, count: rwaData?.tradfi?.length || 0 },
  ];

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h2 className="text-xl font-bold flex items-center gap-2">
            <Building2 className="w-5 h-5 text-[#9945ff]" />
            Real World Assets
          </h2>
          <p className="text-sm text-muted-foreground mt-1">
            Tokenized real-world investments: treasuries, real estate, energy, and traditional finance
          </p>
        </div>
        <div className="flex items-center gap-2">
          <span className="text-sm text-muted-foreground">Risk Profile:</span>
          <select 
            value={riskProfile} 
            onChange={(e) => setRiskProfile(e.target.value)}
            className="bg-background border border-border rounded-lg px-3 py-1.5 text-sm"
          >
            <option value="conservative">Conservative</option>
            <option value="balanced">Balanced</option>
            <option value="aggressive">Aggressive</option>
          </select>
        </div>
      </div>

      {/* Tabs */}
      <div className="flex gap-2 overflow-x-auto pb-2">
        {tabs.map((tab) => (
          <button
            key={tab.id}
            onClick={() => setActiveTab(tab.id as any)}
            className={`flex items-center gap-2 px-4 py-2 rounded-xl text-sm font-medium whitespace-nowrap transition-colors ${
              activeTab === tab.id
                ? "bg-[#9945ff] text-white"
                : "bg-card border border-border hover:bg-accent"
            }`}
          >
            <tab.icon className="w-4 h-4" />
            {tab.label}
            <span className="ml-1 px-1.5 py-0.5 bg-background/50 rounded text-xs">
              {tab.count}
            </span>
          </button>
        ))}
      </div>

      {/* Content */}
      <div className="bg-card border border-border rounded-2xl p-6">
        {activeTab === "treasuries" && <TreasuryList assets={rwaData?.treasuries || []} />}
        {activeTab === "realestate" && <RealEstateList properties={rwaData?.real_estate || []} />}
        {activeTab === "energy" && <EnergyList projects={rwaData?.energy || []} />}
        {activeTab === "tradfi" && <TradFiList yields={rwaData?.tradfi || []} />}
      </div>
    </div>
  );
}

function TreasuryList({ assets }: { assets: RWAAsset[] }) {
  if (assets.length === 0) {
    return <EmptyState message="No treasury products available" />;
  }

  return (
    <div className="space-y-4">
      <div className="flex items-center gap-2 text-sm text-muted-foreground mb-4">
        <Shield className="w-4 h-4" />
        <span>Tokenized US Treasuries and government bonds</span>
      </div>
      
      {assets.map((asset) => (
        <div 
          key={asset.symbol} 
          className="flex items-center justify-between p-4 bg-secondary/50 rounded-xl hover:bg-secondary transition-colors"
        >
          <div className="flex items-center gap-4">
            <div className="w-12 h-12 rounded-xl bg-[#14f195]/20 flex items-center justify-center">
              <Shield className="w-6 h-6 text-[#14f195]" />
            </div>
            <div>
              <div className="flex items-center gap-2">
                <span className="font-semibold">{asset.symbol}</span>
                <span className="text-xs text-muted-foreground">{asset.issuer}</span>
              </div>
              <p className="text-sm text-muted-foreground">{asset.name}</p>
              <div className="flex items-center gap-3 mt-1">
                <span className={`text-xs px-2 py-0.5 rounded-full ${
                  asset.suitability_score > 0.8 ? "bg-[#14f195]/20 text-[#14f195]" :
                  asset.suitability_score > 0.6 ? "bg-[#9945ff]/20 text-[#9945ff]" :
                  "bg-yellow-500/20 text-yellow-500"
                }`}>
                  Score: {Math.round(asset.suitability_score * 100)}%
                </span>
                <span className="text-xs text-muted-foreground">
                  ${asset.price_usd.toFixed(2)}
                </span>
              </div>
            </div>
          </div>
          
          <div className="text-right">
            <div className="text-lg font-bold text-[#14f195]">
              {asset.yield_apy.toFixed(2)}% APY
            </div>
            <span className={`text-xs ${
              asset.recommendation.includes("Buy") ? "text-[#14f195]" : "text-muted-foreground"
            }`}>
              {asset.recommendation}
            </span>
          </div>
        </div>
      ))}
    </div>
  );
}

function RealEstateList({ properties }: { properties: RealEstateProperty[] }) {
  if (properties.length === 0) {
    return <EmptyState message="No real estate properties available" />;
  }

  return (
    <div className="space-y-4">
      <div className="flex items-center gap-2 text-sm text-muted-foreground mb-4">
        <Home className="w-4 h-4" />
        <span>Tokenized real estate from RealT and other platforms</span>
      </div>
      
      {properties.map((property) => (
        <div 
          key={property.property_id}
          className="p-4 bg-secondary/50 rounded-xl hover:bg-secondary transition-colors"
        >
          <div className="flex items-start justify-between">
            <div className="flex items-start gap-4">
              <div className="w-12 h-12 rounded-xl bg-[#9945ff]/20 flex items-center justify-center">
                <Building2 className="w-6 h-6 text-[#9945ff]" />
              </div>
              <div>
                <p className="font-medium">{property.address}</p>
                <p className="text-sm text-muted-foreground">
                  {property.city}, {property.country} • {property.type}
                </p>
                <div className="flex items-center gap-3 mt-2">
                  <span className="text-xs bg-background px-2 py-1 rounded">
                    Risk: {property.risk_score}/10
                  </span>
                  <span className="text-xs text-muted-foreground">
                    Platform: {property.platform}
                  </span>
                </div>
              </div>
            </div>
            
            <div className="text-right">
              <div className="text-lg font-bold text-[#14f195]">
                {property.rental_yield_apy.toFixed(1)}% Yield
              </div>
              <p className="text-xs text-muted-foreground">
                Token: ${property.token_price_usd.toFixed(0)}
              </p>
              <p className="text-xs text-muted-foreground">
                Value: ${(property.total_value_usd / 1000).toFixed(0)}k
              </p>
            </div>
          </div>
        </div>
      ))}
    </div>
  );
}

function EnergyList({ projects }: { projects: EnergyProject[] }) {
  if (projects.length === 0) {
    return <EmptyState message="No energy projects available" />;
  }

  return (
    <div className="space-y-4">
      <div className="flex items-center gap-2 text-sm text-muted-foreground mb-4">
        <Sun className="w-4 h-4" />
        <span>Renewable energy and ESG investment opportunities</span>
      </div>
      
      {projects.map((project) => (
        <div 
          key={project.contract_id}
          className="p-4 bg-secondary/50 rounded-xl hover:bg-secondary transition-colors"
        >
          <div className="flex items-start justify-between">
            <div className="flex items-start gap-4">
              <div className={`w-12 h-12 rounded-xl flex items-center justify-center ${
                project.type === "solar" ? "bg-yellow-500/20" :
                project.type === "wind" ? "bg-blue-500/20" :
                "bg-green-500/20"
              }`}>
                {project.type === "solar" ? <Sun className="w-6 h-6 text-yellow-500" /> :
                 project.type === "wind" ? <Wind className="w-6 h-6 text-blue-500" /> :
                 <Zap className="w-6 h-6 text-green-500" />}
              </div>
              <div>
                <p className="font-medium">{project.project_name}</p>
                <p className="text-sm text-muted-foreground">
                  {project.location} • {project.capacity_mw} MW
                </p>
                <div className="flex items-center gap-3 mt-2">
                  <span className="text-xs bg-[#14f195]/20 text-[#14f195] px-2 py-1 rounded">
                    ESG: {project.esg_score}/10
                  </span>
                  <span className="text-xs text-muted-foreground">
                    {project.carbon_offset_tons.toFixed(0)} tons CO₂/yr
                  </span>
                </div>
              </div>
            </div>
            
            <div className="text-right">
              <div className="text-lg font-bold text-[#14f195]">
                {project.yield_apy.toFixed(1)}% APY
              </div>
              <p className="text-xs text-muted-foreground">
                ${project.energy_price_per_mwh}/MWh
              </p>
            </div>
          </div>
        </div>
      ))}
    </div>
  );
}

function TradFiList({ yields }: { yields: TradFiYield[] }) {
  if (yields.length === 0) {
    return <EmptyState message="No TradFi yields available" />;
  }

  return (
    <div className="space-y-4">
      <div className="flex items-center gap-2 text-sm text-muted-foreground mb-4">
        <DollarSign className="w-4 h-4" />
        <span>Traditional finance yields for comparison</span>
      </div>
      
      {yields.map((item, idx) => (
        <div 
          key={idx}
          className="flex items-center justify-between p-4 bg-secondary/50 rounded-xl hover:bg-secondary transition-colors"
        >
          <div className="flex items-center gap-4">
            <div className={`w-12 h-12 rounded-xl flex items-center justify-center ${
              item.fdic_insured ? "bg-[#14f195]/20" : "bg-yellow-500/20"
            }`}>
              {item.fdic_insured ? 
                <CheckCircle2 className="w-6 h-6 text-[#14f195]" /> :
                <Info className="w-6 h-6 text-yellow-500" />
              }
            </div>
            <div>
              <div className="flex items-center gap-2">
                <span className="font-semibold capitalize">{item.instrument}</span>
                {item.fdic_insured && (
                  <span className="text-xs bg-[#14f195]/20 text-[#14f195] px-2 py-0.5 rounded">
                    FDIC
                  </span>
                )}
              </div>
              <p className="text-sm text-muted-foreground">{item.provider}</p>
              <div className="flex items-center gap-3 mt-1">
                <span className="text-xs text-muted-foreground">
                  Min: ${item.minimum_deposit.toLocaleString()}
                </span>
                <span className="text-xs text-muted-foreground capitalize">
                  {item.liquidity} liquidity
                </span>
              </div>
            </div>
          </div>
          
          <div className="text-right">
            <div className="text-lg font-bold text-[#14f195]">
              {item.yield_apy.toFixed(2)}% APY
            </div>
            <span className="text-xs text-muted-foreground capitalize">
              {item.risk_level} risk
            </span>
          </div>
        </div>
      ))}
    </div>
  );
}

function EmptyState({ message }: { message: string }) {
  return (
    <div className="flex flex-col items-center justify-center py-12 text-center">
      <Info className="w-12 h-12 text-muted-foreground mb-4" />
      <p className="text-muted-foreground">{message}</p>
      <p className="text-sm text-muted-foreground mt-2">
        Enable RWA integration in settings to see opportunities
      </p>
    </div>
  );
}
