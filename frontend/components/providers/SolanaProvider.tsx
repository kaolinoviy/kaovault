"use client";

import { FC, ReactNode, useMemo } from "react";
import { ConnectionProvider, WalletProvider } from "@solana/wallet-adapter-react";
import { WalletModalProvider } from "@solana/wallet-adapter-react-ui";
import {
  PhantomWalletAdapter,
  SolflareWalletAdapter,
  LedgerWalletAdapter,
} from "@solana/wallet-adapter-wallets";
import { SOLANA_RPC } from "@/lib/constants";

interface Props {
  children: ReactNode;
}

const SolanaProvider: FC<Props> = ({ children }) => {
  const wallets = useMemo(
    () => [
      // explicit adapters for wallets without wallet standard support
      new PhantomWalletAdapter(),
      new SolflareWalletAdapter(),
      // hardware wallet - required explicit adapter (no wallet standard)
      new LedgerWalletAdapter(),
      // note: backpack, glow, coinbase wallet, trust wallet and any wallet
      // implementing the wallet standard are auto-detected by the adapter
      // library and appear in the connect modal without explicit registration.
    ],
    []
  );

  return (
    <ConnectionProvider endpoint={SOLANA_RPC}>
      <WalletProvider wallets={wallets} autoConnect>
        <WalletModalProvider>{children}</WalletModalProvider>
      </WalletProvider>
    </ConnectionProvider>
  );
};

export default SolanaProvider;
