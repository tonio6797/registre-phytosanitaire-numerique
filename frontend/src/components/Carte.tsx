import {
  GeolocateControl,
  LngLatBounds,
  Map as CarteLibre,
  Marker,
  NavigationControl,
  setWorkerUrl,
  type ExpressionSpecification,
  type GeoJSONSource,
  type StyleSpecification,
} from "maplibre-gl";
import "maplibre-gl/dist/maplibre-gl.css";
// Servi par l'instance : la politique de sécurité refuse un worker fabriqué à la volée.
import adresseWorker from "maplibre-gl/dist/maplibre-gl-worker.mjs?url";
import { useEffect, useRef, useState } from "react";
import type { Contour } from "../lib/api";
import { Message } from "./Message";

setWorkerUrl(adresseWorker);

export interface Repere {
  cle: string;
  libelle: string;
  contour: Contour | null;
  longitude: number | null;
  latitude: number | null;
}

export interface Position {
  longitude: number;
  latitude: number;
}

export interface CarteProps {
  reperes: Repere[];
  selection?: ReadonlySet<string>;
  /** Repères à cadrer tant que rien n'est sélectionné. Tous, si elle est vide. */
  zone?: ReadonlySet<string>;
  /** Parcelle cadastrale à situer, tracée en pointillés. On ne peut pas la toucher. */
  trace?: Contour | null;
  /** Filtre en cours, vide s'il n'y en a pas. Quand il change, la carte montre tous les repères, même s'ils restent les mêmes. */
  filtre?: string;
  toucher?: (cle: string) => void;
  /** Position à placer, pour une parcelle sans contour. */
  position?: Position | null;
  placer?: (position: Position) => void;
}

const FONDS = {
  photo: { nom: "Photo", couche: "ORTHOIMAGERY.ORTHOPHOTOS", format: "image/jpeg" },
  plan: { nom: "Plan", couche: "GEOGRAPHICALGRIDSYSTEMS.PLANIGNV2", format: "image/png" },
};
type Fond = keyof typeof FONDS;
/** Fond transparent, à poser sur la photo ou le plan. Un repère : nos contours n'en dépendent pas. */
const CADASTRE = { couche: "CADASTRALPARCELS.PARCELLAIRE_EXPRESS", format: "image/png" };

const tuiles = ({ couche, format }: { couche: string; format: string }) =>
  "https://data.geopf.fr/wmts?SERVICE=WMTS&REQUEST=GetTile&VERSION=1.0.0" +
  `&LAYER=${couche}&STYLE=normal&TILEMATRIXSET=PM&FORMAT=${format}` +
  "&TILEMATRIX={z}&TILEROW={y}&TILECOL={x}";

// Couleurs fixes : elles se lisent sur la photo, quel que soit le thème.
const SOMBRE = "#17211c";
const CHOISIE = "#0b5c6b";
const CADASTRALE = "#ffb000";
/** Demi-largeur de la zone tactile, en pixels. */
const DOIGT = 24;
const vide = { type: "FeatureCollection" as const, features: [] };

/** Plus fin de loin : sinon le trait recouvre les petites parcelles. */
const epaisseur = (bordure: number): ExpressionSpecification => [
  "interpolate",
  ["linear"],
  ["zoom"],
  12,
  ["case", ["get", "choisie"], 2.5 + bordure, 1 + bordure / 2],
  16,
  ["case", ["get", "choisie"], 5 + bordure, 3 + bordure],
];

const style: StyleSpecification = {
  version: 8,
  sources: {
    photo: { type: "raster", tiles: [tuiles(FONDS.photo)], tileSize: 256, maxzoom: 19, attribution: "© IGN" },
    plan: { type: "raster", tiles: [tuiles(FONDS.plan)], tileSize: 256, maxzoom: 18, attribution: "© IGN" },
    cadastre: { type: "raster", tiles: [tuiles(CADASTRE)], tileSize: 256, maxzoom: 19, attribution: "© IGN" },
    contours: { type: "geojson", data: vide },
    points: { type: "geojson", data: vide },
    trace: { type: "geojson", data: vide },
  },
  layers: [
    { id: "neutre", type: "background", paint: { "background-color": "#c9d1cb" } },
    { id: "photo", type: "raster", source: "photo" },
    { id: "plan", type: "raster", source: "plan", layout: { visibility: "none" } },
    { id: "cadastre", type: "raster", source: "cadastre", layout: { visibility: "none" } },
    {
      id: "surface",
      type: "fill",
      source: "contours",
      paint: {
        "fill-color": ["case", ["get", "choisie"], CHOISIE, "#ffffff"],
        "fill-opacity": ["interpolate", ["linear"], ["zoom"], 13, ["case", ["get", "choisie"], 0.9, 0.4], 16, ["case", ["get", "choisie"], 0.45, 0.1]],
      },
    },
    {
      id: "bord-sombre",
      type: "line",
      source: "contours",
      paint: { "line-color": ["case", ["get", "choisie"], "#ffffff", SOMBRE], "line-width": epaisseur(2) },
    },
    {
      id: "bord",
      type: "line",
      source: "contours",
      paint: { "line-color": ["case", ["get", "choisie"], CHOISIE, "#ffffff"], "line-width": epaisseur(0) },
    },
    {
      id: "trace-sombre",
      type: "line",
      source: "trace",
      paint: { "line-color": SOMBRE, "line-width": 6 },
    },
    {
      id: "trace",
      type: "line",
      source: "trace",
      paint: { "line-color": CADASTRALE, "line-width": 4, "line-dasharray": [2, 1.5] },
    },
    {
      id: "point",
      type: "circle",
      source: "points",
      filter: ["!", ["get", "contour"]],
      paint: {
        "circle-radius": 9,
        "circle-color": ["case", ["get", "choisie"], CHOISIE, "#ffffff"],
        "circle-stroke-color": ["case", ["get", "choisie"], "#ffffff", SOMBRE],
        "circle-stroke-width": 3,
      },
    },
    {
      id: "nom",
      type: "symbol",
      source: "points",
      // Une parcelle choisie garde sa coche à toute échelle ; les noms attendent d'avoir la place.
      layout: {
        "text-field": [
          "step",
          ["zoom"],
          ["case", ["get", "choisie"], "✓", ""],
          15,
          ["case", ["get", "choisie"], ["concat", "✓ ", ["get", "libelle"]], ["get", "libelle"]],
        ],
        "text-font": ["Atkinson Hyperlegible Next", "sans-serif"],
        "text-size": 15,
        "text-max-width": 8,
        "text-variable-anchor": ["center", "top", "bottom"],
        "text-radial-offset": 0.8,
      },
      paint: { "text-color": SOMBRE, "text-halo-color": "#ffffff", "text-halo-width": 2 },
    },
  ],
};

const TEXTES = {
  "NavigationControl.ZoomIn": "Agrandir",
  "NavigationControl.ZoomOut": "Réduire",
  "GeolocateControl.FindMyLocation": "Me localiser",
  "GeolocateControl.LocationNotAvailable": "Position indisponible",
  "Map.Title": "Carte des parcelles",
};

function emprise(reperes: Repere[]): LngLatBounds | null {
  const limites = new LngLatBounds();
  for (const r of reperes) {
    if (r.contour) for (const [exterieur] of r.contour) exterieur?.forEach((p) => limites.extend(p));
    else if (r.longitude !== null && r.latitude !== null) limites.extend([r.longitude, r.latitude]);
  }
  return limites.isEmpty() ? null : limites;
}

export default function Carte(props: CarteProps) {
  const { reperes, selection, zone, trace = null, filtre = "", position, placer } = props;
  const cadre = useRef<HTMLDivElement>(null);
  const [carte, setCarte] = useState<CarteLibre | null>(null);
  const [panne, setPanne] = useState(false);
  const [enPanne, setEnPanne] = useState<ReadonlySet<string>>(new Set());
  const [fond, setFond] = useState<Fond>("photo");
  const [cadastre, setCadastre] = useState(false);
  const actuel = useRef(props);
  /** Heure du dernier toucher sur une parcelle. */
  const touchee = useRef(-Infinity);
  /** Filtre et parcelles affichées au dernier cadrage. Nul tant que la carte n'a pas été cadrée. */
  const cadrees = useRef<string | null>(null);
  useEffect(() => {
    actuel.current = props;
  });
  const placement = placer !== undefined;

  useEffect(() => {
    let creee: CarteLibre;
    try {
      creee = new CarteLibre({
        container: cadre.current!,
        style,
        center: [2.6, 46.6],
        zoom: 4.5,
        maxZoom: 20,
        dragRotate: false,
        pitchWithRotate: false,
        touchPitch: false,
        attributionControl: { compact: false },
        locale: TEXTES,
      });
    } catch {
      // Sans WebGL, la liste suffit.
      setPanne(true);
      return;
    }
    creee.touchZoomRotate.disableRotation();
    creee.addControl(new NavigationControl({ showCompass: false }));
    if (placement) {
      const localiser = new GeolocateControl({ positionOptions: { enableHighAccuracy: true } });
      localiser.on("geolocate", ({ coords }) => actuel.current.placer?.(coords));
      creee.addControl(localiser);
    }
    creee.on("load", () => setCarte(creee));
    const noter = (source: string, panne: boolean) =>
      setEnPanne((avant) => {
        if (avant.has(source) === panne) return avant;
        const apres = new Set(avant);
        if (panne) apres.add(source);
        else apres.delete(source);
        return apres;
      });
    creee.on("error", (e) => {
      if ("sourceId" in e) noter(String(e.sourceId), true);
    });
    creee.on("data", (e) => {
      if (e.dataType === "source" && "tile" in e && e.tile) noter(e.sourceId, false);
    });
    creee.on("click", (e) => {
      const { placer, toucher, reperes } = actuel.current;
      if (placer) {
        placer({ longitude: e.lngLat.lng, latitude: e.lngLat.lat });
        return;
      }
      if (!toucher) return;
      const couches = { layers: ["surface", "point"] };
      const { x, y } = e.point;
      const [dessous] = creee.queryRenderedFeatures(e.point, couches);
      const prevenir = (cle: string) => {
        touchee.current = performance.now();
        toucher(cle);
      };
      if (dessous) {
        prevenir(String(dessous.properties.cle));
        return;
      }
      // À côté d'une petite parcelle : la plus proche sous le doigt.
      const proches = new Set(
        creee
          .queryRenderedFeatures([[x - DOIGT, y - DOIGT], [x + DOIGT, y + DOIGT]], couches)
          .map((f) => String(f.properties.cle)),
      );
      const distance = (r: Repere) => creee.project([r.longitude!, r.latitude!]).dist(e.point);
      const [proche] = reperes
        .filter((r) => proches.has(r.cle) && r.longitude !== null)
        .sort((a, b) => distance(a) - distance(b));
      if (proche) prevenir(proche.cle);
    });
    return () => {
      setCarte(null);
      cadrees.current = null;
      creee.remove();
    };
  }, [placement]);

  useEffect(() => {
    if (!carte) return;
    const proprietes = (r: Repere) => ({
      cle: r.cle,
      libelle: r.libelle,
      choisie: selection?.has(r.cle) ?? false,
      contour: r.contour !== null,
    });
    carte.getSource<GeoJSONSource>("contours")?.setData({
      type: "FeatureCollection",
      features: reperes.flatMap((r) =>
        r.contour
          ? [
              {
                type: "Feature" as const,
                properties: proprietes(r),
                geometry: { type: "MultiPolygon" as const, coordinates: r.contour },
              },
            ]
          : [],
      ),
    });
    carte.getSource<GeoJSONSource>("points")?.setData({
      type: "FeatureCollection",
      features: reperes.flatMap((r) =>
        r.longitude !== null && r.latitude !== null
          ? [
              {
                type: "Feature" as const,
                properties: proprietes(r),
                geometry: { type: "Point" as const, coordinates: [r.longitude, r.latitude] },
              },
            ]
          : [],
      ),
    });
  }, [carte, reperes, selection]);

  useEffect(() => {
    carte?.getSource<GeoJSONSource>("trace")?.setData(
      trace ? { type: "Feature", properties: {}, geometry: { type: "MultiPolygon", coordinates: trace } } : vide,
    );
  }, [carte, trace]);

  // Montre la sélection, ou l'ensemble s'il n'y en a pas. Quand le filtre ou les parcelles
  // affichées changent, les montre toutes. Après un toucher sur la carte, rien ne bouge : la
  // parcelle voisine doit rester sous le doigt.
  const affichees = `${filtre} ${reperes.map((r) => r.cle).join()}`;
  const choisies = [...(selection ?? [])].join();
  const cadrage = [...(zone ?? [])].join();
  useEffect(() => {
    if (!carte) return;
    const { reperes, selection, zone, trace } = actuel.current;
    // Un filtre a pu être posé avant que la carte soit prête.
    const change = cadrees.current === null ? filtre !== "" : cadrees.current !== affichees;
    if (!change && performance.now() - touchee.current < 500) return;
    const visees = change ? [] : reperes.filter((r) => (selection?.size || trace ? selection : zone)?.has(r.cle));
    // La parcelle cadastrale et celle qu'on lui donne, ensemble : on voit si elles se recouvrent.
    const situee = !change && trace ? [{ cle: "", libelle: "", contour: trace, longitude: null, latitude: null }] : [];
    const aMontrer = [...visees, ...situee];
    const limites = emprise(aMontrer.length > 0 ? aMontrer : reperes);
    const animate = cadrees.current !== null && !matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (limites) carte.fitBounds(limites, { padding: 40, maxZoom: situee.length > 0 ? 16 : 17, linear: true, duration: 500, animate });
    if (limites || change) cadrees.current = affichees;
  }, [carte, affichees, choisies, cadrage, trace, filtre]);

  const longitude = position?.longitude;
  const latitude = position?.latitude;
  useEffect(() => {
    if (!carte || longitude === undefined || latitude === undefined) return;
    const marque = new Marker({ color: CHOISIE }).setLngLat([longitude, latitude]).addTo(carte);
    if (!carte.getBounds().contains([longitude, latitude]) || carte.getZoom() < 10) {
      carte.jumpTo({ center: [longitude, latitude], zoom: 17 });
    }
    return () => {
      marque.remove();
    };
  }, [carte, longitude, latitude]);

  useEffect(() => {
    for (const cle of Object.keys(FONDS)) {
      carte?.setLayoutProperty(cle, "visibility", cle === fond ? "visible" : "none");
    }
  }, [carte, fond]);

  useEffect(() => {
    carte?.setLayoutProperty("cadastre", "visibility", cadastre ? "visible" : "none");
  }, [carte, cadastre]);

  if (panne) {
    return (
      <Message niveau="information">
        Ce navigateur ne peut pas afficher la carte. La liste permet de tout faire.
      </Message>
    );
  }
  return (
    <div className="carte">
      <div className="carte-cadre" ref={cadre} data-prete={carte !== null} />
      <div className="carte-boutons">
        <div className="carte-fonds" role="group" aria-label="Fond de carte">
          {Object.entries(FONDS).map(([cle, { nom }]) => (
            <button key={cle} type="button" aria-pressed={cle === fond} onClick={() => setFond(cle as Fond)}>
              {nom}
            </button>
          ))}
        </div>
        <div className="carte-fonds">
          <button type="button" aria-pressed={cadastre} onClick={() => setCadastre(!cadastre)}>
            Cadastre
          </button>
        </div>
      </div>
      <p className="aide">
        {enPanne.has(fond)
          ? "Fond de carte indisponible : vos contours restent affichés."
          : "Carte fournie par l'IGN. Pour l'afficher, l'application lui envoie la position de la zone affichée, rien d'autre de votre registre."}
        {cadastre &&
          (enPanne.has("cadastre")
            ? " Cadastre indisponible."
            : " Agrandissez pour lire le cadastre.")}
      </p>
    </div>
  );
}
