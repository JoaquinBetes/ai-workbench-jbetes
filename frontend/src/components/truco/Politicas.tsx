import { num } from "../../lib/formato";
import {
  NOMBRE_ALGORITMO,
  NOMBRE_RIVAL_ENTRENAMIENTO,
  armarLLM,
  armarPolitica,
  esLLM,
  partirLLM,
  nombrePolitica,
  partirPolitica,
  type Agente,
  type Rival,
} from "../../lib/truco";
import { Deslizador, Interruptor } from "../ui/Controles";
import Segmentado from "../ui/Segmentado";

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

/**
 * Cómo juega una política: tal cual, con temperatura (softmax sobre Q, solo agentes) o
 * mezclada con el azar (ε). Cambia solo el modificador del nombre.
 */
export function ControlModificador({ spec, onCambio, id }: { spec: string; onCambio: (spec: string) => void; id: string }) {
  const { base, mod } = partirPolitica(spec);
  const esAgente = base.startsWith("agente:");
  const modo = mod?.modo ?? "tal";
  const opciones = [
    { valor: "tal", etiqueta: esAgente ? "Greedy" : "Tal cual" },
    ...(esAgente ? [{ valor: "t", etiqueta: "Temperatura" }] : []),
    { valor: "e", etiqueta: "Con azar (ε)" },
  ];
  return (
    <div className="space-y-2.5" id={id}>
      <Segmentado
        // Las opciones cambian entre agente y política fija: se rearma para medir de nuevo.
        key={esAgente ? "agente" : "fija"}
        etiqueta="Cómo juega"
        valor={modo}
        onChange={(m) => onCambio(m === "tal" ? base : armarPolitica(base, { modo: m as "t" | "e", valor: m === "t" ? 0.5 : 0.2 }))}
        sm
        block
        opciones={opciones}
      />
      {mod?.modo === "t" && (
        <>
          <Deslizador etiqueta="τ · temperatura" valor={mod.valor} min={0.05} max={3} paso={0.05} onChange={(v) => onCambio(armarPolitica(base, { modo: "t", valor: v }))} />
          <p className="hint">π(a|s) ∝ exp(Q(s,a) / τ): con τ chica casi siempre elige lo mejor; con τ grande, casi al azar. Es la misma temperatura del sampling de un LLM.</p>
        </>
      )}
      {mod?.modo === "e" && (
        <>
          <Deslizador etiqueta="ε · azar" valor={mod.valor} min={0.05} max={1} paso={0.05} onChange={(v) => onCambio(armarPolitica(base, { modo: "e", valor: v }))} />
          <p className="hint">Con probabilidad ε elige cualquier acción permitida: canta, quiere o tira sin mirar.</p>
        </>
      )}
    </div>
  );
}

/** Un LLM de Ollama como jugador: el modelo y si razona antes de contestar. */
export function ControlLLM({ spec, modelos, onCambio, id }: { spec: string; modelos: string[]; onCambio: (spec: string) => void; id: string }) {
  const { modelo, pensar } = partirLLM(spec);
  return (
    <div className="space-y-2.5">
      <label htmlFor={id} className="label block">
        Modelo
      </label>
      <select id={id} className="field field--mono w-full" value={modelo} onChange={(e) => onCambio(armarLLM(e.target.value, pensar))}>
        {modelos.length === 0 && <option value={modelo}>{modelo}</option>}
        {modelos.map((m) => (
          <option key={m} value={m}>
            {m}
          </option>
        ))}
      </select>
      <Interruptor valor={pensar} onChange={(v) => onCambio(armarLLM(modelo, v))}>
        Que razone (thinking)
      </Interruptor>
      <p className="hint">
        {pensar ? "Piensa antes de cada jugada: mucho más lento. " : ""}En cada decisión recibe la mesa en palabras y elige con salida estructurada: el esquema solo le deja nombrar acciones permitidas, y antes escribe por
        qué. No aprende entre manos.
      </p>
    </div>
  );
}

/** Lista para elegir rival: las políticas fijas como opciones y los agentes en un desplegable. */
export function SelectorRival({
  rivales,
  valor,
  onCambio,
  modelos = [],
}: {
  rivales: Rival[];
  valor: string;
  onCambio: (id: string) => void;
  modelos?: string[];
}) {
  const llm = esLLM(valor);
  const { base } = llm ? { base: valor } : partirPolitica(valor);
  const fijas = rivales.filter((r) => !r.agente);
  const agentes = rivales.filter((r) => r.agente);
  const agenteElegido = agentes.find((r) => r.id === base)?.agente ?? null;
  const opcion = (r: Rival) => (
    <li key={r.id}>
      <button
        type="button"
        aria-pressed={base === r.id}
        onClick={() => onCambio(r.id)}
        className={`flex w-full items-start gap-2.5 border px-2.5 py-2 text-left transition-colors ${
          base === r.id ? "border-line-2 bg-raised" : "border-transparent hover:bg-raised"
        }`}
      >
        <span className={`mt-1 h-2.5 w-2.5 flex-none border ${base === r.id ? "border-transparent bg-accent" : "border-line-2"}`} aria-hidden />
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
            value={agenteElegido ? base : ""}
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
              {agenteElegido.tipo === "red" ? "Red neuronal entrenada" : "Entrenado"} contra{" "}
              {NOMBRE_RIVAL_ENTRENAMIENTO[agenteElegido.rival]?.toLowerCase() ?? nombrePolitica(agenteElegido.rival, rivales)} con {NOMBRE_ALGORITMO[agenteElegido.algoritmo]}
              {agenteElegido.config?.objetivo === "partido" ? `, para ganar partidos a ${agenteElegido.config.a_puntos}` : ""}. Rinde{" "}
              <RindeAgente agente={agenteElegido} /> puntos por mano.{" "}
              {agenteElegido.tipo === "red"
                ? "Siempre tiene una opinión, también en situaciones que nunca vio."
                : "Si nunca vio la situación, juega como el heurístico."}
            </p>
          )}
        </div>
      )}
      {modelos.length > 0 && (
        <div className="space-y-2">
          <button
            type="button"
            aria-pressed={llm}
            onClick={() => !llm && onCambio(armarLLM(modelos.includes("qwen3:8b") ? "qwen3:8b" : modelos[0], false))}
            className={`flex w-full items-start gap-2.5 border px-2.5 py-2 text-left transition-colors ${
              llm ? "border-line-2 bg-raised" : "border-transparent hover:bg-raised"
            }`}
          >
            <span className={`mt-1 h-2.5 w-2.5 flex-none border ${llm ? "border-transparent bg-accent" : "border-line-2"}`} aria-hidden />
            <span className="min-w-0">
              <span className="block text-label text-ink">Un LLM de Ollama</span>
              <span className="hint block">Lee la mesa en palabras y elige; cada jugada es una consulta al modelo.</span>
            </span>
          </button>
          {llm && <ControlLLM id="rival-llm" spec={valor} modelos={modelos} onCambio={onCambio} />}
        </div>
      )}
      {!llm && base !== "aleatorio" && <ControlModificador id="rival-modo" spec={valor} onCambio={onCambio} />}
    </div>
  );
}

/** Desplegable con todas las políticas, agrupadas, y cómo juega la elegida. */
export function ControlPolitica({
  id,
  rivales,
  valor,
  onCambio,
  sinModificador = false,
  etiqueta,
}: {
  id: string;
  rivales: Rival[];
  valor: string;
  onCambio: (spec: string) => void;
  sinModificador?: boolean;
  /** Nombre accesible, si no hay un <label> que apunte al id. */
  etiqueta?: string;
}) {
  const { base } = partirPolitica(valor);
  return (
    <div className="space-y-2.5">
      <SelectPolitica id={id} rivales={rivales} valor={base} onCambio={onCambio} etiqueta={etiqueta} />
      {!sinModificador && base !== "aleatorio" && <ControlModificador id={`${id}-modo`} spec={valor} onCambio={onCambio} />}
    </div>
  );
}

/** Desplegable con todas las políticas, agrupadas. */
export function SelectPolitica({
  id,
  rivales,
  valor,
  onCambio,
  conLLM = false,
  etiqueta,
}: {
  id: string;
  rivales: Rival[];
  valor: string;
  onCambio: (id: string) => void;
  /** Suma la opción "llm" (el que llama arma el nombre con el modelo). */
  conLLM?: boolean;
  etiqueta?: string;
}) {
  const fijas = rivales.filter((r) => !r.agente);
  const agentes = rivales.filter((r) => r.agente);
  return (
    <select id={id} aria-label={etiqueta} className="field field--mono w-full" value={valor === "llm" ? "llm" : partirPolitica(valor).base} onChange={(e) => onCambio(e.target.value)}>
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
      {conLLM && (
        <optgroup label="Modelos de lenguaje">
          <option value="llm">Un LLM de Ollama</option>
        </optgroup>
      )}
    </select>
  );
}
