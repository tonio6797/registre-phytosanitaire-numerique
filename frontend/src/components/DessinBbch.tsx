/**
 * Dessins originaux des stades de la vigne (INT-3) : même rameau, même cadrage, au trait.
 * Aucun n'est repris de la monographie BBCH ni d'un guide.
 */
import type { ReactNode } from "react";

const FEUILLE =
  "M0 0C-3-3-11 2-14-4L-10-8L-18-14L-10-16L-12-25L-4-21L0-31L4-21L12-25L10-16L18-14L10-8L14-4C11 2 3-3 0 0Z";

/** Feuille au bout de son pétiole. `taille` 1 : adulte. */
function Feuille({ x, y, angle, taille = 1, ton = "feuille" }: {
  x: number; y: number; angle: number; taille?: number; ton?: string;
}) {
  const place = `translate(${x} ${y}) rotate(${angle})`;
  return (
    <g transform={place}>
      <path d={`M0 0V${-9 * taille}`} />
      <g transform={`translate(0 ${-9 * taille}) scale(${taille})`}>
        <path className={ton} d={FEUILLE} strokeWidth={2 / taille} />
        <path d="M0 0V-24M0-6L-11-13M0-6L11-13" strokeWidth={1.2 / taille} />
      </g>
    </g>
  );
}

/** Le vieux bois, présent sur tous les dessins. */
const Sarment = () => (
  <>
    <path className="bois" d="M17 122C20 88 16 50 20-2H31C28 50 32 88 30 122Z" />
    <path d="M17 88C21 92 27 92 31 87" />
  </>
);

/** Pousse de l'année, de la même courbe sur tous les dessins. */
const Pousse = ({ haut = 12 }: { haut?: number }) => (
  <path className="pousse" d={haut < 30 ? "M30 86C42 80 50 58 52 12" : "M30 86C39 81 45 70 48 52"} />
);

function Bourgeon({ stade }: { stade: "00" | "03" | "05" | "08" }) {
  return (
    <>
      <Sarment />
      {stade === "00" && (
        <>
          <path className="bois" d="M29 92C40 94 52 84 57 62C42 62 30 70 29 92Z" />
          <path d="M31 80C38 82 44 78 47 66M30 87C38 90 47 86 52 74" />
        </>
      )}
      {stade === "03" && (
        <>
          <path className="bois" d="M29 95C48 100 66 82 66 54C44 50 28 68 29 95Z" />
          <path d="M30 82C40 84 50 76 53 56M30 90C44 94 58 84 63 66" />
        </>
      )}
      {stade === "05" && (
        <>
          <path className="duvet" d="M36 92C56 98 76 78 72 46C50 40 30 62 36 92Z" />
          <path className="bois" d="M29 95C42 102 56 98 64 86C52 88 40 84 34 70C29 78 28 86 29 95Z" />
          <path d="M46 72l4-9M54 76l5-10M50 58l5-8M61 68l4-9M60 56l3-7M42 64l3-8" strokeWidth={1.4} />
        </>
      )}
      {stade === "08" && (
        <>
          <path className="feuille" d="M46 72C40 52 48 34 62 24C64 42 62 58 54 72Z" />
          <path className="feuille" d="M52 74C54 54 68 42 84 40C82 58 72 72 58 80Z" />
          <path d="M50 70C50 54 54 40 60 30M57 74C62 60 70 50 80 44" strokeWidth={1.2} />
          <path className="bois" d="M29 95C42 102 58 98 66 84C54 86 42 82 35 68C29 77 28 86 29 95Z" />
          <path d="M44 80l2-7M52 84l4-6" strokeWidth={1.4} />
        </>
      )}
    </>
  );
}

function Feuilles({ nombre }: { nombre: 1 | 3 | 5 }) {
  const places = [
    { x: 40, y: 78, angle: 84, taille: 1.15 },
    { x: 45, y: 66, angle: -62, taille: 0.7 },
    { x: 50, y: 46, angle: 74, taille: 1 },
    { x: 51, y: 34, angle: -58, taille: 0.6 },
    { x: 52, y: 20, angle: 62, taille: 0.75 },
  ].slice(0, nombre);
  const haut = nombre === 1 ? 52 : nombre === 3 ? 30 : 12;
  return (
    <>
      <Sarment />
      <Pousse haut={haut} />
      {nombre === 3 && <path className="pousse" d="M48 54C50 44 51 38 51 32" />}
      {/* La pointe, encore fermée. */}
      <g transform={`translate(${nombre === 1 ? 48 : 52} ${haut + 2})`}>
        <path className="feuille" d="M0 2C-7-3-6-9-1-13C5-9 5-3 0 2Z" />
      </g>
      {places.map((p) => (
        <Feuille key={p.y} {...p} />
      ))}
    </>
  );
}

/** Grains rangés en cône, de l'attache vers la pointe. */
function grains(rangs: number[], x: number, y: number, dx: number, dy: number): [number, number][] {
  return rangs.flatMap((n, r) =>
    Array.from({ length: n }, (_, i): [number, number] => [x + (i - (n - 1) / 2) * dx, y + r * dy]),
  );
}

/** Rameau feuillé qui porte la grappe, le même de 53 à 89. */
function AvecGrappe({ children, attache }: { children: ReactNode; attache: string }) {
  return (
    <>
      <Sarment />
      <Pousse />
      <Feuille x={45} y={66} angle={-46} taille={0.6} />
      <Feuille x={51} y={30} angle={-38} taille={0.6} />
      <path d={attache} />
      <Feuille x={52} y={16} angle={40} taille={0.62} />
      {children}
    </>
  );
}

function Inflorescence({ stade }: { stade: "53" | "55" | "57" }) {
  const [rangs, dx, dy, r, y] = {
    "53": [[3, 3, 2, 1], 5.5, 5.5, 2.8, 66] as const,
    "55": [[4, 5, 5, 4, 3, 2, 1], 6.2, 6.2, 3.3, 60] as const,
    "57": [[5, 6, 5, 4, 4, 3, 2, 1], 9, 7.6, 2.9, 54] as const,
  }[stade];
  const points = grains([...rangs], 84, y, dx, dy);
  return (
    <AvecGrappe attache={`M50 48C64 40 80 42 84 ${y}`}>
      {stade === "57" && <path d="M84 54V106M84 60l-20-4M84 60l20-4M84 74l-16-4M84 74l16-4M84 88l-11-4M84 88l11-4" />}
      {points.map(([cx, cy]) => (
        <circle key={`${cx} ${cy}`} className="bouton-floral" cx={cx} cy={cy} r={r} />
      ))}
    </AvecGrappe>
  );
}

/** Part des capuchons tombés : une fleur ouverte montre ses étamines. */
function Fleurs({ ouvertes }: { ouvertes: number }) {
  const points = grains([5, 5, 5, 4, 3, 2, 1], 84, 52, 12, 9);
  return (
    <AvecGrappe attache="M50 44C64 36 80 38 84 50">
      <path d="M84 50V108M84 58l-24-6M84 58l24-6M84 76l-24-6M84 76l24-6M84 92l-12-4M84 92l12-4" />
      {points.map(([cx, cy], i) =>
        // Réparties dans toute la grappe, et non rang par rang.
        ((i * 7) % points.length) / points.length < ouvertes ? (
          <g key={i} transform={`translate(${cx} ${cy})`}>
            <path d="M0 0L-5-4M0 0L5-4M0 0L0-6.5M0 0L-4.5 4M0 0L4.5 4" strokeWidth={1.3} />
            <g className="etamine">
              <circle cx={-5} cy={-4} r={1.5} />
              <circle cx={5} cy={-4} r={1.5} />
              <circle cx={0} cy={-6.5} r={1.5} />
              <circle cx={-4.5} cy={4} r={1.5} />
              <circle cx={4.5} cy={4} r={1.5} />
            </g>
            <circle className="bouton-floral" r={2} />
          </g>
        ) : (
          <circle key={i} className="bouton-floral" cx={cx} cy={cy} r={3.6} />
        ),
      )}
    </AvecGrappe>
  );
}

function Fruits({ stade }: { stade: "71" | "75" | "77" | "81" | "85" | "89" }) {
  const petits = stade === "71";
  const pois = stade === "75";
  const points = petits
    ? grains([5, 5, 5, 4, 3, 2, 1], 84, 54, 10.5, 8.5)
    : pois
      ? grains([4, 5, 4, 3, 2, 1], 84, 54, 12, 11)
      : grains([4, 5, 4, 5, 4, 3, 2, 1], 84, 50, 10.4, 8.6);
  const r = petits ? 2.6 : pois ? 5 : 6.2;
  const mures = { "71": 0, "75": 0, "77": 0, "81": 0.25, "85": 0.75, "89": 1 }[stade];
  return (
    <AvecGrappe attache={`M50 40C64 32 80 32 84 ${stade === "71" || pois ? 54 : 46}`}>
      {(petits || pois) && (
        <path d="M84 54V108M84 60l-22-5M84 60l22-5M84 78l-18-5M84 78l18-5M84 93l-10-4M84 93l10-4" />
      )}
      {points.map(([cx, cy], i) => (
        <g key={i}>
          <circle
            className={((i * 11) % points.length) / points.length < mures ? "baie-mure" : "baie-verte"}
            cx={cx}
            cy={cy}
            r={r}
          />
          {stade === "89" && <path className="reflet" d={`M${cx - 3} ${cy - 1.5}a3.5 3.5 0 0 1 2.5-2.5`} />}
        </g>
      ))}
    </AvecGrappe>
  );
}

const ChuteDesFeuilles = () => (
  <>
    <Sarment />
    <path className="bois-jeune" d="M30 86C42 80 50 58 52 6" />
    <Feuille x={45} y={66} angle={-46} taille={0.7} ton="feuille-seche" />
    <Feuille x={51} y={28} angle={52} taille={0.75} ton="feuille-seche" />
    <Feuille x={88} y={78} angle={150} taille={0.65} ton="feuille-seche" />
    <Feuille x={64} y={108} angle={82} taille={0.7} ton="feuille-seche" />
    <path d="M74 50c4 4 2 8 6 11M96 48c3 3 1 7 4 10" strokeWidth={1.3} strokeDasharray="3 3" />
  </>
);

const DESSINS: Record<string, ReactNode> = {
  "00": <Bourgeon stade="00" />,
  "03": <Bourgeon stade="03" />,
  "05": <Bourgeon stade="05" />,
  "08": <Bourgeon stade="08" />,
  "11": <Feuilles nombre={1} />,
  "13": <Feuilles nombre={3} />,
  "15": <Feuilles nombre={5} />,
  "53": <Inflorescence stade="53" />,
  "55": <Inflorescence stade="55" />,
  "57": <Inflorescence stade="57" />,
  "61": <Fleurs ouvertes={0.12} />,
  "65": <Fleurs ouvertes={0.5} />,
  "69": <Fleurs ouvertes={1} />,
  "71": <Fruits stade="71" />,
  "75": <Fruits stade="75" />,
  "77": <Fruits stade="77" />,
  "81": <Fruits stade="81" />,
  "85": <Fruits stade="85" />,
  "89": <Fruits stade="89" />,
  "93": <ChuteDesFeuilles />,
};

export function DessinBbch({ code }: { code: string }) {
  return (
    <svg className="bbch" viewBox="10 0 108 120" aria-hidden="true">
      {DESSINS[code]}
    </svg>
  );
}
