import { Scale } from "lucide-react";
import { useRef, useState } from "react";
import { CartesianGrid, ComposedChart, Line, ReferenceArea, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { emitirPulso, escenaGlobo } from "../../lib/ascii";
import { entero, num, porcentaje, segundos } from "../../lib/formato";
import { useTintas } from "../../lib/tintas";
import { nombrePolitica, offpolicy, type PuntoOff, type Rival } from "../../lib/truco";
import { BotonCorrer, PanelConfig } from "../comparador/comun";
import { Interruptor, Lectura, Seccion } from "../ui/Controles";
import Segmentado from "../ui/Segmentado";
import { TipGrafico, Vacio } from "../ui/Vista";
import { ControlPolitica } from "./Politicas";

const signo = (v: number | null | undefined, d = 2) => (v === null || v === undefined ? "—" : `${v >= 0 ? "+" : "−"}${num(Math.abs(v), d)}`);

/** Evaluación off-policy: V de π con manos jugadas por b, con importance sampling ordinario y ponderado. */
export default function OffPolicy({ rivales }: { rivales: Rival[] }) {
  const { tinta: T, series } = useTintas();
  const [objetivo, setObjetivo] = useState("heuristico");
  const [comportamiento, setComportamiento] = useState("heuristico~e0.3");
  const [rival, setRival] = useState("heuristico");
  const [episodios, setEpisodios] = useState<"5000" | "20000" | "100000">("20000");
  const [conReferencia, setConReferencia] = useState(true);
  const [curva, setCurva] = useState<PuntoOff[]>([]);
  const [referencia, setReferencia] = useState<{ media: number; margen: number; n: number } | null>(null);
  const [corrida, setCorrida] = useState<{ objetivo: string; comportamiento: string } | null>(null);
  const [duracion, setDuracion] = useState<number | null>(null);
  const [corriendo, setCorriendo] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const control = useRef<AbortController | null>(null);

  const correr = async () => {
    control.current?.abort();
    const c = new AbortController();
    control.current = c;
    setCorriendo(true);
    setError(null);
    setCurva([]);
    setReferencia(null);
    setDuracion(null);
    setCorrida({ objetivo, comportamiento });
    try {
      const pedido = { objetivo, comportamiento, rival, episodios: Number(episodios), referencia: conReferencia ? 20000 : 0, semilla: 21 };
      for await (const ev of offpolicy(pedido, c.signal)) {
        if (ev.type === "referencia") setReferencia(ev.referencia);
        else if (ev.type === "progreso") {
          setCurva((x) => [...x, ev.punto]);
          emitirPulso();
        } else if (ev.type === "fin") setDuracion(ev.segundos);
        else if (ev.type === "error") setError(ev.message);
      }
    } catch (e) {
      if (!c.signal.aborted) setError(e instanceof Error ? e.message : String(e));
    } finally {
      if (control.current === c) setCorriendo(false);
    }
  };

  const ultimo = curva.at(-1);
  const datos = curva.map((p) => ({ n: p.n, ordinario: p.ordinario, ponderado: p.ponderado, comportamiento: p.comportamiento }));
  const eje = { tick: { fill: T.apagada, fontSize: 12, fontFamily: '"IBM Plex Mono", monospace' }, axisLine: false, tickLine: false } as const;

  return (
    <div className="grid min-h-0 flex-1 grid-cols-[17rem_minmax(0,1fr)_20rem] gap-3 max-xl:grid-cols-[16rem_minmax(0,1fr)] max-lg:h-auto max-lg:flex-none max-lg:grid-cols-1">
      <PanelConfig
        titulo="Off-policy"
        meta={ultimo ? `${entero(ultimo.n)} manos` : undefined}
        pie={
          <BotonCorrer
            corriendo={corriendo}
            onCorrer={correr}
            onDetener={() => {
              control.current?.abort();
              setCorriendo(false);
            }}
            texto={`Jugar ${entero(Number(episodios))} manos con b`}
            hecho={ultimo?.n ?? 0}
            total={Number(episodios)}
          />
        }
      >
        <Seccion titulo="π · la que se evalúa" para="off-pi">
          <ControlPolitica id="off-pi" rivales={rivales} valor={objetivo} onCambio={setObjetivo} />
        </Seccion>
        <Seccion titulo="b · la que juega" para="off-b">
          <ControlPolitica id="off-b" rivales={rivales} valor={comportamiento} onCambio={setComportamiento} />
          <p className="hint">Tiene que cubrir a π: toda acción que π pueda elegir, b también. Por eso b suele ser una versión con azar o con temperatura.</p>
        </Seccion>
        <Seccion titulo="Rival" para="off-rival">
          <ControlPolitica id="off-rival" rivales={rivales} valor={rival} onCambio={setRival} sinModificador />
        </Seccion>
        <Seccion titulo="Manos">
          <Segmentado
            etiqueta="Manos jugadas por b"
            valor={episodios}
            onChange={setEpisodios}
            sm
            block
            opciones={[
              { valor: "5000", etiqueta: "5 mil" },
              { valor: "20000", etiqueta: "20 mil" },
              { valor: "100000", etiqueta: "100 mil" },
            ]}
          />
          <Interruptor valor={conReferencia} onChange={setConReferencia}>
            Medir también V(π) jugando π
          </Interruptor>
        </Seccion>
      </PanelConfig>

      <section className="panel enter flex min-h-0 flex-col" style={{ ["--delay" as string]: "120ms" }} aria-label="Estimaciones off-policy">
        <div className="panel-head">
          <h2 className="panel-title">V(π) sin jugar π</h2>
          {corrida && (
            <span className="panel-meta ml-auto">
              π {nombrePolitica(corrida.objetivo, rivales)} · b {nombrePolitica(corrida.comportamiento, rivales)}
              {duracion !== null && ` · ${segundos(duracion)}`}
            </span>
          )}
        </div>
        {error && (
          <p className="border-b border-line px-4 py-2 text-label text-danger" role="alert">
            {error}
          </p>
        )}
        {!ultimo ? (
          <Vacio titulo="Evaluar con la experiencia de otro" escena={escenaGlobo} etiquetaEscena="Un globo de caracteres que gira.">
            b juega las manos; π no juega ninguna. Cada mano se pesa por cuánto más (o menos) probable habría sido con π que con b, y con eso se estima cuánto
            vale π.
          </Vacio>
        ) : (
          <div className="min-h-0 flex-1 overflow-y-auto max-lg:overflow-visible" tabIndex={0} aria-label="Resultados off-policy">
            <div className="grid grid-cols-4 divide-x divide-line border-b border-line max-md:grid-cols-2">
              <Lectura etiqueta="Ordinario" valor={signo(ultimo.ordinario)} unidad="pts" detalle={`± ${num(ultimo.margen_ordinario, 2)}`} tono="accent" />
              <Lectura etiqueta="Ponderado" valor={signo(ultimo.ponderado)} unidad="pts" detalle="sesgo que se va con n" />
              <Lectura
                etiqueta="V(π) jugando π"
                valor={referencia ? signo(referencia.media) : "—"}
                unidad="pts"
                detalle={referencia ? `± ${num(referencia.margen, 2)} · ${entero(referencia.n)} manos` : "sin medir"}
              />
              <Lectura etiqueta="Lo que vale b" valor={signo(ultimo.comportamiento)} unidad="pts" detalle="promedio sin pesar" />
            </div>
            <div className="border-b border-line p-4">
              <div className="hint">Los dos estimadores a medida que b juega manos (eje en escala logarítmica). La franja es V(π) medido jugando π, con su intervalo.</div>
              <div className="mt-2 h-60">
                <ResponsiveContainer width="100%" height="100%">
                  <ComposedChart data={datos} margin={{ top: 8, right: 14, bottom: 0, left: -12 }}>
                    <CartesianGrid stroke={T.pista} strokeDasharray="2 3" vertical={false} />
                    <XAxis dataKey="n" type="number" scale="log" domain={["dataMin", "dataMax"]} allowDataOverflow tickFormatter={(v) => entero(v)} {...eje} />
                    <YAxis tickFormatter={(v) => signo(v, 1)} width={52} {...eje} />
                    {referencia && (
                      <ReferenceArea y1={referencia.media - referencia.margen} y2={referencia.media + referencia.margen} fill={T.senal} fillOpacity={0.12} stroke="none" />
                    )}
                    {referencia && <ReferenceLine y={referencia.media} stroke={T.senal} strokeDasharray="4 4" />}
                    <Tooltip
                      content={
                        <TipGrafico
                          formato={(v) => signo(v, 3)}
                          nombres={{ ordinario: "ordinario", ponderado: "ponderado", comportamiento: "lo que vale b" }}
                          formatoEtiqueta={(v) => `${entero(Number(v))} manos`}
                        />
                      }
                    />
                    <Line dataKey="ordinario" stroke={series[0]} strokeWidth={2} dot={false} isAnimationActive={false} />
                    <Line dataKey="ponderado" stroke={series[1]} strokeWidth={2} dot={false} isAnimationActive={false} connectNulls />
                    <Line dataKey="comportamiento" stroke={T.apagada} strokeWidth={1.25} strokeDasharray="3 3" dot={false} isAnimationActive={false} />
                  </ComposedChart>
                </ResponsiveContainer>
              </div>
              <div className="mt-2 flex flex-wrap gap-4 text-label text-ink-2">
                <span className="flex items-center gap-1.5">
                  <span className="h-0.5 w-4" style={{ background: series[0] }} aria-hidden /> ordinario
                </span>
                <span className="flex items-center gap-1.5">
                  <span className="h-0.5 w-4" style={{ background: series[1] }} aria-hidden /> ponderado
                </span>
                <span className="flex items-center gap-1.5">
                  <span className="w-4 border-t border-dashed" style={{ borderColor: T.apagada }} aria-hidden /> lo que vale b
                </span>
                {referencia && (
                  <span className="flex items-center gap-1.5">
                    <span className="w-4 border-t border-dashed" style={{ borderColor: T.senal }} aria-hidden /> V(π) jugando π
                  </span>
                )}
              </div>
            </div>
            <div className="grid grid-cols-4 divide-x divide-line max-md:grid-cols-2">
              <Lectura etiqueta="Manos con peso" valor={porcentaje(ultimo.con_peso, 1)} detalle="ρ > 0: π también podría haberlas jugado" />
              <Lectura etiqueta="Muestra efectiva" valor={entero(ultimo.muestra_efectiva)} detalle={`de ${entero(ultimo.n)} manos: (Σρ)² / Σρ²`} />
              <Lectura etiqueta="ρ máximo" valor={num(ultimo.rho_max, 1)} detalle="una sola mano puede pesar eso" />
              <Lectura etiqueta="ρ promedio" valor={num(ultimo.rho_medio, 2)} detalle="tiende a 1 si b cubre a π" />
            </div>
          </div>
        )}
      </section>

      <aside className="panel enter flex min-h-0 flex-col max-xl:col-span-2 max-lg:col-span-1" style={{ ["--delay" as string]: "150ms" }} aria-label="Importance sampling">
        <div className="panel-head">
          <h2 className="panel-title">Importance sampling</h2>
          <Scale className="ml-auto h-4 w-4 text-muted" aria-hidden />
        </div>
        <div className="min-h-0 flex-1 space-y-3 overflow-y-auto px-4 py-3" tabIndex={0} aria-label="Explicación">
          <p className="mono text-[13px] leading-relaxed text-accent">ρ = Π π(Aₜ|Sₜ) / b(Aₜ|Sₜ)</p>
          <p className="hint">Se multiplica en cada decisión propia de la mano: cuánto más probable era esa jugada con π que con b.</p>
          <p className="mono text-[13px] leading-relaxed text-accent">ordinario = Σ ρ·G / N</p>
          <p className="hint">Sin sesgo, pero una mano con ρ enorme lo mueve todo: la varianza puede no tener techo.</p>
          <p className="mono text-[13px] leading-relaxed text-accent">ponderado = Σ ρ·G / Σ ρ</p>
          <p className="hint">Promedio pesado: tiene sesgo al principio (con una sola mano da su G tal cual) pero mucha menos varianza. En la práctica es el que se usa.</p>
          <p className="hint">
            Si π es determinista, ρ vale 0 en toda mano donde b se apartó de π aunque sea una vez: solo aprovechan las manos que π también habría jugado. Cuanto más
            se parecen b y π, más manos con peso y más muestra efectiva.
          </p>
        </div>
      </aside>
    </div>
  );
}
