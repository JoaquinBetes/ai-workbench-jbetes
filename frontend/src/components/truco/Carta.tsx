import type { Carta as TCarta } from "../../lib/truco";

// Jerarquía del truco (14 = ancho de espada); la misma que el motor del backend.
const BRAVAS: Record<string, number> = { "1-espada": 14, "1-basto": 13, "7-espada": 12, "7-oro": 11 };
const POR_NUMERO: Record<number, number> = { 3: 10, 2: 9, 1: 8, 12: 7, 11: 6, 10: 5, 7: 4, 6: 3, 5: 2, 4: 1 };
export const jerarquia = (c: TCarta) => BRAVAS[`${c[0]}-${c[1]}`] ?? POR_NUMERO[c[0]];

// Cada palo, dibujado con caracteres (5 × 3).
const GLIFOS: Record<string, string> = {
  espada: "   ╱ \n ╲╱  \n ╱╲  ",
  basto: "   ▄█\n  ▄▀ \n ▀   ",
  oro: " ┌─┐ \n │●│ \n └─┘ ",
  copa: " ╲_╱ \n  │  \n ─┴─ ",
};

const TAMANO = { md: "h-[112px] w-[78px]", sm: "h-[84px] w-[58px]" } as const;

/** Una carta del mazo español en modo texto. Si recibe onJugar, es un botón. */
export function Carta({
  carta,
  onJugar,
  tecla,
  nueva = false,
  ganadora = false,
  tam = "md",
}: {
  carta: TCarta;
  onJugar?: () => void;
  tecla?: string;
  nueva?: boolean;
  ganadora?: boolean;
  tam?: keyof typeof TAMANO;
}) {
  const [n, palo] = carta;
  const fuerza = jerarquia(carta);
  const brava = fuerza >= 11;
  const cuerpo = (
    <>
      <span className={`lectura absolute left-1.5 top-0.5 leading-none ${tam === "md" ? "text-[26px]" : "text-[20px]"} ${brava ? "text-accent" : "text-ink"}`}>
        {n}
      </span>
      <pre
        className={`mono m-0 whitespace-pre leading-[1.05] ${tam === "md" ? "text-[15px]" : "text-[11px]"} ${brava ? "text-accent" : "text-ink-2"}`}
        aria-hidden
      >
        {GLIFOS[palo]}
      </pre>
      <span className={`absolute bottom-1 right-1.5 text-muted ${tam === "md" ? "text-[12px]" : "text-[11px]"}`}>{palo}</span>
    </>
  );
  const clase = `relative grid flex-none place-items-center border bg-[var(--raised)] ${TAMANO[tam]} ${ganadora ? "border-accent" : "border-line-2"} ${
    nueva ? "rise-in" : ""
  }`;
  const descripcion = `${n} de ${palo}`;
  if (!onJugar) {
    return (
      <div className={clase} role="img" aria-label={descripcion}>
        {cuerpo}
      </div>
    );
  }
  return (
    <span data-tip={`Fuerza ${fuerza} de 14${tecla ? ` · tecla ${tecla}` : ""}`}>
      <button
        type="button"
        onClick={onJugar}
        aria-label={`${n} ${palo}: jugar esta carta`}
        className={`${clase} transition-[transform,border-color] duration-150 hover:-translate-y-1 hover:border-accent active:scale-[.97]`}
      >
        {cuerpo}
      </button>
    </span>
  );
}

/** Carta boca abajo: el reverso tramado, como una imagen de 1 bit. */
export function Dorso({ tam = "md" }: { tam?: keyof typeof TAMANO }) {
  return (
    <div className={`relative flex-none overflow-hidden border border-line-2 bg-[var(--raised)] ${TAMANO[tam]}`} aria-hidden>
      <div className="dither absolute inset-1.5 !opacity-40" />
    </div>
  );
}

/** Lugar vacío en la mesa, donde va a caer una carta. */
export function Hueco({ tam = "md" }: { tam?: keyof typeof TAMANO }) {
  return <div className={`flex-none border border-dashed border-line ${TAMANO[tam]}`} aria-hidden />;
}

/**
 * Tanteador con fósforos, como se anota el truco: cada cinco puntos, un cuadrado
 * (cuatro lados y la diagonal). En un partido a 30, las "malas" y las "buenas".
 */
export function Fosforos({ puntos, a_puntos, etiqueta }: { puntos: number; a_puntos: number; etiqueta: string }) {
  const cuadros = Math.ceil(a_puntos / 5);
  const L = 16; // lado de un cuadrado
  const paso = L + 9;
  const corte = a_puntos === 30 ? 3 : null; // separador entre malas y buenas
  const ancho = cuadros * paso + (corte ? 8 : 0);
  // Orden de los fósforos dentro de un cuadrado: arriba, derecha, abajo, izquierda, diagonal.
  const lados = (x: number, y: number): [number, number, number, number][] => [
    [x, y, x + L, y],
    [x + L, y, x + L, y + L],
    [x + L, y + L, x, y + L],
    [x, y + L, x, y],
    [x, y, x + L, y + L],
  ];
  const fosforos: { linea: [number, number, number, number]; i: number }[] = [];
  for (let c = 0; c < cuadros; c++) {
    const x = 3 + c * paso + (corte !== null && c >= corte ? 8 : 0);
    lados(x, 3).forEach((linea, k) => fosforos.push({ linea, i: c * 5 + k }));
  }
  return (
    <svg width={ancho} height={L + 6} viewBox={`0 0 ${ancho} ${L + 6}`} role="img" aria-label={`${etiqueta}: ${puntos} de ${a_puntos}`} className="block">
      {corte !== null && <line x1={corte * paso + 4} y1={1} x2={corte * paso + 4} y2={L + 5} stroke="var(--line-2)" strokeWidth={1} />}
      {fosforos.map(({ linea: [x1, y1, x2, y2], i }) => {
        const prendido = i < puntos;
        return (
          <g key={i}>
            <line x1={x1} y1={y1} x2={x2} y2={y2} stroke={prendido ? "var(--ink)" : "var(--faint)"} strokeWidth={prendido ? 1.6 : 1} strokeLinecap="round" />
            {prendido && <circle cx={x2} cy={y2} r={1.9} fill="var(--accent)" />}
          </g>
        );
      })}
    </svg>
  );
}
