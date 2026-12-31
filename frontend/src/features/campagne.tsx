import { useQuery, useQueryClient } from "@tanstack/react-query";
import { createContext, useContext, useEffect, useState, type ReactNode } from "react";
import { useLocation, useMatch, useSearchParams } from "react-router";
import { Chargement } from "../components/Chargement";
import { Message } from "../components/Message";
import { api, type Campagnes, type Etablissement } from "../lib/api";
import { useEtablissements } from "./etablissements";
import { exploitationChoisie } from "./exploitation";
import { useIntervention } from "./intervention";

interface Choix {
  /** Par exploitation. Absente : la campagne par défaut. */
  choisies: Readonly<Record<number, number>>;
  noter: (exploitation: number, annee: number | null) => void;
}

const Contexte = createContext<Choix>({ choisies: {}, noter: () => undefined });

/**
 * Campagne consultée (ADM-13). Elle tient d'une page à l'autre, mais pas à la réouverture :
 * on ne doit pas rester sur une vieille campagne sans le voir.
 */
export function CampagneConsultee({ children }: { children: ReactNode }) {
  const [choisies, setChoisies] = useState<Choix["choisies"]>({});
  const noter = (exploitation: number, annee: number | null) =>
    setChoisies(({ [exploitation]: _, ...autres }) => (annee === null ? autres : { ...autres, [exploitation]: annee }));
  return <Contexte value={{ choisies, noter }}>{children}</Contexte>;
}

// Sous « ift » : une saisie, une correction ou une date de vendange la relit.
const cle = (exploitation: number) => ["registre", exploitation, "ift", "choix"];

export function useCampagnes(exploitation: number | undefined) {
  return useQuery({
    queryKey: cle(exploitation ?? 0),
    queryFn: () => api<Campagnes>("GET", `/campagnes?etablissement_id=${exploitation}`),
    enabled: exploitation !== undefined,
  });
}

/** Change la campagne consultée. Revenir à celle par défaut, c'est la suivre à nouveau. */
export function useChangerCampagne() {
  const { noter } = useContext(Contexte);
  const cache = useQueryClient();
  return (exploitation: number, annee: number) =>
    noter(exploitation, cache.getQueryData<Campagnes>(cle(exploitation))?.defaut === annee ? null : annee);
}

/** Une campagne qui n'est pas proposée, d'un vieux favori par exemple, laisse place à celle par défaut. */
const retenue = (lues: Campagnes, choisie: number | undefined) =>
  lues.campagnes.find((c) => c.annee === choisie) ?? lues.campagnes.find((c) => c.annee === lues.defaut)!;

/** Vide tant que les campagnes ne sont pas lues. */
export function useAnnee(exploitation: number): number | undefined {
  const { choisies } = useContext(Contexte);
  const lues = useCampagnes(exploitation).data;
  return lues && retenue(lues, choisies[exploitation]).annee;
}

interface Props {
  exploitation: Etablissement;
  /** `passee` : antérieure à la dernière traitée ou importée. */
  children: (annee: number, passee: boolean, campagne: Campagnes["campagnes"][number]) => ReactNode;
}

export function AvecCampagne({ exploitation, children }: Props) {
  const { choisies } = useContext(Contexte);
  return (
    <Chargement requete={useCampagnes(exploitation.id)}>
      {(lues) => {
        const c = retenue(lues, choisies[exploitation.id]);
        return children(c.annee, c.annee < lues.defaut, c);
      }}
    </Chargement>
  );
}

/** Dit d'où part une correction du parcellaire (PAR-7). */
export function Portee({ annee, passee }: { annee: number; passee: boolean }) {
  return passee ? (
    <Message niveau="avertissement">
      Vous modifiez une campagne passée, {annee}. La correction vaut aussi pour les campagnes suivantes, sauf si la
      parcelle y a déjà été corrigée ou importée à nouveau.
    </Message>
  ) : (
    <p className="aide">S'applique à partir de la campagne {annee}. Les précédentes ne changent pas.</p>
  );
}

/** Dans l'en-tête. L'exploitation est celle de la page. */
export function MenuCampagne() {
  const { choisies } = useContext(Contexte);
  const changer = useChangerCampagne();
  const [adresse, setAdresse] = useSearchParams();
  const { pathname } = useLocation();
  const tous = useEtablissements().data ?? [];
  // L'export et l'IFT s'ouvrent aussi pour une exploitation inactive.
  const choisie = exploitationChoisie(tous, adresse, /^\/(export|ift)\b/.test(pathname))?.id;
  // L'adresse d'un traitement ne nomme pas son exploitation : c'est lui qui la donne.
  const ouvert = useMatch("/traitements/:id/*")?.params.id;
  const plusieurs = tous.filter((e) => e.type === "exploitation").length > 1;
  const duTraitement = plusieurs && ouvert !== undefined && ouvert !== "nouveau";
  const traitement = useIntervention(ouvert ?? "", duTraitement).data;
  const id = duTraitement ? traitement?.etablissement_id : choisie;
  const lues = useCampagnes(id).data;

  // Un ancien favori porte la campagne dans son adresse.
  const demandee = adresse.get("campagne");
  useEffect(() => {
    if (demandee === null || id === undefined || !lues) return;
    if (/^20\d\d$/.test(demandee)) changer(id, Number(demandee));
    setAdresse(
      (avant) => {
        const sans = new URLSearchParams(avant);
        sans.delete("campagne");
        return sans;
      },
      { replace: true },
    );
    // Une fois par adresse : recommencer à chaque rendu retarderait sans fin le changement de page.
  }, [demandee, id, lues !== undefined]);

  if (id === undefined || !lues) return null;
  const { annee } = retenue(lues, choisies[id]);
  return (
    <>
      <select
        className="entete-campagne"
        aria-label="Campagne"
        value={annee}
        onChange={(e) => changer(id, Number(e.target.value))}
      >
        {lues.campagnes.map((c) => (
          <option key={c.annee} value={c.annee}>
            Campagne {c.annee}
          </option>
        ))}
      </select>
      {annee < lues.defaut && (
        <p className="entete-passee" role="status">
          <strong>Campagne passée.</strong>{" "}
          <button className="lien" type="button" onClick={() => changer(id, lues.defaut)}>
            Revenir à {lues.defaut}
          </button>
        </p>
      )}
    </>
  );
}
