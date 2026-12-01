import { Brain, Swords, Trash2 } from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";
import { Area, CartesianGrid, ComposedChart, Line, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { emitirPulso, escenaToro } from "../../lib/ascii";
import { entero, num, segundos } from "../../lib/formato";
import { useTintas } from "../../lib/tintas";
import {
  NOMBRE_ALGORITMO,
  NOMBRE_RIVAL_ENTRENAMIENTO,
  TEXTO_ACCION,
  borrarEntrenamiento,
  entrenar,
  listarEntrenamientos,
  verAprendido,
  type Agente,
  type Algoritmo,
  type Aprendido,
  type Entrenamiento,
  type FilaDecision,
  type PuntoCurva,
  type Rival,
  nombrePolitica,
} from "../../lib/truco";
import { BotonCorrer, PanelConfig } from "../comparador/comun";
import { Deslizador, Lectura, Seccion } from "../ui/Controles";
import Segmentado from "../ui/Segmentado";
import { TipGrafico, Vacio } from "../ui/Vista";
import { ControlPolitica, RindeAgente } from "./Politicas";

const signo = (v: number | null | undefined, d = 2) => (v === null || v === undefined ? "—" : `${v >= 0 ? "+" : "−"}${num(Math.abs(v), d)}`);

/** La regla de actualización de cada algoritmo, como en la teoría. */
const REGLAS: Record<Algoritmo, { formula: string; texto: string }> = {
  monte_carlo: {
    formula: "Q(s,a) ← Q(s,a) + α [G − Q(s,a)]",
    texto:
      "Espera a que termine la mano y usa el retorno completo G de cada decisión (primera visita). Sin sesgo, pero con mucha varianza: G depende de todo lo que pasó después.",
  },
  sarsa: {
    formula: "Q(s,a) ← Q(s,a) + α [R + γ Q(s′,a′) − Q(s,a)]",
    texto:
      "Actualiza en cada decisión con la acción a′ que de verdad eligió después (on-policy): aprende el valor de la política que explora, ε incluida.",
  },
  q_learning: {
    formula: "Q(s,a) ← Q(s,a) + α [R + γ max_b Q(s′,b) − Q(s,a)]",
    texto:
      "Actualiza en cada decisión con la mejor acción posible en s′, la elija o no (off-policy): aprende el valor de la política greedy mientras explora con ε.",
  },
};

export default function Entrenar({
  activa,
  rivales,
  onAgentes,
  onJugarContra,
}: {
  activa: boolean;
  rivales: Rival[];
  onAgentes: () => void;
  onJugarContra: (politica: string) => void;
}) {
  const { tinta: T, series } = useTintas();
  const [algoritmo, setAlgoritmo] = useState<Algoritmo>("q_learning");
  const [rival, setRival] = useState("propio");
  const [episodios, setEpisodios] = useState<"10000" | "50000" | "200000">("50000");
  const [alfa, setAlfa] = useState(0.1);
  const [gamma, setGamma] = useState(1);
  const [epsilon, setEpsilon] = useState(0.1);
  const [semilla, setSemilla] = useState("42");

  const [lista, setLista] = useState<Entrenamiento[]>([]);
  const [errorLista, setErrorLista] = useState<string | null>(null);
  const [vivo, setVivo] = useState<{ curva: PuntoCurva[]; agentes: Agente[]; total: number; id: number | null } | null>(null);
  const [elegido, setElegido] = useState<number | null>(null); // entrenamiento que se muestra
  const [agenteVisto, setAgenteVisto] = useState<number | null>(null);
  const [aprendido, setAprendido] = useState<Aprendido | null>(null);
  const [corriendo, setCorriendo] = useState(false);
  const [aviso, setAviso] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [borrando, setBorrando] = useState<number | null>(null);
  const control = useRef<AbortController | null>(null);

  const cargar = () =>
    listarEntrenamientos()
      .then((l) => {
        setLista(l);
        setErrorLista(null);
      })
      .catch((e) => setErrorLista(e instanceof Error ? e.message : String(e)));
  useEffect(() => {
    if (activa) cargar();
  }, [activa]);

  const correr = async () => {
    control.current?.abort();
    const c = new AbortController();
    control.current = c;
    setCorriendo(true);
    setError(null);
    setAviso(null);
    const total = Number(episodios);
    setVivo({ curva: [], agentes: [], total, id: null });
    setElegido(null);
    setAgenteVisto(null);
    setAprendido(null);
    try {
      const s = semilla.trim() === "" ? null : Number(semilla);
      for await (const ev of entrenar({ algoritmo, rival, episodios: total, alfa, gamma, epsilon, semilla: Number.isFinite(s) ? s : null }, c.signal)) {
        if (ev.type === "inicio") setVivo((v) => (v ? { ...v, id: ev.entrenamiento_id } : v));
        else if (ev.type === "progreso") {
          setVivo((v) => (v ? { ...v, curva: [...v.curva, ev.punto] } : v));
          emitirPulso();
        } else if (ev.type === "agente") {
          setVivo((v) => (v ? { ...v, agentes: [...v.agentes, ev.agente] } : v));
          setAgenteVisto(ev.agente.id);
          onAgentes();
        } else if (ev.type === "aviso") setAviso(ev.message);
        else if (ev.type === "error") setError(ev.message);
        else if (ev.type === "fin" && ev.entrenamiento) {
          setElegido(ev.entrenamiento.id);
          await cargar();
        }
      }
    } catch (e) {
      if (!c.signal.aborted) setError(e instanceof Error ? e.message : String(e));
    } finally {
      if (control.current === c) setCorriendo(false);
    }
  };
  const detener = () => {
    control.current?.abort();
    setCorriendo(false);
    setTimeout(cargar, 400);
  };

  // Lo que se muestra: el entrenamiento en curso o el elegido de la lista.
  const mostrado = useMemo(() => {
    if (elegido !== null) {
      const e = lista.find((x) => x.id === elegido);
      if (e) return { curva: e.curva, agentes: e.agentes, total: e.episodios, config: e };
    }
    if (vivo) return { curva: vivo.curva, agentes: vivo.agentes, total: vivo.total, config: null };
    return null;
  }, [elegido, lista, vivo]);

  useEffect(() => {
    if (agenteVisto === null) {
      setAprendido(null);
      return;
    }
    let ok = true;
    verAprendido(agenteVisto)
      .then((a) => ok && setAprendido(a))
      .catch(() => ok && setAprendido(null));
    return () => {
      ok = false;
    };
  }, [agenteVisto]);

  const ultimo = mostrado?.curva.at(-1);
  const datos = (mostrado?.curva ?? []).map((p) => ({
    n: p.n,
    heuristico: p.heuristico.media,
    aleatorio: p.aleatorio.media,
    rangoH: [p.heuristico.media - p.heuristico.margen, p.heuristico.media + p.heuristico.margen],
    rangoA: [p.aleatorio.media - p.aleatorio.margen, p.aleatorio.media + p.aleatorio.margen],
    entrenamiento: p.entrenamiento,
  }));
  const eje = { tick: { fill: T.apagada, fontSize: 12, fontFamily: '"IBM Plex Mono", monospace' }, axisLine: false, tickLine: false } as const;
  const regla = REGLAS[(mostrado?.config?.algoritmo as Algoritmo) ?? algoritmo];

  return (
    <div className="grid min-h-0 flex-1 grid-cols-[17rem_minmax(0,1fr)_21rem] gap-3 max-xl:grid-cols-[16rem_minmax(0,1fr)] max-lg:h-auto max-lg:flex-none max-lg:grid-cols-1">
      <PanelConfig
        titulo="Entrenamiento"
        meta={NOMBRE_ALGORITMO[algoritmo]}
        pie={
          <BotonCorrer
            corriendo={corriendo}
            onCorrer={correr}
            onDetener={detener}
            texto={`Entrenar ${entero(Number(episodios))} manos`}
            hecho={vivo?.curva.at(-1)?.n ?? 0}
            total={Number(episodios)}
          />
        }
      >
        <Seccion titulo="Algoritmo">
          <Segmentado
            etiqueta="Algoritmo"
            valor={algoritmo}
            onChange={setAlgoritmo}
            sm
            block
            opciones={(["monte_carlo", "sarsa", "q_learning"] as const).map((a) => ({ valor: a, etiqueta: NOMBRE_ALGORITMO[a] }))}
          />
        </Seccion>
        <Seccion titulo="Aprende contra">
          <Segmentado
            etiqueta="Contra quién aprende"
            valor={rival === "propio" ? "propio" : "otra"}
            onChange={(v) => setRival(v === "propio" ? "propio" : "heuristico")}
            sm
            block
            opciones={[
              { valor: "propio", etiqueta: "Sí mismo" },
              { valor: "otra", etiqueta: "Una política fija" },
            ]}
          />
          {rival !== "propio" && <ControlPolitica id="ent-rival" rivales={rivales} etiqueta="Política del rival" valor={rival} onCambio={setRival} />}
          <p className="hint">
            {rival === "propio"
              ? "Los dos jugadores usan y actualizan la misma tabla: el rival mejora a la par."
              : "El rival no aprende (si es un agente, queda congelado): el que entrena puede descubrir sus puntos flojos y explotarlos."}
          </p>
        </Seccion>
        <Seccion titulo="Manos">
          <Segmentado
            etiqueta="Manos de entrenamiento"
            valor={episodios}
            onChange={setEpisodios}
            sm
            block
            opciones={[
              { valor: "10000", etiqueta: "10 mil" },
              { valor: "50000", etiqueta: "50 mil" },
              { valor: "200000", etiqueta: "200 mil" },
            ]}
          />
        </Seccion>
        <Seccion titulo="Hiperparámetros">
          <div className="space-y-4">
            <Deslizador etiqueta="α · tasa de aprendizaje" valor={alfa} min={0.01} max={0.5} paso={0.01} onChange={setAlfa} />
            <Deslizador etiqueta="γ · descuento" valor={gamma} min={0.5} max={1} paso={0.01} onChange={setGamma} />
            <Deslizador etiqueta="ε · exploración" valor={epsilon} min={0} max={0.5} paso={0.01} onChange={setEpsilon} />
          </div>
        </Seccion>
        <Seccion titulo="Semilla" para="ent-semilla">
          <input id="ent-semilla" className="field field--mono w-full" inputMode="numeric" value={semilla} onChange={(e) => setSemilla(e.target.value.replace(/[^0-9]/g, ""))} placeholder="al azar" />
        </Seccion>
      </PanelConfig>

      <section className="panel enter flex min-h-0 flex-col" style={{ ["--delay" as string]: "120ms" }} aria-label="Curva de aprendizaje">
        <div className="panel-head">
          <h2 className="panel-title">Curva de aprendizaje</h2>
          {mostrado?.config && (
            <span className="panel-meta ml-auto">
              #{mostrado.config.id} · {NOMBRE_ALGORITMO[mostrado.config.algoritmo]} contra {NOMBRE_RIVAL_ENTRENAMIENTO[mostrado.config.rival]?.toLowerCase() ?? nombrePolitica(mostrado.config.rival, rivales)} · α {num(mostrado.config.alfa, 2)} · γ{" "}
              {num(mostrado.config.gamma, 2)} · ε {num(mostrado.config.epsilon, 2)}
            </span>
          )}
        </div>
        {(error || aviso) && (
          <p className={`border-b border-line px-4 py-2 text-label ${error ? "text-danger" : "text-doubt"}`} role="alert">
            {error ?? aviso}
          </p>
        )}
        {!mostrado || mostrado.curva.length === 0 ? (
          <Vacio titulo={corriendo ? "Jugando las primeras manos…" : "Una tabla que se llena jugando"} escena={escenaToro} etiquetaEscena="Un toro de caracteres que gira.">
            El agente juega miles de manos y, después de cada decisión, corrige su estimación de Q(s,a). Cada tanto se lo pone a jugar sin explorar contra las dos
            políticas fijas, siempre en las mismas manos, para medir cuánto mejoró.
          </Vacio>
        ) : (
          <div className="min-h-0 flex-1 overflow-y-auto max-lg:overflow-visible" tabIndex={0} aria-label="Resultados del entrenamiento">
            <div className="grid grid-cols-4 divide-x divide-line border-b border-line max-md:grid-cols-2">
              <Lectura
                etiqueta="Contra el heurístico"
                valor={signo(ultimo?.heuristico.media)}
                unidad="pts/mano"
                tono="accent"
                detalle={ultimo ? `± ${num(ultimo.heuristico.margen, 2)} · ${entero(ultimo.heuristico.n)} manos` : undefined}
              />
              <Lectura
                etiqueta="Contra el aleatorio"
                valor={signo(ultimo?.aleatorio.media)}
                unidad="pts/mano"
                detalle={ultimo ? `± ${num(ultimo.aleatorio.margen, 2)}` : undefined}
              />
              <Lectura etiqueta="Estados vistos" valor={entero(ultimo?.estados)} detalle={`${entero(ultimo?.pares)} pares (s, a)`} />
              <Lectura etiqueta="Manos jugadas" valor={entero(ultimo?.n)} detalle={ultimo ? segundos(ultimo.segundos) : undefined} />
            </div>

            <div className="border-b border-line p-4">
              <div className="hint">
                Puntos por mano jugando sin explorar (ε = 0), con su intervalo del 95 %. La línea punteada es el promedio durante el entrenamiento, explorando y
                contra su propio rival. Eje en escala logarítmica.
              </div>
              <div className="mt-2 h-56">
                <ResponsiveContainer width="100%" height="100%">
                  <ComposedChart data={datos} margin={{ top: 8, right: 14, bottom: 0, left: -12 }}>
                    <CartesianGrid stroke={T.pista} strokeDasharray="2 3" vertical={false} />
                    <XAxis dataKey="n" type="number" scale="log" domain={["dataMin", "dataMax"]} allowDataOverflow tickFormatter={(v) => entero(v)} {...eje} />
                    <YAxis tickFormatter={(v) => signo(v, 1)} width={52} {...eje} />
                    <ReferenceLine y={0} stroke={T.apagada} strokeDasharray="4 4" />
                    <Tooltip
                      content={
                        <TipGrafico
                          formato={(v) => signo(v, 2)}
                          nombres={{ heuristico: "contra el heurístico", aleatorio: "contra el aleatorio", entrenamiento: "entrenando" }}
                          formatoEtiqueta={(v) => `${entero(Number(v))} manos`}
                        />
                      }
                    />
                    <Area dataKey="rangoH" stroke="none" fill={series[0]} fillOpacity={0.16} isAnimationActive={false} activeDot={false} legendType="none" tooltipType="none" />
                    <Area dataKey="rangoA" stroke="none" fill={series[1]} fillOpacity={0.14} isAnimationActive={false} activeDot={false} legendType="none" tooltipType="none" />
                    <Line dataKey="heuristico" stroke={series[0]} strokeWidth={2} dot={{ r: 2.5, fill: series[0], strokeWidth: 0 }} isAnimationActive={false} />
                    <Line dataKey="aleatorio" stroke={series[1]} strokeWidth={2} dot={{ r: 2.5, fill: series[1], strokeWidth: 0 }} isAnimationActive={false} />
                    <Line dataKey="entrenamiento" stroke={T.apagada} strokeWidth={1.25} strokeDasharray="3 3" dot={false} isAnimationActive={false} />
                  </ComposedChart>
                </ResponsiveContainer>
              </div>
              <div className="mt-2 flex flex-wrap gap-4 text-label text-ink-2">
                <span className="flex items-center gap-1.5">
                  <span className="h-0.5 w-4" style={{ background: series[0] }} aria-hidden /> contra el heurístico
                </span>
                <span className="flex items-center gap-1.5">
                  <span className="h-0.5 w-4" style={{ background: series[1] }} aria-hidden /> contra el aleatorio
                </span>
                <span className="flex items-center gap-1.5">
                  <span className="w-4 border-t border-dashed" style={{ borderColor: T.apagada }} aria-hidden /> entrenando
                </span>
              </div>
            </div>

            {mostrado.agentes.length > 0 && (
              <div className="space-y-3 p-4">
                <div className="flex flex-wrap items-center gap-3">
                  <h3 className="panel-title">Qué aprendió</h3>
                  <Segmentado
                    etiqueta="Foto del agente"
                    valor={String(agenteVisto ?? "")}
                    onChange={(v) => setAgenteVisto(Number(v))}
                    sm
                    opciones={mostrado.agentes.map((a) => ({ valor: String(a.id), etiqueta: `${entero(a.episodios)} manos` }))}
                  />
                </div>
                {aprendido ? <LoAprendido datos={aprendido} /> : <p className="hint">Elegí una foto para ver su tabla.</p>}
              </div>
            )}
          </div>
        )}
      </section>

      <aside className="panel enter flex min-h-0 flex-col max-xl:col-span-2 max-lg:col-span-1" style={{ ["--delay" as string]: "150ms" }} aria-label="Agentes">
        <div className="panel-head">
          <h2 className="panel-title">Agentes</h2>
          <Brain className="ml-auto h-4 w-4 text-muted" aria-hidden />
        </div>
        <div className="min-h-0 flex-1 divide-y divide-line overflow-y-auto" tabIndex={0} aria-label="Regla de actualización y agentes guardados">
          <div className="space-y-2 px-4 py-3">
            <p className="mono text-[13px] leading-relaxed text-accent">{regla.formula}</p>
            <p className="hint">{regla.texto}</p>
          </div>
          {errorLista && <p className="px-4 py-3 text-label text-danger">{errorLista}</p>}
          {lista.length === 0 && !errorLista && <p className="hint px-4 py-3">Cada entrenamiento guarda fotos del agente a las 1.000, 10.000 y 100.000 manos, y al final.</p>}
          {lista.map((e) => (
            <section key={e.id} className={`space-y-2 px-4 py-3 ${elegido === e.id ? "bg-raised" : ""}`} aria-label={`Entrenamiento ${e.id}`}>
              <div className="flex items-start gap-2">
                <button
                  type="button"
                  className="min-w-0 flex-1 text-left"
                  aria-pressed={elegido === e.id}
                  onClick={() => {
                    setElegido(e.id);
                    setAgenteVisto(e.agentes.at(-1)?.id ?? null);
                  }}
                >
                  <span className="block text-label text-ink">
                    #{e.id} · {NOMBRE_ALGORITMO[e.algoritmo]} contra {NOMBRE_RIVAL_ENTRENAMIENTO[e.rival]?.toLowerCase() ?? nombrePolitica(e.rival, rivales)}
                  </span>
                  <span className="block text-[12px] text-muted">
                    α {num(e.alfa, 2)} · γ {num(e.gamma, 2)} · ε {num(e.epsilon, 2)} · {entero(e.episodios)} manos
                    {e.estado !== "listo" && ` · ${e.estado}`}
                  </span>
                </button>
                {borrando === e.id ? (
                  <button
                    type="button"
                    className="btn btn--danger btn--sm"
                    autoFocus
                    onBlur={() => setBorrando(null)}
                    onClick={async () => {
                      await borrarEntrenamiento(e.id).catch(() => undefined);
                      setBorrando(null);
                      if (elegido === e.id) setElegido(null);
                      await cargar();
                      onAgentes();
                    }}
                  >
                    Borrar
                  </button>
                ) : (
                  <button type="button" className="btn btn--quiet btn--sm btn--icon" aria-label={`Borrar el entrenamiento ${e.id}`} onClick={() => setBorrando(e.id)}>
                    <Trash2 aria-hidden />
                  </button>
                )}
              </div>
              <ul className="space-y-1">
                {e.agentes.map((a) => (
                  <li key={a.id} className="grid grid-cols-[minmax(0,1fr)_auto] items-center gap-2 text-label">
                    <span className="min-w-0">
                      <span className="block text-ink-2">{entero(a.episodios)} manos</span>
                      <span className="block truncate text-[12px] text-muted">
                        <RindeAgente agente={a} />
                      </span>
                    </span>
                    <button type="button" className="btn btn--sm" onClick={() => onJugarContra(a.politica)}>
                      <Swords aria-hidden /> Jugarle
                    </button>
                  </li>
                ))}
              </ul>
            </section>
          ))}
        </div>
      </aside>
    </div>
  );
}

/**
 * Tres vistas de la tabla Q (o de la red): el valor al empezar la mano y qué contesta a un
 * envido y a un truco. En una red no hay visitas: cada celda promedia situaciones de muestra.
 */
export function LoAprendido({ datos, unidad = "visitas" }: { datos: Aprendido; unidad?: "visitas" | "situaciones" }) {
  const valores = datos.inicio.valores.flat().filter((v): v is number => v !== null);
  const tope = Math.max(0.25, ...valores.map(Math.abs));
  return (
    <div className="space-y-5">
      <div>
        <h4 className="label mb-1">V(s) al empezar la mano = max Q, por mejor carta y tantos</h4>
        <div className="relative overflow-x-auto">
          <table className="w-full min-w-[30rem] text-label">
            <caption className="sr-only">Valor al empezar la mano según la mejor carta y los tantos</caption>
            <thead>
              <tr className="text-muted">
                <th scope="col" className="px-2 py-1 text-left font-normal">mejor carta</th>
                {datos.inicio.columnas.map((c) => (
                  <th key={c} scope="col" className="px-2 py-1 text-right font-normal">
                    {c}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {datos.inicio.filas.map((f, i) => (
                <tr key={f}>
                  <th scope="row" className="px-2 py-1 text-left font-normal text-ink-2">
                    {f}
                  </th>
                  {datos.inicio.valores[i].map((v, j) => (
                    <td
                      key={j}
                      className="num px-2 py-1 text-right text-ink"
                      title={`${datos.inicio.visitas[i][j]} ${unidad}`}
                      style={
                        v === null
                          ? undefined
                          : { background: `color-mix(in oklab, ${v >= 0 ? "var(--accent)" : "var(--danger)"} ${Math.round((Math.abs(v) / tope) * 38)}%, transparent)` }
                      }
                    >
                      {v === null ? "·" : signo(v)}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
      <TablaDecision
        titulo="Cuando le cantan envido (solo envido), por sus tantos"
        filas={datos.envido}
        acciones={["quiero", "no_quiero", "envido", "real_envido", "falta_envido"]}
        unidad={unidad}
      />
      <TablaDecision
        titulo="Cuando le cantan truco en la primera, por su mejor carta"
        filas={datos.truco}
        acciones={["quiero", "no_quiero", "retruco", "envido", "real_envido", "falta_envido"]}
        unidad={unidad}
      />
    </div>
  );
}

function TablaDecision({ titulo, filas, acciones, unidad }: { titulo: string; filas: FilaDecision[]; acciones: string[]; unidad: string }) {
  return (
    <div>
      <h4 className="label mb-1">{titulo}</h4>
      <div className="relative overflow-x-auto">
        <table className="w-full min-w-[34rem] text-label">
          <caption className="sr-only">{titulo}</caption>
          <thead>
            <tr className="text-muted">
              <th scope="col" className="px-2 py-1 text-left font-normal">
                <span className="sr-only">situación</span>
              </th>
              <th scope="col" className="px-2 py-1 text-left font-normal">
                elige
              </th>
              {acciones.map((a) => (
                <th key={a} scope="col" className="px-2 py-1 text-right font-normal">
                  {(TEXTO_ACCION[a] ?? a).replace("Quiero ", "")}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {filas.map((f) => (
              <tr key={f.grupo}>
                <th scope="row" className="px-2 py-1 text-left font-normal text-ink-2">
                  {f.grupo}
                </th>
                <td className="px-2 py-1 text-accent">{f.elige ? (TEXTO_ACCION[f.elige] ?? f.elige) : "·"}</td>
                {acciones.map((a) => {
                  const v = f.valores[a];
                  return (
                    <td key={a} className={`num px-2 py-1 text-right ${a === f.elige ? "text-accent" : "text-ink"}`} title={v?.n ? `${v.n} ${unidad}` : `sin ${unidad}`}>
                      {v?.q === null || v?.q === undefined ? "·" : signo(v.q)}
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
