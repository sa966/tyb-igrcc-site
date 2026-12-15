import { useEffect, useState } from "react";
import NetInfo from "@react-native-community/netinfo";

export interface Connectivity {
  isConnected: boolean;
  queued: number;
}

/** Live connectivity + offline-queue count for the sync banner. */
export function useConnectivity(): Connectivity {
  const [state, setState] = useState<Connectivity>({ isConnected: true, queued: 0 });

  useEffect(() => {
    const sub = NetInfo.addEventListener((net) => {
      setState((prev) => ({
        isConnected: net.isConnected ?? true,
        queued: prev.queued,
      }));
    });
    return () => sub();
  }, []);

  return state;
}
