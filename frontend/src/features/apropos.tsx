import { useQuery } from "@tanstack/react-query";
import { Chargement } from "../components/Chargement";
import { api, type VersionInstallee } from "../lib/api";

const DEPOT = "https://github.com/tonio6797/registre-phytosanitaire-numerique";

/** Version installée, nouveautés et licence (ADM-14). Visible par tous les rôles. */
export function APropos() {
  const version = useQuery({
    queryKey: ["version"],
    queryFn: () => api<VersionInstallee>("GET", "/version"),
  });
  return (
    <>
      <Chargement requete={version}>
        {(v) => (
          <dl className="donnees">
            <dt>Version</dt>
            <dd className="mono">{v.version}</dd>
            <dt>Licence</dt>
            <dd>AGPL-3.0</dd>
          </dl>
        )}
      </Chargement>
      <p>Indiquez ce numéro si vous signalez un problème.</p>
      <p>
        <a href={`${DEPOT}/blob/main/NOUVEAUTES.md`} target="_blank" rel="noreferrer">
          Nouveautés de chaque version (GitHub)
        </a>
      </p>
      <p>
        <a href={DEPOT} target="_blank" rel="noreferrer">
          Code source et aide (GitHub)
        </a>
      </p>
    </>
  );
}
