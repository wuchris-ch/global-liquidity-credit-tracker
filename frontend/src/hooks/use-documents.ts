import { useQuery } from "@tanstack/react-query";
import api from "@/lib/api";

const FIVE_MINUTES = 5 * 60 * 1000;

export function useFedWatch() {
  return useQuery({ queryKey: ["fed"], queryFn: () => api.getFedWatch(), staleTime: FIVE_MINUTES, retry: 1 });
}

export function useCrypto() {
  return useQuery({ queryKey: ["crypto"], queryFn: () => api.getCrypto(), staleTime: FIVE_MINUTES, retry: 1 });
}

export function useMacro() {
  return useQuery({ queryKey: ["macro"], queryFn: () => api.getMacro(), staleTime: FIVE_MINUTES, retry: 1 });
}

export function useAhead() {
  return useQuery({ queryKey: ["ahead"], queryFn: () => api.getAhead(), staleTime: FIVE_MINUTES, retry: 1 });
}

export function useDrivers() {
  return useQuery({ queryKey: ["glci-drivers"], queryFn: () => api.getDrivers(), staleTime: FIVE_MINUTES, retry: 1 });
}

export function useInputFreshness() {
  return useQuery({
    queryKey: ["glci-freshness"],
    queryFn: () => api.getGLCIFreshness(),
    staleTime: FIVE_MINUTES,
    retry: 1,
  });
}
