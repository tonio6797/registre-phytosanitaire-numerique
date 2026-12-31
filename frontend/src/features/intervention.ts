import { useQuery } from "@tanstack/react-query";
import { api, type Intervention } from "../lib/api";

export const useIntervention = (id: string, enabled = true) =>
  useQuery({
    queryKey: ["intervention", id],
    queryFn: () => api<Intervention>("GET", `/interventions/${encodeURIComponent(id)}`),
    // Relire pendant la frappe ne doit pas changer le point de départ.
    refetchOnWindowFocus: false,
    enabled,
  });
