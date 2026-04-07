"use client";

import { useState } from "react";
import { useWallet } from "@solana/wallet-adapter-react";
import { Dialog, DialogContent, DialogTitle, DialogTrigger } from "@radix-ui/react-dialog";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@radix-ui/react-tabs";
import { CreditCard, ArrowRightLeft, Loader2, ExternalLink } from "lucide-react";
import { api } from "@/lib/api";

interface FiatQuote {
  provider: string;
  fiat_currency: string;
  crypto_currency: string;
  fiat_amount: number;
  crypto_amount: number;
  exchange_rate: number;
  total_fee: number;
  fee_pct: number;
  valid_until: number;
}

export function FiatRampModal() {
  const { publicKey, connected } = useWallet();
  const [amount, setAmount] = useState("");
  const [currency, setCurrency] = useState("USD");
  const [loading, setLoading] = useState(false);
  const [quotes, setQuotes] = useState<FiatQuote[]>([]);
  const [selectedProvider, setSelectedProvider] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const fetchQuotes = async () => {
    if (!amount || parseFloat(amount) <= 0) {
      setError("Please enter a valid amount");
      return;
    }

    setLoading(true);
    setError(null);

    try {
      const fiatQuotes = await api.getFiatQuotes({
        fiat_currency: currency,
        crypto_currency: "SOL",
        fiat_amount: parseFloat(amount),
      });
      setQuotes(fiatQuotes.quotes || []);
    } catch (e) {
      setError("Failed to fetch quotes. Please try again.");
    } finally {
      setLoading(false);
    }
  };

  const handleBuy = (provider: string) => {
    setSelectedProvider(provider);
    
    // open provider's widget in new tab
    const walletAddress = publicKey?.toBase58() || "";
    let url = "";
    
    if (provider === "moonpay") {
      url = `https://buy.moonpay.com/?apiKey=${process.env.NEXT_PUBLIC_MOONPAY_KEY}&currencyCode=sol&baseCurrencyCode=${currency.toLowerCase()}&baseCurrencyAmount=${amount}&walletAddress=${walletAddress}`;
    } else if (provider === "transak") {
      url = `https://global.transak.com/?apiKey=${process.env.NEXT_PUBLIC_TRANSAK_KEY}&cryptoCurrencyCode=SOL&fiatCurrency=${currency}&fiatAmount=${amount}&walletAddress=${walletAddress}`;
    }
    
    if (url) {
      window.open(url, "_blank", "noopener,noreferrer");
    }
  };

  if (!connected) {
    return null;
  }

  return (
    <Dialog>
      <DialogTrigger asChild>
        <button className="flex items-center gap-2 px-4 py-2 rounded-lg border border-border hover:bg-accent transition-colors text-sm font-medium">
          <CreditCard className="w-4 h-4" />
          Buy SOL
        </button>
      </DialogTrigger>
      <DialogContent className="sm:max-w-[500px] bg-background border border-border">
        <div className="mb-4">
          <DialogTitle className="text-xl font-bold flex items-center gap-2">
            <ArrowRightLeft className="w-5 h-5" />
            Buy SOL with Fiat
          </DialogTitle>
        </div>

        <Tabs defaultValue="buy" className="w-full">
          <TabsList className="grid w-full grid-cols-2 mb-4">
            <TabsTrigger value="buy">Buy SOL</TabsTrigger>
            <TabsTrigger value="sell" disabled>Sell SOL (Coming Soon)</TabsTrigger>
          </TabsList>

          <TabsContent value="buy" className="space-y-4">
            <div className="space-y-2">
              <label htmlFor="amount" className="text-sm font-medium">Amount</label>
              <div className="flex gap-2">
                <input
                  id="amount"
                  type="number"
                  placeholder="100"
                  value={amount}
                  onChange={(e: React.ChangeEvent<HTMLInputElement>) => setAmount(e.target.value)}
                  className="flex-1 px-3 py-2 bg-background border border-border rounded-md"
                />
                <select
                  value={currency}
                  onChange={(e) => setCurrency(e.target.value)}
                  className="px-3 py-2 bg-background border border-border rounded-md"
                >
                  <option value="USD">USD</option>
                  <option value="EUR">EUR</option>
                  <option value="GBP">GBP</option>
                </select>
              </div>
            </div>

            <button 
              onClick={fetchQuotes} 
              disabled={loading || !amount}
              className="w-full px-4 py-2 bg-[#9945ff] text-white rounded-lg hover:bg-[#9945ff]/90 disabled:opacity-50 disabled:cursor-not-allowed"
            >
              {loading ? (
                <>
                  <Loader2 className="w-4 h-4 mr-2 animate-spin" />
                  Getting quotes...
                </>
              ) : (
                "Get Quotes"
              )}
            </button>

            {error && (
              <div className="p-3 bg-red-500/10 border border-red-500/20 rounded-md text-red-500 text-sm">
                {error}
              </div>
            )}

            {quotes.length > 0 && (
              <div className="space-y-3">
                <h4 className="text-sm font-medium text-muted-foreground">
                  Best rates from our partners
                </h4>
                {quotes.map((quote) => (
                  <div
                    key={quote.provider}
                    className={`p-4 border rounded-lg cursor-pointer transition-all ${
                      selectedProvider === quote.provider
                        ? "border-[#9945ff] bg-[#9945ff]/5"
                        : "border-border hover:border-[#9945ff]/50"
                    }`}
                    onClick={() => handleBuy(quote.provider)}
                  >
                    <div className="flex items-center justify-between">
                      <div className="flex items-center gap-3">
                        <div className="w-10 h-10 rounded-full bg-gradient-to-br from-[#9945ff] to-[#14f195] flex items-center justify-center text-white font-bold text-sm">
                          {quote.provider[0].toUpperCase()}
                        </div>
                        <div>
                          <p className="font-semibold capitalize">{quote.provider}</p>
                          <p className="text-sm text-muted-foreground">
                            Fee: {quote.fee_pct.toFixed(2)}%
                          </p>
                        </div>
                      </div>
                      <div className="text-right">
                        <p className="font-bold text-lg">
                          {quote.crypto_amount.toFixed(4)} SOL
                        </p>
                        <p className="text-sm text-muted-foreground">
                          Rate: ${quote.exchange_rate.toFixed(2)}
                        </p>
                      </div>
                    </div>
                    <div className="mt-3 flex items-center justify-between text-sm">
                      <span className="text-muted-foreground">
                        You pay: {quote.fiat_amount} {quote.fiat_currency}
                      </span>
                      <span className="flex items-center gap-1 text-[#14f195]">
                        Continue <ExternalLink className="w-3 h-3" />
                      </span>
                    </div>
                  </div>
                ))}
              </div>
            )}

            <div className="pt-4 border-t border-border">
              <p className="text-xs text-muted-foreground text-center">
                Powered by MoonPay and Transak. By continuing, you agree to their terms of service.
                <br />
                KYC verification may be required.
              </p>
            </div>
          </TabsContent>
        </Tabs>
      </DialogContent>
    </Dialog>
  );
}
