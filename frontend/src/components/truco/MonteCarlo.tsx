import { Sigma } from "lucide-react";
import { useRef, useState } from "react";
import { Area, CartesianGrid, ComposedChart, Line, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { emitirPulso, escenaMuestras } from "../../lib/ascii";
import { entero, num, porcentaje, segundos } from "../../lib/formato";
import { useTintas } from "../../lib/tintas";
import { NOMBRE_POLITICA, montecarlo, type Media, type ResumenMC } from "../../lib/truco";
import { BarraTexto } from "../ascii/Texto";
import { BotonCorrer, PanelConfig } from "../comparador/comun";
import { Barras } from "../graficos3d";
import { Lectura, Seccion } from "../ui/Controles";
import Segmentado from "../ui/Segmentado";
import { TipGrafico, Vacio } from "../ui/Vista";

const MINIMO = 30; // menos manos que esto en una columna: no se dibuja (la media sería puro ruido)
const signo = (v: number | null | undefined, d = 2) => (v === null || v === undefined ? "—" : `${v >= 0 ? "+" : "−"}${num(Math.abs(v), d)}`);

function textoMedia(m: Media) {
  if (m.media === null) return "sin manos";
  return `V = ${signo(m.media)}${m.margen !== null ? ` ± ${num(m.margen, 2)}` : ""} · n = ${entero(m.n)}`;
}

/** Barras 3D de V(s) para una agrupación del estado inicial (tantos o mejor carta), mano y pie. */
function BarrasValor({ titulo, grupo, series }: { titulo: string; grupo: ResumenMC["tantos"]; series: string[] }) {
  const filas = [grupo.mano, grupo.pie];
  const medias = filas.flat().filter((m) => m.n >= MINIMO && m.media !== null).map((m) => m.media as number);
  const min = Math.min(...medias, 0);
  const max = Math.max(...medias, 0);
  const rango = max - min || 1;
  return (
    <>
      <h3 className="panel-title px-1 pb-1 pt-1">{titulo}</h3>
      <Barras
      titulo={titulo}
      columnas={grupo.columnas}
      series={[
        { etiqueta: "siendo mano", color: series[0] },
        { etiqueta: "siendo pie", color: series[1] },
      ]}
      valores={filas.map((fila) => fila.map((m) => (m.n >= MINIMO && m.media !== null ? (m.media - min) / rango : null)))}
      textos={filas.map((fila, i) => fila.map((m, j) => `${grupo.columnas[j]} · ${i === 0 ? "mano" : "pie"} · ${textoMedia(m)}`))}
      alto={300}
      />
    </>
  );
}

export default function MonteCarlo() {
  const { tinta: T, series } = useTintas();
  const [yo, setYo] = useState("heuristico");
  const [rival, setRival] = useState("heuristico");
  const [episodios, setEpisodios] = useState<"1000" | "10000" | "50000" | "200000">("50000");
  const [semilla, setSemilla] = useState("42");
  const [resumen, setResumen] = useState<ResumenMC | null>(null);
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
    setDuracion(null);
    try {
      const s = semilla.trim() === "" ? null : Number(semilla);
      for await (const ev of montecarlo({ yo, rival, episodios: Number(episodios), semilla: Number.isFinite(s) ? s : null }, c.signal)) {
        if (ev.type === "progreso" || ev.type === "fin") {
          setResumen(ev.resumen);
          emitirPulso();
        }
        if (ev.type === "fin") setDuracion(ev.segundos);
        if (ev.type === "error") setError(ev.message);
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
  };

  const curva = (resumen?.curva ?? [])
    .filter((p) => p.media !== null)
    .map((p) => ({ n: p.n, media: p.media, rango: p.margen !== null && p.media !== null ? [p.media - p.margen, p.media + p.margen] : null }));
  const total = resumen?.total;
  const motivos = Object.entries(resumen?.motivos ?? {}).sort((a, b) => b[1] - a[1]);
  const eje = { tick: { fill: T.apagada, fontSize: 12, fontFamily: '"IBM Plex Mono", monospace' }, axisLine: false, tickLine: false } as const;

  return (
    <div className="grid min-h-0 flex-1 grid-cols-[17rem_minmax(0,1fr)_20rem] gap-3 max-xl:grid-cols-[16rem_minmax(0,1fr)] max-lg:h-auto max-lg:flex-none max-lg:grid-cols-1">
      <PanelConfig
        titulo="Simulación"
        meta={resumen ? `${entero(resumen.episodios)} manos` : undefined}
        pie={
          <BotonCorrer
            corriendo={corriendo}
            onCorrer={correr}
            onDetener={detener}
            texto={`Jugar ${entero(Number(episodios))} manos`}
            hecho={resumen?.episodios ?? 0}
            total={Number(episodios)}
          />
        }
      >
        <Seccion titulo="Tu política (π)">
          <Segmentado etiqueta="Tu política" valor={yo} onChange={setYo} sm block opciones={["heuristico", "aleatorio"].map((p) => ({ valor: p, etiqueta: NOMBRE_POLITICA[p] }))} />
        </Seccion>
        <Seccion titulo="Rival">
          <Segmentado etiqueta="Política del rival" valor={rival} onChange={setRival} sm block opciones={["heuristico", "aleatorio"].map((p) => ({ valor: p, etiqueta: NOMBRE_POLITICA[p] }))} />
          <p className="hint">El rival es parte del entorno: V cambia si cambia él.</p>
        </Seccion>
        <Seccion titulo="Episodios">
          <Segmentado
            etiqueta="Cantidad de manos"
            valor={episodios}
            onChange={setEpisodios}
            sm
            block
            opciones={[
              { valor: "1000", etiqueta: "1 mil" },
              { valor: "10000", etiqueta: "10 mil" },
              { valor: "50000", etiqueta: "50 mil" },
              { valor: "200000", etiqueta: "200 mil" },
            ]}
          />
        </Seccion>
        <Seccion titulo="Semilla" para="mc-semilla">
          <input id="mc-semilla" className="field field--mono w-full" inputMode="numeric" value={semilla} onChange={(e) => setSemilla(e.target.value.replace(/[^0-9]/g, ""))} placeholder="al azar" />
          <p className="hint">Con la misma semilla salen las mismas manos. Vacía: cada corrida distinta.</p>
        </Seccion>
      </PanelConfig>

      <section className="panel enter flex min-h-0 flex-col" style={{ ["--delay" as string]: "120ms" }} aria-label="Estimación">
        <div className="panel-head">
          <h2 className="panel-title">V(s) por Monte Carlo</h2>
          {resumen && (
            <span className="panel-meta ml-auto">
              {NOMBRE_POLITICA[yo]} contra {NOMBRE_POLITICA[rival].toLowerCase()}
              {duracion !== null && ` · ${segundos(duracion)}`}
            </span>
          )}
        </div>
        {error && (
          <p className="border-b border-line px-4 py-2 text-label text-danger" role="alert">
            {error}
          </p>
        )}
        {!resumen || !total ? (
          <Vacio titulo="Promediar para estimar" escena={escenaMuestras} etiquetaEscena="Columnas de números que se asientan en un mismo valor: la media de muchas muestras.">
            Se juegan miles de manos entre dos políticas fijas y se promedia el retorno de cada una. Con más manos, el promedio se acerca al valor real.
          </Vacio>
        ) : (
          <div className="min-h-0 flex-1 overflow-y-auto max-lg:overflow-visible" tabIndex={0} aria-label="Resultados de la simulación">
            <div className="grid grid-cols-4 divide-x divide-line border-b border-line max-md:grid-cols-2">
              <Lectura
                etiqueta="V(s₀) de una mano"
                valor={signo(total.media)}
                unidad="pts"
                tono="accent"
                detalle={total.margen !== null ? `± ${num(total.margen, 3)} (IC 95 %)` : undefined}
                tip="Retorno esperado de una mano antes de ver las cartas"
              />
              <Lectura etiqueta="Siendo mano" valor={signo(resumen.por_rol.mano.media)} unidad="pts" detalle={`n = ${entero(resumen.por_rol.mano.n)}`} />
              <Lectura etiqueta="Siendo pie" valor={signo(resumen.por_rol.pie.media)} unidad="pts" detalle={`n = ${entero(resumen.por_rol.pie.n)}`} />
              <Lectura
                etiqueta="Manos ganadas"
                valor={porcentaje(resumen.ganadas / Math.max(1, resumen.episodios), 1)}
                detalle={`perdidas ${porcentaje(resumen.perdidas / Math.max(1, resumen.episodios), 1)}`}
              />
            </div>

            <div className="border-b border-line p-4">
              <div className="panel-title">Convergencia</div>
              <div className="hint">La estimación de V(s₀) y su intervalo, a medida que se juegan manos (eje en escala logarítmica).</div>
              <div className="mt-2 h-48">
                <ResponsiveContainer width="100%" height="100%">
                  <ComposedChart data={curva} margin={{ top: 8, right: 14, bottom: 0, left: -12 }}>
                    <CartesianGrid stroke={T.pista} strokeDasharray="2 3" vertical={false} />
                    <XAxis dataKey="n" type="number" scale="log" domain={["dataMin", "dataMax"]} allowDataOverflow tickFormatter={(v) => entero(v)} {...eje} />
                    <YAxis tickFormatter={(v) => signo(v, 1)} width={52} {...eje} />
                    <ReferenceLine y={0} stroke={T.apagada} strokeDasharray="4 4" />
                    <Tooltip
                      content={
                        <TipGrafico
                          formato={(v) => signo(v, 3)}
                          nombres={{ media: "V(s₀)" }}
                          formatoEtiqueta={(v) => `${entero(Number(v))} manos`}
                        />
                      }
                    />
                    <Area dataKey="rango" stroke="none" fill={T.senal} fillOpacity={0.16} isAnimationActive={false} activeDot={false} />
                    <Line dataKey="media" stroke={T.tinta} strokeWidth={2} dot={false} isAnimationActive={false} />
                  </ComposedChart>
                </ResponsiveContainer>
              </div>
            </div>

            <div className="grid grid-cols-2 gap-0 divide-x divide-line max-2xl:grid-cols-1 max-2xl:divide-x-0 max-2xl:divide-y">
              <div className="p-3">
                <BarrasValor titulo="V según tus tantos de envido" grupo={resumen.tantos} series={series} />
              </div>
              <div className="p-3">
                <BarrasValor titulo="V según tu mejor carta para el truco" grupo={resumen.mejor} series={series} />
              </div>
            </div>
            <p className="hint border-t border-line px-4 py-3">
              Más alta, más puntos espera ganar esa mano. Las columnas con menos de {MINIMO} manos no se dibujan. Pasá el mouse para ver cada valor con su intervalo.
            </p>
          </div>
        )}
      </section>

      <aside className="panel enter flex min-h-0 flex-col max-xl:col-span-2 max-lg:col-span-1" style={{ ["--delay" as string]: "150ms" }} aria-label="Qué se está estimando">
        <div className="panel-head">
          <h2 className="panel-title">Qué se estima</h2>
          <Sigma className="ml-auto h-4 w-4 text-muted" aria-hidden />
        </div>
        <div className="min-h-0 flex-1 divide-y divide-line overflow-y-auto" tabIndex={0} aria-label="Explicación">
          <div className="space-y-3 px-4 py-3">
            <p className="mono text-small text-accent">V_π(s) ≈ (1/N) · Σ G</p>
            <p className="hint">
              Cada mano es un <span className="text-ink">episodio</span> y su <span className="text-ink">retorno</span> es G = tus puntos − los del rival (γ = 1). V
              es el retorno esperado si empezás en ese estado y jugás con π. Monte Carlo lo estima promediando, sin conocer las probabilidades del entorno.
            </p>
            <p className="hint">
              El intervalo se achica como 1/√n: para que mida la mitad hacen falta cuatro veces más manos.
            </p>
            <p className="hint">
              El estado inicial se agrupa por tus tantos y tu mejor carta. Cada mano pasa una sola vez por su estado inicial: primera visita y todas las visitas dan lo
              mismo.
            </p>
          </div>
          {motivos.length > 0 && resumen && (
            <section className="px-4 py-3" aria-label="Cómo terminan las manos">
              <h3 className="label mb-2">Cómo terminan las manos</h3>
              <ul className="space-y-1.5">
                {motivos.map(([m, n]) => (
                  <li key={m} className="grid grid-cols-[minmax(0,1fr)_auto] items-center gap-x-3 gap-y-0.5 text-label">
                    <span className="truncate text-ink-2">{m}</span>
                    <span className="num text-muted">{porcentaje(n / resumen.episodios, 0)}</span>
                    <BarraTexto valor={n / resumen.episodios} largo={22} tono="muted" className="col-span-2" />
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
