import { Plus, Trophy, X } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { emitirPulso, escenaDiana } from "../../lib/ascii";
import { entero, num, porcentaje, segundos } from "../../lib/formato";
import { useTintas } from "../../lib/tintas";
import {
  armarLLM,
  esLLM,
  listarTorneos,
  nombrePolitica,
  torneo,
  type EstadisticasLLM,
  type ResumenTorneo,
  type Rival,
  type TorneoGuardado,
} from "../../lib/truco";
import { BotonCorrer, PanelConfig } from "../comparador/comun";
import { Lectura, Seccion } from "../ui/Controles";
import Segmentado from "../ui/Segmentado";
import { TipGrafico, Vacio } from "../ui/Vista";
import { ControlLLM, ControlModificador, SelectPolitica } from "./Politicas";

const MAX = 4;
const signo = (v: number | null | undefined, d = 2) => (v === null || v === undefined ? "—" : `${v >= 0 ? "+" : "−"}${num(Math.abs(v), d)}`);

export default function Torneo({ activa, rivales, modelos }: { activa: boolean; rivales: Rival[]; modelos: string[] }) {
  const { tinta: T, series } = useTintas();
  const [participantes, setParticipantes] = useState<string[]>(["heuristico", "aleatorio"]);
  const [nuevo, setNuevo] = useState("heuristico~e0.2");
  const [repartos, setRepartos] = useState<"10" | "50" | "200" | "1000">("50");
  const [resumen, setResumen] = useState<ResumenTorneo | null>(null);
  const [llm, setLlm] = useState<EstadisticasLLM | null>(null);
  const [progreso, setProgreso] = useState<{ manos: number; total: number; segundos: number } | null>(null);
  const [corriendo, setCorriendo] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [guardados, setGuardados] = useState<TorneoGuardado[]>([]);
  const control = useRef<AbortController | null>(null);

  const conLLM = participantes.some(esLLM);
  const limiteLLM = conLLM && Number(repartos) > 100;
  const cargar = () => listarTorneos().then(setGuardados).catch(() => setGuardados([]));
  useEffect(() => {
    if (activa) cargar();
  }, [activa]);

  const agregar = () => {
    if (participantes.length >= MAX || participantes.includes(nuevo)) return;
    if (esLLM(nuevo) && conLLM) {
      setError("Un solo LLM por torneo: dos modelos no entran juntos en la VRAM.");
      return;
    }
    setError(null);
    setParticipantes((p) => [...p, nuevo]);
  };

  const correr = async () => {
    control.current?.abort();
    const c = new AbortController();
    control.current = c;
    setCorriendo(true);
    setError(null);
    setResumen(null);
    setLlm(null);
    setProgreso(null);
    try {
      for await (const ev of torneo(participantes, Number(repartos), c.signal)) {
        if (ev.type === "inicio") setProgreso({ manos: 0, total: ev.manos, segundos: 0 });
        else if (ev.type === "progreso") {
          setResumen(ev.resumen);
          setLlm(ev.llm);
          setProgreso({ manos: ev.manos, total: ev.total, segundos: ev.segundos });
          emitirPulso();
        } else if (ev.type === "fin") {
          setResumen(ev.resumen);
          setLlm(ev.llm);
          cargar();
        } else if (ev.type === "error") setError(ev.message);
      }
    } catch (e) {
      if (!c.signal.aborted) setError(e instanceof Error ? e.message : String(e));
    } finally {
      if (control.current === c) setCorriendo(false);
    }
  };

  const abrir = (t: TorneoGuardado) => {
    if (!t.resultado) return;
    setResumen(t.resultado);
    setLlm(t.llm);
    setProgreso({ manos: t.resultado.manos, total: t.resultado.manos, segundos: t.segundos ?? 0 });
  };

  const nombres = resumen?.participantes ?? participantes;
  const historia = (resumen?.historia ?? []).map((h) => Object.fromEntries([["mano", h.mano], ...h.elo.map((e, i) => [`p${i}`, e])]));
  const eje = { tick: { fill: T.apagada, fontSize: 12, fontFamily: '"IBM Plex Mono", monospace' }, axisLine: false, tickLine: false } as const;
  const faltan =
    progreso && progreso.manos > 0 && progreso.manos < progreso.total ? (progreso.segundos / progreso.manos) * (progreso.total - progreso.manos) : null;
  const topeCelda = Math.max(0.5, ...(resumen?.puntos.flat().map((c) => (c ? Math.abs(c.media) : 0)) ?? [0]));

  return (
    <div className="grid min-h-0 flex-1 grid-cols-[18rem_minmax(0,1fr)_20rem] gap-3 max-xl:grid-cols-[17rem_minmax(0,1fr)] max-lg:h-auto max-lg:flex-none max-lg:grid-cols-1">
      <PanelConfig
        titulo="Torneo"
        meta={`${participantes.length} de ${MAX}`}
        pie={
          <BotonCorrer
            corriendo={corriendo}
            onCorrer={correr}
            onDetener={() => {
              control.current?.abort();
              setCorriendo(false);
            }}
            texto="Jugar el torneo"
            hecho={progreso?.manos ?? 0}
            total={progreso?.total ?? 1}
            deshabilitado={participantes.length < 2 || limiteLLM}
          />
        }
      >
        <Seccion titulo="Participantes">
          <ul className="space-y-1" aria-label="Participantes del torneo">
            {participantes.map((p, i) => (
              <li key={p} className="flex items-center gap-2 border border-line px-2.5 py-1.5">
                <span className="h-2.5 w-2.5 flex-none" style={{ background: series[i] }} aria-hidden />
                <span className="min-w-0 flex-1 truncate text-label text-ink">{nombrePolitica(p, rivales)}</span>
                <button
                  type="button"
                  className="btn btn--quiet btn--sm btn--icon"
                  aria-label={`Sacar a ${nombrePolitica(p, rivales)}`}
                  onClick={() => setParticipantes((x) => x.filter((y) => y !== p))}
                  disabled={corriendo}
                >
                  <X aria-hidden />
                </button>
              </li>
            ))}
          </ul>
        </Seccion>
        {participantes.length < MAX && (
          <Seccion titulo="Sumar" para="tor-nuevo">
            <div className="space-y-2.5">
              <SelectPolitica
                id="tor-nuevo"
                rivales={rivales}
                valor={esLLM(nuevo) ? "llm" : nuevo}
                onCambio={(v) => setNuevo(v === "llm" ? armarLLM(modelos.includes("qwen3:8b") ? "qwen3:8b" : (modelos[0] ?? "qwen3:8b"), false) : v)}
                conLLM={modelos.length > 0}
              />
              {esLLM(nuevo) ? (
                <ControlLLM id="tor-llm" spec={nuevo} modelos={modelos} onCambio={setNuevo} />
              ) : (
                nuevo.split("~")[0] !== "aleatorio" && <ControlModificador id="tor-modo" spec={nuevo} onCambio={setNuevo} />
              )}
              <button type="button" className="btn btn--sm w-full" onClick={agregar} disabled={participantes.includes(nuevo) || corriendo}>
                <Plus aria-hidden /> Sumar al torneo
              </button>
            </div>
          </Seccion>
        )}
        <Seccion titulo="Repartos por cruce">
          <Segmentado
            etiqueta="Repartos por cruce"
            valor={repartos}
            onChange={setRepartos}
            sm
            block
            opciones={[
              { valor: "10", etiqueta: "10" },
              { valor: "50", etiqueta: "50" },
              { valor: "200", etiqueta: "200" },
              { valor: "1000", etiqueta: "1.000" },
            ]}
          />
          <p className={`hint ${limiteLLM ? "text-doubt" : ""}`}>
            {limiteLLM
              ? "Con un LLM, hasta 100 repartos por cruce: cada jugada suya es una consulta al modelo."
              : "Cada reparto se juega dos veces, cambiando de asiento: las mismas cartas para los dos, así la suerte se cancela."}
          </p>
        </Seccion>
      </PanelConfig>

      <section className="panel enter flex min-h-0 flex-col" style={{ ["--delay" as string]: "120ms" }} aria-label="Tabla del torneo">
        <div className="panel-head">
          <h2 className="panel-title">Tabla</h2>
          {progreso && (
            <span className="panel-meta ml-auto">
              {entero(progreso.manos)} de {entero(progreso.total)} manos · {segundos(progreso.segundos)}
              {faltan !== null && ` · faltan ~${segundos(faltan)}`}
            </span>
          )}
        </div>
        {error && (
          <p className="border-b border-line px-4 py-2 text-label text-danger" role="alert">
            {error}
          </p>
        )}
        {!resumen ? (
          <Vacio titulo="Todos contra todos" escena={escenaDiana} etiquetaEscena="Una diana a la que llegan dardos.">
            Cada participante juega contra cada otro los mismos repartos, de los dos lados. Al final, la tabla dice quién juega mejor y por cuánto.
          </Vacio>
        ) : (
          <div className="min-h-0 flex-1 overflow-y-auto max-lg:overflow-visible" tabIndex={0} aria-label="Resultados del torneo">
            <div className="relative overflow-x-auto border-b border-line">
              <table className="w-full min-w-[36rem] text-left text-label">
                <caption className="sr-only">Posiciones del torneo</caption>
                <thead>
                  <tr className="border-b border-line text-muted">
                    <th scope="col" className="px-4 py-2 font-normal">
                      #
                    </th>
                    <th scope="col" className="px-2 py-2 font-normal">
                      Participante
                    </th>
                    <th scope="col" className="px-2 py-2 text-right font-normal">
                      Bradley-Terry
                    </th>
                    <th scope="col" className="px-2 py-2 text-right font-normal">
                      Elo
                    </th>
                    <th scope="col" className="px-2 py-2 text-right font-normal">
                      Pts por mano
                    </th>
                    <th scope="col" className="px-4 py-2 text-right font-normal">
                      Manos ganadas
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {resumen.ranking.map((r, k) => {
                    const i = nombres.indexOf(r.nombre);
                    return (
                      <tr key={r.nombre} className="border-b border-line">
                        <td className="num px-4 py-2 text-muted">{k + 1}</td>
                        <td className="px-2 py-2">
                          <span className="flex items-center gap-2">
                            <span className="h-2.5 w-2.5 flex-none" style={{ background: series[i] }} aria-hidden />
                            <span className={k === 0 ? "text-accent" : "text-ink"}>{nombrePolitica(r.nombre, rivales)}</span>
                          </span>
                        </td>
                        <td className="num px-2 py-2 text-right text-ink">{Math.round(r.bt)}</td>
                        <td className="num px-2 py-2 text-right text-ink-2">{Math.round(r.elo)}</td>
                        <td className="num px-2 py-2 text-right text-ink">{signo(r.puntos_por_mano)}</td>
                        <td className="num px-4 py-2 text-right text-ink-2">{r.ganadas === null ? "—" : porcentaje(r.ganadas, 0)}</td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>

            <div className="border-b border-line p-4">
              <h3 className="panel-title">Elo mano a mano</h3>
              <div className="hint">Cómo se movió el Elo de cada uno a medida que se jugaban las manos (K = 16, todos empiezan en 1500).</div>
              <div className="mt-2 h-52">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={historia} margin={{ top: 8, right: 14, bottom: 0, left: -6 }}>
                    <CartesianGrid stroke={T.pista} strokeDasharray="2 3" vertical={false} />
                    <XAxis dataKey="mano" type="number" domain={["dataMin", "dataMax"]} tickFormatter={(v) => entero(v)} {...eje} />
                    <YAxis domain={["auto", "auto"]} width={46} tickFormatter={(v) => String(Math.round(v))} {...eje} />
                    <Tooltip
                      content={
                        <TipGrafico
                          formato={(v) => String(Math.round(v))}
                          nombres={Object.fromEntries(nombres.map((n, i) => [`p${i}`, nombrePolitica(n, rivales)]))}
                          formatoEtiqueta={(v) => `mano ${entero(Number(v))}`}
                        />
                      }
                    />
                    {nombres.map((n, i) => (
                      <Line key={n} dataKey={`p${i}`} stroke={series[i]} strokeWidth={2} dot={false} isAnimationActive={false} />
                    ))}
                  </LineChart>
                </ResponsiveContainer>
              </div>
            </div>

            <div className="p-4">
              <h3 className="panel-title">Puntos por mano, fila contra columna</h3>
              <div className="hint mb-2">Cuánto le saca, en promedio, cada uno (fila) a cada otro (columna), con su intervalo del 95 %.</div>
              <div className="relative overflow-x-auto">
                <table className="w-full min-w-[30rem] text-label">
                  <caption className="sr-only">Puntos por mano de cada participante contra cada otro</caption>
                  <thead>
                    <tr className="text-muted">
                      <th scope="col" className="px-2 py-1 text-left font-normal">
                        <span className="sr-only">participante</span>
                      </th>
                      {nombres.map((n) => (
                        <th key={n} scope="col" className="px-2 py-1 text-right font-normal">
                          {nombrePolitica(n, rivales)}
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {nombres.map((n, i) => (
                      <tr key={n}>
                        <th scope="row" className="px-2 py-1 text-left font-normal text-ink-2">
                          {nombrePolitica(n, rivales)}
                        </th>
                        {resumen.puntos[i].map((c, j) => (
                          <td
                            key={j}
                            className="num px-2 py-1.5 text-right text-ink"
                            title={c ? `${entero(c.manos)} manos · ganó ${porcentaje(c.ganadas, 0)}` : undefined}
                            style={
                              c
                                ? { background: `color-mix(in oklab, ${c.media >= 0 ? "var(--accent)" : "var(--danger)"} ${Math.round((Math.abs(c.media) / topeCelda) * 38)}%, transparent)` }
                                : undefined
                            }
                          >
                            {c ? (
                              <>
                                {signo(c.media)}
                                <span className="block text-[12px] text-muted">± {num(c.margen, 2)}</span>
                              </>
                            ) : (
                              "·"
                            )}
                          </td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          </div>
        )}
      </section>

      <aside className="panel enter flex min-h-0 flex-col max-xl:col-span-2 max-lg:col-span-1" style={{ ["--delay" as string]: "150ms" }} aria-label="El LLM y los torneos guardados">
        <div className="panel-head">
          <h2 className="panel-title">{llm ? "El LLM en la mesa" : "Cómo se mide"}</h2>
          <Trophy className="ml-auto h-4 w-4 text-muted" aria-hidden />
        </div>
        <div className="min-h-0 flex-1 divide-y divide-line overflow-y-auto" tabIndex={0} aria-label="Detalle">
          {llm && (
            <>
              <div className="grid grid-cols-2 divide-x divide-line">
                <Lectura etiqueta="Decisiones" valor={entero(llm.decisiones)} detalle={`${entero(llm.tokens)} tokens`} />
                <Lectura
                  etiqueta="Por decisión"
                  valor={llm.segundos_por_decision === null ? "—" : num(llm.segundos_por_decision, 1)}
                  unidad="s"
                  detalle={llm.respaldos ? `${llm.respaldos} sin respuesta` : "todas respondidas"}
                />
              </div>
              <section className="space-y-1.5 px-4 py-3" aria-label="Últimas razones del LLM">
                <h3 className="label">Lo último que dijo</h3>
                <ol className="space-y-1.5">
                  {[...llm.razones].reverse().map((r, i) => (
                    <li key={i} className="text-label">
                      <span className="text-accent">{r.texto}</span> <span className="prosa text-ink-2">— {r.razon}</span>
                    </li>
                  ))}
                </ol>
              </section>
            </>
          )}
          <div className="space-y-2 px-4 py-3">
            <p className="mono text-[13px] text-accent">R ← R + K (S − E)</p>
            <p className="hint">
              Elo ajusta después de cada mano: si ganás contra alguien con más Elo, subís más. Depende del orden en que se jugaron las manos.
            </p>
            <p className="mono text-[13px] text-accent">P(i gana a j) = pᵢ / (pᵢ + pⱼ)</p>
            <p className="hint">
              Bradley-Terry ajusta las fuerzas con todas las manos a la vez, así no importa el orden; está en la misma escala que Elo. La tabla ordena por Bradley-Terry.
              Como las manos no valen todas lo mismo, también se mira cuántos puntos por mano saca cada uno.
            </p>
          </div>
          {guardados.length > 0 && (
            <section className="px-4 py-3" aria-label="Torneos guardados">
              <h3 className="label mb-2">Torneos guardados</h3>
              <ul className="space-y-1">
                {guardados.map((t) => (
                  <li key={t.id}>
                    <button
                      type="button"
                      className="w-full border border-transparent px-2 py-1.5 text-left hover:bg-raised disabled:opacity-60"
                      onClick={() => abrir(t)}
                      disabled={!t.resultado}
                    >
                      <span className="block truncate text-label text-ink">
                        #{t.id} · {t.participantes.map((p) => nombrePolitica(p, rivales)).join(" · ")}
                      </span>
                      <span className="block text-[12px] text-muted">
                        {t.repartos} repartos por cruce · {t.estado}
                        {t.resultado?.ranking[0] && ` · ganó ${nombrePolitica(t.resultado.ranking[0].nombre, rivales)}`}
                      </span>
                    </button>
                  </li>
                ))}
              </ul>
            </section>
          )}
        </div>
      </aside>
    </div>
  );
}
