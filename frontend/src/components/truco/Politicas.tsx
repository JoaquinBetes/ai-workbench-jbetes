import { num } from "../../lib/formato";
import { NOMBRE_ALGORITMO, NOMBRE_RIVAL_ENTRENAMIENTO, type Agente, type Rival } from "../../lib/truco";

const signo = (v: number) => `${v >= 0 ? "+" : "−"}${num(Math.abs(v), 2)}`;

/** Una línea con lo que rinde un agente contra las dos políticas fijas. */
export function RindeAgente({ agente }: { agente: Agente }) {
  const { heuristico: h, aleatorio: a } = agente.evaluacion;
  return (
    <span className="num">
      {signo(h.media)} contra el heurístico · {signo(a.media)} contra el aleatorio
    </span>
  );
}

/** Lista para elegir rival: las políticas fijas como opciones y los agentes en un desplegable. */
export function SelectorRival({ rivales, valor, onCambio }: { rivales: Rival[]; valor: string; onCambio: (id: string) => void }) {
  const fijas = rivales.filter((r) => !r.agente);
  const agentes = rivales.filter((r) => r.agente);
  const agenteElegido = agentes.find((r) => r.id === valor)?.agente ?? null;
  const opcion = (r: Rival) => (
    <li key={r.id}>
      <button
        type="button"
        aria-pressed={valor === r.id}
        onClick={() => onCambio(r.id)}
        className={`flex w-full items-start gap-2.5 border px-2.5 py-2 text-left transition-colors ${
          valor === r.id ? "border-line-2 bg-raised" : "border-transparent hover:bg-raised"
        }`}
      >
        <span className={`mt-1 h-2.5 w-2.5 flex-none border ${valor === r.id ? "border-transparent bg-accent" : "border-line-2"}`} aria-hidden />
        <span className="min-w-0">
          <span className="block text-label text-ink">{r.nombre}</span>
          {r.descripcion && <span className="hint block">{r.descripcion}</span>}
        </span>
      </button>
    </li>
  );
  return (
    <div className="space-y-3">
      <ul className="space-y-1" aria-label="Políticas fijas">
        {fijas.map(opcion)}
      </ul>
      {agentes.length > 0 && (
        <div className="space-y-1.5">
          <label htmlFor="rival-agente" className="label block">
            Agentes entrenados
          </label>
          <select
            id="rival-agente"
            className={`field field--mono w-full ${agenteElegido ? "border-accent" : ""}`}
            value={agenteElegido ? valor : ""}
            onChange={(e) => e.target.value && onCambio(e.target.value)}
          >
            <option value="">Elegí un agente…</option>
            {agentes.map((r) => (
              <option key={r.id} value={r.id}>
                {r.nombre}
              </option>
            ))}
          </select>
          {agenteElegido && (
            <p className="hint">
              Entrenado contra {NOMBRE_RIVAL_ENTRENAMIENTO[agenteElegido.rival]?.toLowerCase() ?? agenteElegido.rival} con {NOMBRE_ALGORITMO[agenteElegido.algoritmo]}.
              Rinde <RindeAgente agente={agenteElegido} /> puntos por mano. Juega la acción de mayor Q; si nunca vio la situación, juega como el heurístico.
            </p>
          )}
        </div>
      )}
    </div>
  );
}

/** Desplegable con todas las políticas, agrupadas. */
export function SelectPolitica({
  id,
  rivales,
  valor,
  onCambio,
}: {
  id: string;
  rivales: Rival[];
  valor: string;
  onCambio: (id: string) => void;
}) {
  const fijas = rivales.filter((r) => !r.agente);
  const agentes = rivales.filter((r) => r.agente);
  return (
    <select id={id} className="field field--mono w-full" value={valor} onChange={(e) => onCambio(e.target.value)}>
      <optgroup label="Políticas fijas">
        {fijas.map((r) => (
          <option key={r.id} value={r.id}>
            {r.nombre}
          </option>
        ))}
      </optgroup>
      {agentes.length > 0 && (
        <optgroup label="Agentes entrenados">
          {agentes.map((r) => (
            <option key={r.id} value={r.id}>
              {r.nombre}
            </option>
          ))}
        </optgroup>
      )}
    </select>
  );
}
