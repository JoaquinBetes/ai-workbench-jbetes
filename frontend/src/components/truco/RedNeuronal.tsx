import { Cpu, Network, Swords, Trash2 } from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";
import { Area, CartesianGrid, ComposedChart, Line, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { emitirPulso, escenaRed } from "../../lib/ascii";
import { entero, num, porcentaje, segundos } from "../../lib/formato";
import { useTintas } from "../../lib/tintas";
import {
  NEURONAS,
  NOMBRE_ALGORITMO_RED,
  NOMBRE_RIVAL_ENTRENAMIENTO,
  borrarEntrenamiento,
  entrenarRed,
  listarRedes,
  nombrePolitica,
  verAprendido,
  verDispositivo,
  verTanteador,
  type AlgoritmoRed,
  type Aprendido,
  type Dispositivo,
  type EntrenamientoRed,
  type ObjetivoRed,
  type PuntoRed,
  type Rival,
  type Tanteador,
  type TamanoRed,
} from "../../lib/truco";
import { BotonCorrer, PanelConfig } from "../comparador/comun";
import { Deslizador, Interruptor, Lectura, Seccion } from "../ui/Controles";
import Segmentado from "../ui/Segmentado";
import { TipGrafico, Vacio } from "../ui/Vista";
import { LoAprendido } from "./Entrenar";
import { ControlPolitica } from "./Politicas";

const signo = (v: number | null | undefined, d = 2) => (v === null || v === undefined ? "—" : `${v >= 0 ? "+" : "−"}${num(Math.abs(v), d)}`);

const REGLAS: Record<AlgoritmoRed, { formula: string; texto: string }> = {
  monte_carlo: {
    formula: "θ ← θ − η ∇ L( Q(s,a;θ), G )",
    texto:
      "El objetivo de cada decisión es el retorno G del episodio, como en Monte Carlo tabular. En vez de mover una celda, un paso de gradiente mueve todos los pesos: lo que aprende de esta situación cambia también lo que piensa de las parecidas.",
  },
  q_learning: {
    formula: "objetivo = R + γ Q⁻(s′, argmaxₐ′ Q(s′,a′;θ))",
    texto:
      "Q-Learning con la red (DQN): el objetivo usa la estimación de s′ (bootstrapping). Q⁻ es una copia de la red que se actualiza cada 500 pasos, así el objetivo no se mueve con cada paso; la red elige a′ y la copia lo evalúa (Double DQN), para no sobreestimar.",
  },
};

const CANTIDADES: Record<ObjetivoRed, { valor: string; etiqueta: string }[]> = {
  puntos: [
    { valor: "20000", etiqueta: "20 mil" },
    { valor: "100000", etiqueta: "100 mil" },
    { valor: "500000", etiqueta: "500 mil" },
  ],
  partido: [
    { valor: "2000", etiqueta: "2 mil" },
    { valor: "10000", etiqueta: "10 mil" },
    { valor: "50000", etiqueta: "50 mil" },
  ],
};

/** Cuántos números entran a la red (la observación codificada). */
const RASGOS = 109;

const parametros = (capas: number[]) => {
  const dims = [RASGOS, ...capas, 12];
  let p = 0;
  for (let i = 0; i < dims.length - 1; i++) p += dims[i] * dims[i + 1] + dims[i + 1];
  return p;
};

export default function RedNeuronal({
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
  const [algoritmo, setAlgoritmo] = useState<AlgoritmoRed>("q_learning");
  const [objetivo, setObjetivo] = useState<ObjetivoRed>("puntos");
  const [aPuntos, setAPuntos] = useState<"15" | "30">("30");
  const [forma, setForma] = useState(true);
  const [rival, setRival] = useState("heuristico");
  const [cantidad, setCantidad] = useState<Record<ObjetivoRed, string>>({ puntos: "100000", partido: "10000" });
  const [capas, setCapas] = useState<TamanoRed>("mediana");
  const [lr, setLr] = useState(0.0005);
  const [epsilon, setEpsilon] = useState(0.05);
  const [semilla, setSemilla] = useState("42");
  const [disp, setDisp] = useState<Dispositivo | null>(null);

  const [lista, setLista] = useState<EntrenamientoRed[]>([]);
  const [errorLista, setErrorLista] = useState<string | null>(null);
  const [vivo, setVivo] = useState<{ curva: PuntoRed[]; total: number; objetivo: ObjetivoRed; parametros: number | null; disp: Dispositivo | null } | null>(null);
  const [elegido, setElegido] = useState<number | null>(null);
  const [corriendo, setCorriendo] = useState(false);
  const [aviso, setAviso] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [borrando, setBorrando] = useState<number | null>(null);
  const [aprendido, setAprendido] = useState<Aprendido | null>(null);
  const [tanteador, setTanteador] = useState<Tanteador | null>(null);
  const [cargandoAnalisis, setCargandoAnalisis] = useState(false);
  const control = useRef<AbortController | null>(null);

  const cargar = () =>
    listarRedes()
      .then((l) => {
        setLista(l);
        setErrorLista(null);
      })
      .catch((e) => setErrorLista(e instanceof Error ? e.message : String(e)));
  useEffect(() => {
    if (!activa) return;
    cargar();
    verDispositivo()
      .then(setDisp)
      .catch(() => setDisp(null));
  }, [activa]);

  const total = Number(cantidad[objetivo]);
  const unidad = objetivo === "partido" ? "partidos" : "manos";

  const correr = async () => {
    control.current?.abort();
    const c = new AbortController();
    control.current = c;
    setCorriendo(true);
    setError(null);
    setAviso(null);
    setVivo({ curva: [], total, objetivo, parametros: null, disp });
    setElegido(null);
    setAprendido(null);
    setTanteador(null);
    try {
      const s = semilla.trim() === "" ? null : Number(semilla);
      const pedido = { algoritmo, objetivo, a_puntos: Number(aPuntos), forma, rival, episodios: total, capas, lr, epsilon, semilla: Number.isFinite(s) ? s : null };
      for await (const ev of entrenarRed(pedido, c.signal)) {
        if (ev.type === "inicio") setVivo((v) => (v ? { ...v, parametros: ev.parametros, disp: ev.dispositivo } : v));
        else if (ev.type === "progreso") {
          setVivo((v) => (v ? { ...v, curva: [...v.curva, ev.punto] } : v));
          emitirPulso();
        } else if (ev.type === "aviso") setAviso(ev.message);
        else if (ev.type === "error") setError(ev.message);
        else if (ev.type === "fin" && ev.entrenamiento) {
          await cargar();
          setElegido(ev.entrenamiento.id);
          onAgentes();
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

  const mostrado = useMemo(() => {
    if (elegido !== null) {
      const e = lista.find((x) => x.id === elegido);
      if (e)
        return {
          curva: e.curva,
          total: e.episodios,
          objetivo: e.config.objetivo,
          parametros: e.config.parametros ?? null,
          disp: e.config.dispositivo ?? null,
          entrenamiento: e,
        };
    }
    if (vivo) return { ...vivo, entrenamiento: null };
    return null;
  }, [elegido, lista, vivo]);
  const agente = mostrado?.entrenamiento?.agentes.at(-1) ?? null;

  useEffect(() => {
    setAprendido(null);
    setTanteador(null);
    if (!agente) return;
    let ok = true;
    setCargandoAnalisis(true);
    Promise.allSettled([verAprendido(agente.id), verTanteador(agente.id)]).then(([a, t]) => {
      if (!ok) return;
      setAprendido(a.status === "fulfilled" ? a.value : null);
      setTanteador(t.status === "fulfilled" ? t.value : null);
      setCargandoAnalisis(false);
    });
    return () => {
      ok = false;
    };
  }, [agente?.id]);

  const ultimo = mostrado?.curva.at(-1);
  const esPartido = mostrado?.objetivo === "partido";
  const datos = (mostrado?.curva ?? []).map((p) => ({
    n: p.n,
    heuristico: p.heuristico.media,
    aleatorio: p.aleatorio.media,
    rangoH: [p.heuristico.media - p.heuristico.margen, p.heuristico.media + p.heuristico.margen],
    rangoA: [p.aleatorio.media - p.aleatorio.margen, p.aleatorio.media + p.aleatorio.margen],
    partidos: p.partidos ? p.partidos.ganados : null,
    rangoP: p.partidos ? [p.partidos.ganados - p.partidos.margen, p.partidos.ganados + p.partidos.margen] : null,
    perdida: p.perdida,
  }));
  const eje = { tick: { fill: T.apagada, fontSize: 12, fontFamily: '"IBM Plex Mono", monospace' }, axisLine: false, tickLine: false } as const;
  const cfg = mostrado?.entrenamiento;
  const regla = REGLAS[(cfg?.algoritmo as AlgoritmoRed) ?? algoritmo];
  const ritmo = ultimo ? ultimo.decisiones / Math.max(1e-6, ultimo.segundos_juego + ultimo.segundos_red) : null;
  const dispMostrado = mostrado?.disp ?? disp;

  return (
    <div className="grid min-h-0 flex-1 grid-cols-[17rem_minmax(0,1fr)_21rem] gap-3 max-xl:grid-cols-[16rem_minmax(0,1fr)] max-lg:h-auto max-lg:flex-none max-lg:grid-cols-1">
      <PanelConfig
        titulo="Red neuronal"
        meta={algoritmo === "q_learning" ? "DQN" : "Monte Carlo"}
        pie={
          <BotonCorrer
            corriendo={corriendo}
            onCorrer={correr}
            onDetener={detener}
            texto={`Entrenar ${entero(total)} ${unidad}`}
            hecho={vivo?.curva.at(-1)?.n ?? 0}
            total={total}
            deshabilitado={disp?.tipo === null}
          />
        }
      >
        <Seccion titulo="Dónde entrena">
          <p className="flex items-center gap-2 text-label text-ink">
            <Cpu className="h-4 w-4 shrink-0 text-muted" aria-hidden />
            {disp ? (disp.tipo === "cuda" ? `GPU · ${disp.nombre}` : disp.nombre) : "Consultando…"}
          </p>
          <p className="hint mt-1.5">
            {disp?.tipo === "cuda"
              ? "Los pasos de gradiente corren en la GPU. Las manos se juegan en la CPU: el motor está en Python."
              : disp?.tipo === "cpu"
                ? "No se ve una GPU: entrena en la CPU (la red es chica, igual anda)."
                : disp?.tipo === null
                  ? "Para entrenar una red hace falta torch, y no está instalado."
                  : ""}
          </p>
        </Seccion>
        <Seccion titulo="Algoritmo">
          <Segmentado
            etiqueta="Algoritmo"
            valor={algoritmo}
            onChange={setAlgoritmo}
            sm
            block
            opciones={(["monte_carlo", "q_learning"] as const).map((a) => ({ valor: a, etiqueta: NOMBRE_ALGORITMO_RED[a] }))}
          />
        </Seccion>
        <Seccion titulo="Qué tiene que lograr">
          <Segmentado
            etiqueta="Objetivo"
            valor={objetivo}
            onChange={setObjetivo}
            sm
            block
            opciones={[
              { valor: "puntos", etiqueta: "Puntos por mano" },
              { valor: "partido", etiqueta: "Ganar el partido" },
            ]}
          />
          {objetivo === "partido" && (
            <div className="mt-2.5">
              <Segmentado
                etiqueta="A cuántos puntos"
                valor={aPuntos}
                onChange={setAPuntos}
                sm
                block
                opciones={[
                  { valor: "15", etiqueta: "a 15" },
                  { valor: "30", etiqueta: "a 30" },
                ]}
              />
            </div>
          )}
          <p className="hint mt-2">
            {objetivo === "puntos"
              ? "Cada mano es un episodio y la recompensa son los puntos, como en la tabla. El tanteador arranca al azar en cada mano."
              : "Cada partido es un episodio: +1 si lo gana y −1 si lo pierde. La recompensa llega una sola vez, muchas manos después de las jugadas que la decidieron."}
          </p>
          {objetivo === "partido" && (
            <div className="mt-3 space-y-1.5">
              <Interruptor valor={forma} onChange={setForma}>
                Recompensa intermedia con un potencial
              </Interruptor>
              <p className="hint">
                {forma
                  ? "Φ(s) = (mis puntos − los del rival) / a cuánto se juega. Cada decisión recibe Φ(s′) − Φ(s), y al final ±1 − Φ(s). Lo agregado se cancela en cada partido: la mejor política es la misma, pero cada punto avisa enseguida."
                  : "Sin nada en el medio: 0 en cada decisión y ±1 al final. Tarda mucho más en aprender."}
              </p>
            </div>
          )}
        </Seccion>
        <Seccion titulo="Aprende contra">
          <Segmentado
            etiqueta="Contra quién aprende"
            valor={rival === "propio" ? "propio" : "otra"}
            onChange={(v) => setRival(v === "propio" ? "propio" : "heuristico")}
            sm
            block
            opciones={[
              { valor: "propio", etiqueta: "Sí misma" },
              { valor: "otra", etiqueta: "Una política fija" },
            ]}
          />
          {rival !== "propio" && <ControlPolitica id="red-rival" rivales={rivales} etiqueta="Política del rival" valor={rival} onCambio={setRival} />}
        </Seccion>
        <Seccion titulo={objetivo === "partido" ? "Partidos" : "Manos"}>
          <Segmentado
            etiqueta={objetivo === "partido" ? "Partidos de entrenamiento" : "Manos de entrenamiento"}
            valor={cantidad[objetivo]}
            onChange={(v) => setCantidad((c) => ({ ...c, [objetivo]: v }))}
            sm
            block
            opciones={CANTIDADES[objetivo]}
          />
        </Seccion>
        <Seccion titulo="Tamaño de la red">
          <Segmentado
            etiqueta="Tamaño de la red"
            valor={capas}
            onChange={setCapas}
            sm
            block
            opciones={[
              { valor: "chica", etiqueta: "Chica" },
              { valor: "mediana", etiqueta: "Mediana" },
              { valor: "grande", etiqueta: "Grande" },
            ]}
          />
          <p className="hint mt-2">
            {RASGOS} rasgos → {NEURONAS[capas].join(" → ")} → 12 acciones · {entero(parametros(NEURONAS[capas]))} parámetros
          </p>
        </Seccion>
        <Seccion titulo="Hiperparámetros">
          <div className="space-y-4">
            <Deslizador etiqueta="η · tasa de aprendizaje (Adam)" valor={lr} min={0.0001} max={0.003} paso={0.0001} decimales={4} onChange={setLr} />
            <Deslizador etiqueta="ε al final (arranca en 0,3)" valor={epsilon} min={0} max={0.3} paso={0.01} onChange={setEpsilon} />
          </div>
        </Seccion>
        <Seccion titulo="Semilla" para="red-semilla">
          <input id="red-semilla" className="field field--mono w-full" inputMode="numeric" value={semilla} onChange={(e) => setSemilla(e.target.value.replace(/[^0-9]/g, ""))} placeholder="al azar" />
        </Seccion>
      </PanelConfig>

      <section className="panel enter flex min-h-0 flex-col" style={{ ["--delay" as string]: "120ms" }} aria-label="Curva de aprendizaje de la red">
        <div className="panel-head">
          <h2 className="panel-title">Curva de aprendizaje</h2>
          {cfg && (
            <span className="panel-meta ml-auto truncate max-md:hidden">
              #{cfg.id} · {NOMBRE_ALGORITMO_RED[cfg.algoritmo]} contra {NOMBRE_RIVAL_ENTRENAMIENTO[cfg.rival]?.toLowerCase() ?? nombrePolitica(cfg.rival, rivales)} ·{" "}
              {cfg.config.objetivo === "partido" ? `partidos a ${cfg.config.a_puntos}` : "puntos por mano"} · {cfg.config.neuronas.join("·")}
            </span>
          )}
        </div>
        {(error || aviso) && (
          <p className={`border-b border-line px-4 py-2 text-label ${error ? "text-danger" : "text-doubt"}`} role="alert">
            {error ?? aviso}
          </p>
        )}
        {!mostrado || mostrado.curva.length === 0 ? (
          <Vacio titulo={corriendo ? "Jugando las primeras manos…" : "Una función en vez de una tabla"} escena={escenaRed} etiquetaEscena="Una red de nodos con señales que la cruzan.">
            La red recibe la observación entera y devuelve Q(s,a) de las 12 acciones. Juega 128 mesas a la vez, guarda lo que pasa en una memoria y aprende
            con lotes al azar de esa memoria.
          </Vacio>
        ) : (
          <div className="min-h-0 flex-1 overflow-y-auto max-lg:overflow-visible" tabIndex={0} aria-label="Resultados del entrenamiento de la red">
            <div className="grid grid-cols-4 divide-x divide-line border-b border-line max-md:grid-cols-2">
              <Lectura
                etiqueta="Contra el heurístico"
                valor={signo(ultimo?.heuristico.media)}
                unidad="pts/mano"
                tono="accent"
                detalle={ultimo ? `± ${num(ultimo.heuristico.margen, 2)} · ${entero(ultimo.heuristico.n)} manos` : undefined}
              />
              {esPartido ? (
                <Lectura
                  etiqueta="Partidos ganados"
                  valor={porcentaje(ultimo?.partidos?.ganados, 0)}
                  detalle={ultimo?.partidos ? `a ${cfg?.config.a_puntos ?? aPuntos} · ± ${num(ultimo.partidos.margen * 100, 0)} pp` : undefined}
                />
              ) : (
                <Lectura etiqueta="Contra el aleatorio" valor={signo(ultimo?.aleatorio.media)} unidad="pts/mano" detalle={ultimo ? `± ${num(ultimo.aleatorio.margen, 2)}` : undefined} />
              )}
              <Lectura etiqueta="Decisiones/s" valor={entero(ritmo)} detalle={ultimo ? `${entero(ultimo.decisiones)} en ${segundos(ultimo.segundos)}` : undefined} />
              <Lectura
                etiqueta={esPartido ? "Partidos jugados" : "Manos jugadas"}
                valor={entero(ultimo?.n)}
                detalle={ultimo ? (esPartido ? `${entero(ultimo.manos)} manos` : `${entero(ultimo.pasos)} pasos de gradiente`) : undefined}
              />
            </div>

            <div className="border-b border-line p-4">
              <div className="hint">
                Puntos por mano jugando sin explorar contra las dos políticas fijas, en las mismas manos que se usan para medir las tablas Q: los números se pueden comparar.
              </div>
              <div className="mt-2 h-52">
                <ResponsiveContainer width="100%" height="100%">
                  <ComposedChart data={datos} margin={{ top: 8, right: 14, bottom: 0, left: -12 }}>
                    <CartesianGrid stroke={T.pista} strokeDasharray="2 3" vertical={false} />
                    <XAxis dataKey="n" type="number" domain={[0, "dataMax"]} tickFormatter={(v) => entero(v)} {...eje} />
                    <YAxis tickFormatter={(v) => signo(v, 1)} width={52} {...eje} />
                    <ReferenceLine y={0} stroke={T.apagada} strokeDasharray="4 4" />
                    <Tooltip
                      content={
                        <TipGrafico
                          formato={(v) => signo(v, 2)}
                          nombres={{ heuristico: "contra el heurístico", aleatorio: "contra el aleatorio" }}
                          formatoEtiqueta={(v) => `${entero(Number(v))} ${esPartido ? "partidos" : "manos"}`}
                        />
                      }
                    />
                    <Area dataKey="rangoH" stroke="none" fill={series[0]} fillOpacity={0.16} isAnimationActive={false} activeDot={false} legendType="none" tooltipType="none" />
                    <Area dataKey="rangoA" stroke="none" fill={series[1]} fillOpacity={0.14} isAnimationActive={false} activeDot={false} legendType="none" tooltipType="none" />
                    <Line dataKey="heuristico" stroke={series[0]} strokeWidth={2} dot={{ r: 2.5, fill: series[0], strokeWidth: 0 }} isAnimationActive={false} />
                    <Line dataKey="aleatorio" stroke={series[1]} strokeWidth={2} dot={{ r: 2.5, fill: series[1], strokeWidth: 0 }} isAnimationActive={false} />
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
              </div>
            </div>

            <div className={`grid divide-line border-b border-line ${esPartido ? "grid-cols-2 divide-x max-md:grid-cols-1 max-md:divide-x-0 max-md:divide-y" : "grid-cols-1"}`}>
              {esPartido && (
                <div className="p-4">
                  <h3 className="label">Partidos ganados al heurístico</h3>
                  <div className="mt-2 h-36">
                    <ResponsiveContainer width="100%" height="100%">
                      <ComposedChart data={datos} margin={{ top: 6, right: 10, bottom: 0, left: 0 }}>
                        <CartesianGrid stroke={T.pista} strokeDasharray="2 3" vertical={false} />
                        <XAxis dataKey="n" type="number" domain={[0, "dataMax"]} tickFormatter={(v) => entero(v)} {...eje} />
                        <YAxis domain={[0, 1]} ticks={[0, 0.5, 1]} tickFormatter={(v) => `${Math.round(v * 100)} %`} width={48} {...eje} />
                        <ReferenceLine y={0.5} stroke={T.apagada} strokeDasharray="4 4" />
                        <Tooltip content={<TipGrafico formato={(v) => porcentaje(v, 0)} nombres={{ partidos: "ganados" }} formatoEtiqueta={(v) => `${entero(Number(v))} partidos`} />} />
                        <Area dataKey="rangoP" stroke="none" fill={series[0]} fillOpacity={0.16} isAnimationActive={false} activeDot={false} legendType="none" tooltipType="none" />
                        <Line dataKey="partidos" stroke={series[0]} strokeWidth={2} dot={{ r: 2.5, fill: series[0], strokeWidth: 0 }} isAnimationActive={false} />
                      </ComposedChart>
                    </ResponsiveContainer>
                  </div>
                </div>
              )}
              <div className="p-4">
                <h3 className="label">Pérdida (Huber) de los últimos pasos</h3>
                <div className="mt-2 h-36">
                  <ResponsiveContainer width="100%" height="100%">
                    <ComposedChart data={datos} margin={{ top: 6, right: 10, bottom: 0, left: 0 }}>
                      <CartesianGrid stroke={T.pista} strokeDasharray="2 3" vertical={false} />
                      <XAxis dataKey="n" type="number" domain={[0, "dataMax"]} tickFormatter={(v) => entero(v)} {...eje} />
                      <YAxis tickFormatter={(v) => num(v, 3)} width={48} {...eje} />
                      <Tooltip content={<TipGrafico formato={(v) => num(v, 3)} nombres={{ perdida: "pérdida" }} formatoEtiqueta={(v) => `${entero(Number(v))} ${esPartido ? "partidos" : "manos"}`} />} />
                      <Line dataKey="perdida" stroke={series[2]} strokeWidth={2} dot={false} isAnimationActive={false} connectNulls />
                    </ComposedChart>
                  </ResponsiveContainer>
                </div>
                <p className="hint mt-1">No baja a cero ni tiene por qué: el objetivo se mueve a medida que la política cambia.</p>
              </div>
            </div>

            {ultimo && <Tiempo punto={ultimo} disp={dispMostrado} parametros={mostrado.parametros} />}

            {agente && (
              <div className="space-y-6 p-4">
                {cargandoAnalisis && !tanteador && <p className="hint">Mirando la red en miles de situaciones…</p>}
                {tanteador && <MapasTanteador datos={tanteador} objetivo={mostrado.objetivo} />}
                {aprendido && (
                  <div className="space-y-3">
                    <h3 className="panel-title">Qué aprendió</h3>
                    <p className="hint">
                      La red no tiene filas: se le muestran miles de situaciones al azar y se promedia lo que contesta. Por eso no hay casilleros vacíos.
                    </p>
                    <LoAprendido datos={aprendido} unidad="situaciones" />
                  </div>
                )}
              </div>
            )}
          </div>
        )}
      </section>

      <aside className="panel enter flex min-h-0 flex-col max-xl:col-span-2 max-lg:col-span-1" style={{ ["--delay" as string]: "150ms" }} aria-label="Redes">
        <div className="panel-head">
          <h2 className="panel-title">Redes</h2>
          <Network className="ml-auto h-4 w-4 text-muted" aria-hidden />
        </div>
        <div className="min-h-0 flex-1 divide-y divide-line overflow-y-auto" tabIndex={0} aria-label="Regla de actualización y redes guardadas">
          <div className="space-y-2 px-4 py-3">
            <p className="mono text-[13px] leading-relaxed text-accent">{regla.formula}</p>
            <p className="hint">{regla.texto}</p>
          </div>
          {errorLista && <p className="px-4 py-3 text-label text-danger">{errorLista}</p>}
          {lista.length === 0 && !errorLista && <p className="hint px-4 py-3">Cada red entrenada queda guardada y se le puede jugar, ponerla en un torneo o mirarla en Faroles.</p>}
          {lista.map((e) => {
            const a = e.agentes.at(-1);
            return (
              <section key={e.id} className={`space-y-2 px-4 py-3 ${elegido === e.id ? "bg-raised" : ""}`} aria-label={`Red ${e.id}`}>
                <div className="flex items-start gap-2">
                  <button type="button" className="min-w-0 flex-1 text-left" aria-pressed={elegido === e.id} onClick={() => setElegido(e.id)}>
                    <span className="block text-label text-ink">
                      #{e.id} · {NOMBRE_ALGORITMO_RED[e.algoritmo] ?? e.algoritmo} contra {NOMBRE_RIVAL_ENTRENAMIENTO[e.rival]?.toLowerCase() ?? nombrePolitica(e.rival, rivales)}
                    </span>
                    <span className="block text-[12px] text-muted">
                      {e.config.objetivo === "partido"
                        ? `${entero(e.episodios)} partidos a ${e.config.a_puntos}${e.config.forma ? " · con potencial" : ""}`
                        : `${entero(e.episodios)} manos`}{" "}
                      · {e.config.capas}
                      {e.segundos ? ` · ${segundos(e.segundos)}` : ""}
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
                    <button type="button" className="btn btn--quiet btn--sm btn--icon" aria-label={`Borrar la red ${e.id}`} onClick={() => setBorrando(e.id)}>
                      <Trash2 aria-hidden />
                    </button>
                  )}
                </div>
                {a && (
                  <div className="grid grid-cols-[minmax(0,1fr)_auto] items-center gap-2 text-label">
                    <span className="num min-w-0 text-[12px] text-muted">
                      <span className="block">{signo(a.evaluacion.heuristico.media)} pts/mano al heurístico</span>
                      <span className="block">
                        {a.evaluacion.partidos
                          ? `${porcentaje(a.evaluacion.partidos.ganados, 0)} de partidos ganados`
                          : `${signo(a.evaluacion.aleatorio.media)} pts/mano al aleatorio`}
                      </span>
                    </span>
                    <button type="button" className="btn btn--sm" onClick={() => onJugarContra(a.politica)}>
                      <Swords aria-hidden /> Jugarle
                    </button>
                  </div>
                )}
              </section>
            );
          })}
        </div>
      </aside>
    </div>
  );
}

/** Dónde se va el tiempo: jugar las manos (motor en Python, CPU) o aprender (pasos de gradiente). */
function Tiempo({ punto, disp, parametros }: { punto: PuntoRed; disp: Dispositivo | null; parametros: number | null }) {
  const { series } = useTintas();
  const total = punto.segundos_juego + punto.segundos_red;
  const fJuego = total ? punto.segundos_juego / total : 0;
  const donde = disp?.tipo === "cuda" ? "GPU" : "CPU";
  return (
    <div className="space-y-2.5 border-b border-line p-4">
      <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
        <h3 className="label">Dónde se va el tiempo</h3>
        <span className="hint">
          {disp?.tipo === "cuda" ? `${disp.nombre}` : (disp?.nombre ?? "")}
          {parametros ? ` · ${entero(parametros)} parámetros` : ""}
          {punto.memoria_gpu_mb ? ` · ${entero(punto.memoria_gpu_mb)} MB de VRAM` : ""}
        </span>
      </div>
      <div className="flex h-3 w-full gap-0.5" role="img" aria-label={`Jugar ${porcentaje(fJuego, 0)}, aprender ${porcentaje(1 - fJuego, 0)}`}>
        <span className="h-full" style={{ width: `${fJuego * 100}%`, background: series[1] }} />
        <span className="h-full" style={{ width: `${(1 - fJuego) * 100}%`, background: series[0] }} />
      </div>
      <div className="flex flex-wrap gap-x-5 gap-y-1 text-label text-ink-2">
        <span className="flex items-center gap-1.5">
          <span className="h-2 w-2" style={{ background: series[1] }} aria-hidden />
          Jugar las manos (CPU) <span className="num text-ink">{porcentaje(fJuego, 0)}</span> · {segundos(punto.segundos_juego)}
        </span>
        <span className="flex items-center gap-1.5">
          <span className="h-2 w-2" style={{ background: series[0] }} aria-hidden />
          Aprender ({donde}) <span className="num text-ink">{porcentaje(1 - fJuego, 0)}</span> · {segundos(punto.segundos_red)} · {entero(punto.pasos)} pasos
        </span>
      </div>
    </div>
  );
}

/** Tres mapas del tanteador: el valor al empezar una mano, cuándo abre con falta envido y cómo contesta una. */
function MapasTanteador({ datos, objetivo }: { datos: Tanteador; objetivo: ObjetivoRed }) {
  const tantosDisponibles = Object.keys(datos.falta);
  const [tantos, setTantos] = useState(tantosDisponibles.includes("27") ? "27" : tantosDisponibles[0]);
  const esPartido = objetivo === "partido";
  const falta = datos.falta[tantos];
  const celdas = datos.a_puntos * datos.a_puntos;
  const quiere = falta.flat().filter((v) => v > 0).length / celdas;
  const abre = datos.abre.flat().reduce((a, b) => a + b, 0) / celdas;
  const topeV = Math.max(0.05, ...datos.valor.flat().map(Math.abs));
  const topeF = Math.max(0.05, ...falta.flat().map(Math.abs));
  const mano = datos.manos_falta[tantos]?.map(([n, p]) => `${n} de ${p}`).join(", ");
  return (
    <div className="space-y-3">
      <h3 className="panel-title">Lo que cambia con el tanteador</h3>
      <p className="hint">
        La red recibe cuánto le falta a cada uno para ganar, así que lo que hace puede depender del tanteador; la tabla Q solo veía cuánto vale la falta. Partido a{" "}
        {datos.a_puntos}, al empezar una mano; abajo a la izquierda, 0 a 0.
      </p>
      <div className="grid grid-cols-3 gap-5 max-xl:grid-cols-2 max-md:grid-cols-1">
        <Mapa
          titulo={esPartido ? "Probabilidad de ganar el partido" : "V(s) al empezar la mano"}
          matriz={datos.valor}
          color={(v) => (esPartido ? `color-mix(in oklab, var(--accent) ${Math.round(Math.max(0, Math.min(1, (v + 1) / 2)) * 85)}%, transparent)` : diverge(v, topeV))}
          leer={(v) => (esPartido ? porcentaje(Math.max(0, Math.min(1, (v + 1) / 2)), 0) : `${signo(v)} pts`)}
          pie={esPartido ? "(1 + V) / 2, siendo mano: con recompensa ±1 al final, V estima 2·P(ganar) − 1." : "Puntos que espera sacar en la mano, siendo mano."}
        />
        <Mapa
          titulo="Abre la mano con falta envido"
          matriz={datos.abre}
          color={(v) => `color-mix(in oklab, var(--accent) ${Math.round(v * 85)}%, transparent)`}
          leer={(v) => `en el ${porcentaje(v, 0)} de los repartos`}
          pie={`Fracción de repartos en que su primera jugada, siendo mano, es cantar falta envido. En promedio, el ${porcentaje(abre, 0)}.`}
        />
        <div>
          <Mapa
            titulo="Le cantan falta envido de entrada"
            matriz={falta}
            color={(v) => diverge(v, topeF)}
            leer={(v) => `${v > 0 ? "la quiere" : "no la quiere"} (${signo(v)})`}
            pie={`Q(quiero) − Q(no quiero) con ${mano}. La quiere en el ${porcentaje(quiere, 0)} de los tanteadores.`}
          />
          <div className="mt-2">
            <Segmentado
              etiqueta="Tantos de la mano"
              valor={tantos}
              onChange={setTantos}
              sm
              opciones={tantosDisponibles.map((t) => ({ valor: t, etiqueta: t }))}
            />
          </div>
        </div>
      </div>
    </div>
  );
}

const diverge = (v: number, tope: number) =>
  `color-mix(in oklab, ${v >= 0 ? "var(--accent)" : "var(--danger)"} ${Math.round(Math.min(1, Math.abs(v) / tope) * 80)}%, transparent)`;

/** Una matriz n×n como mapa de calor: filas = mis puntos (de abajo hacia arriba), columnas = los del rival. */
function Mapa({
  titulo,
  matriz,
  color,
  leer,
  pie,
}: {
  titulo: string;
  matriz: number[][];
  color: (v: number) => string;
  leer: (v: number) => string;
  pie: string;
}) {
  const n = matriz.length;
  const [celda, setCelda] = useState<[number, number] | null>(null);
  const marcas = [0, Math.round(n / 3), Math.round((2 * n) / 3), n - 1];
  return (
    <figure className="m-0 space-y-1.5">
      <figcaption className="label min-h-10">{titulo}</figcaption>
      <div className="grid grid-cols-[1.75rem_minmax(0,1fr)] gap-1">
        <div className="relative text-[11px] text-muted" aria-hidden>
          {marcas.map((m) => (
            <span key={m} className="num absolute right-1" style={{ bottom: `${((m + 0.5) / n) * 100}%`, transform: "translateY(50%)" }}>
              {m}
            </span>
          ))}
        </div>
        <div
          className="grid aspect-square w-full border border-line"
          style={{ gridTemplateColumns: `repeat(${n}, minmax(0, 1fr))` }}
          role="img"
          aria-label={`${titulo}. Mapa de ${n} por ${n} tanteadores.`}
          onPointerLeave={() => setCelda(null)}
        >
          {Array.from({ length: n }, (_, fila) => n - 1 - fila).flatMap((yo) =>
            matriz[yo].map((v, rival) => (
              <span key={`${yo}-${rival}`} style={{ background: color(v) }} onPointerEnter={() => setCelda([yo, rival])} />
            )),
          )}
        </div>
        <span />
        <div className="relative h-4 text-[11px] text-muted" aria-hidden>
          {marcas.map((m) => (
            <span key={m} className="num absolute" style={{ left: `${((m + 0.5) / n) * 100}%`, transform: "translateX(-50%)" }}>
              {m}
            </span>
          ))}
        </div>
      </div>
      <p className="text-label text-ink-2">
        <span className="text-muted">mis puntos ↑ · los del rival →</span>
        {celda && (
          <span className="num ml-2 text-ink">
            {celda[0]} a {celda[1]}: {leer(matriz[celda[0]][celda[1]])}
          </span>
        )}
      </p>
      <p className="hint">{pie}</p>
    </figure>
  );
}
