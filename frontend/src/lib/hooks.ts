import { useQuery } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import { useSearchParams } from "react-router";
import { api } from "./api";
import type { Camera, Employee, Shift, Warehouse } from "./types";

/** Filtrlar URL'da saqlanadi: sahifa yangilansa yoki havola ulashilsa ham yo'qolmaydi. */
export function useFilters() {
  const [sp, setSp] = useSearchParams();
  return {
    sp, get: (k: string) => sp.get(k) ?? "",
    set: (o: Record<string, string | string[] | null>) => setSp((p) => {
      const n = new URLSearchParams(p);
      if (!("page" in o)) n.delete("page");
      for (const [k, v] of Object.entries(o)) { n.delete(k); if (Array.isArray(v)) v.forEach((x) => n.append(k, x)); else if (v) n.set(k, v); }
      return n;
    }, { replace: true }),
  };
}
export function useSearchBox(value: string, commit: (v: string) => void) {
  const [v, setV] = useState(value), latest = useRef(commit);
  latest.current = commit;   // kutish paytida boshqa filtr o'zgargan bo'lsa, eski filtr qaytib qolmasin
  useEffect(() => { if (v === value) return; const t = setTimeout(() => latest.current(v), 350); return () => clearTimeout(t); }, [v]); // eslint-disable-line
  return { value: v, onChange: (e: { target: { value: string } }) => setV(e.target.value) };
}
export const useWarehouses = () => useQuery({ queryKey: ["warehouses"], queryFn: () => api.get<Warehouse[]>("/warehouses"), staleTime: 60_000 });
export const useShifts = () => useQuery({ queryKey: ["shifts"], queryFn: () => api.get<Shift[]>("/shifts"), staleTime: 60_000 });
export const useEmployees = (enabled = true) => useQuery({ queryKey: ["employees", "active"], queryFn: () => api.get<Employee[]>("/employees?status=active"), enabled });
export const useCameras = (enabled = true, every = 15_000) => useQuery({ queryKey: ["cameras"], queryFn: () => api.get<Camera[]>("/cameras"), refetchInterval: every, enabled });
