import { Drama, Play } from "lucide-react";
import { useRef, useState } from "react";
import { Area, CartesianGrid, ComposedChart, Line, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { emitirPulso, escenaOjo } from "../../lib/ascii";
import { entero, num, porcentaje } from "../../lib/formato";
import { useTintas } from "../../lib/tintas";
import { explotar, nombrePolitica, verPerfil, type Perfil, type PuntoExplotar, type Rival } from "../../lib/truco";
import { BarraTexto } from "../ascii/Texto";
import { BotonCorrer, PanelConfig } from "../comparador/comun";
import { Barras } from "../graficos3d";
import { Lectura, Seccion } from "../ui/Controles";
import Segmentado from "../ui/Segmentado";
import { TipGrafico, Vacio } from "../ui/Vista";
import { ControlPolitica } from "./Politicas";

type IdMapa = keyof Perfil["mapas"];
const MAPAS: { id: IdMapa; etiqueta: string; titulo: string }[] = [
  { id: "abrir_envido", etiqueta: "Cantar envido", titulo: "P(cantar envido, real o falta | tus tantos), en la primera oportunidad" },
  { id: "responder_envido", etiqueta: "Contestar envido", titulo: "P(querer o subir | tus tantos), cuando te cantan un envido" },
  { id: "cantar_truco", etiqueta: "Cantar truco", titulo: "P(cantar truco | tu mejor carta), en la primera baza" },
  { id: "responder_truco", etiqueta: "Contestar truco", titulo: "P(querer o subir | tu mejor carta), cuando te cantan truco" },
];

const signo = (v: number | null | undefined, d = 2) => (v === null || v === undefined ? "—" : `${v >= 0 ? "+" : "−"}${num(Math.abs(v), d)}`);

type Medida = { politica: string; punto: PuntoExplotar; curva: PuntoExplotar[] };

export default function Faroles({ rivales }: { rivales: Rival[] }) {
  const { tinta: T, series } = useTintas();
  const [politica, setPolitica] = useState("heuristico");
  const [rival, setRival] = useState("heuristico");
  const [manos, setManos] = useState<"2000" | "5000" | "20000">("5000");
  const [perfil, setPerfil] = useState<{ politica: string; rival: string; datos: Perfil } | null>(null);
  const [mapa, setMapa] = useState<IdMapa>("abrir_envido");
  const [analizando, setAnalizando] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [medidas, setMedidas] = useState<Medida[]>([]);
  const [midiendo, setMidiendo] = useState<{ politica: string; curva: PuntoExplotar[] } | null>(null);
  const [episodiosExp, setEpisodiosExp] = useState<"10000" | "30000" | "100000">("30000");
  const control = useRef<AbortController | null>(null);

  const analizar = async () => {
    setAnalizando(true);
    setError(null);
    try {
      const datos = await verPerfil(politica, rival, Number(manos));
      setPerfil({ politica, rival, datos });
      emitirPulso();
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setAnalizando(false);
    }
  };

  const medir = async () => {
    control.current?.abort();
    const c = new AbortController();
    control.current = c;
    const objetivo = politica;
    setMidiendo({ politica: objetivo, curva: [] });
    setError(null);
    let curva: PuntoExplotar[] = [];
    try {
      for await (const ev of explotar(objetivo, Number(episodiosExp), c.signal)) {
        if (ev.type === "progreso") {
          curva = [...curva, ev.punto];
          setMidiendo({ politica: objetivo, curva });
          emitirPulso();
        } else if (ev.type === "error") setError(ev.message);
        else if (ev.type === "fin" && curva.length) {
          const punto = curva[curva.length - 1];
          setMedidas((m) => [...m.filter((x) => x.politica !== objetivo), { politica: objetivo, punto, curva }].sort((a, b) => b.punto.media - a.punto.media));
        }
      }
    } catch (e) {
      if (!c.signal.aborted) setError(e instanceof Error ? e.message : String(e));
    } finally {
      if (control.current === c) setMidiendo(null);
    }
  };

  const m = perfil?.datos.mapas[mapa];
  const def = MAPAS.find((x) => x.id === mapa)!;
  const eje = { tick: { fill: T.apagada, fontSize: 12, fontFamily: '"IBM Plex Mono", monospace' }, axisLine: false, tickLine: false } as const;
  const curvaViva = (midiendo?.curva ?? []).map((p) => ({ n: p.n, media: p.media, rango: [p.media - p.margen, p.media + p.margen] }));
  const tope = Math.max(0.5, ...medidas.map((x) => x.punto.media + x.punto.margen));

  return (
    <div className="grid min-h-0 flex-1 grid-cols-[17rem_minmax(0,1fr)_21rem] gap-3 max-xl:grid-cols-[16rem_minmax(0,1fr)] max-lg:h-auto max-lg:flex-none max-lg:grid-cols-1">
      <PanelConfig
        titulo="Política"
        meta={nombrePolitica(politica, rivales)}
        pie={
          <button type="button" className="btn btn--primary w-full" onClick={analizar} disabled={analizando}>
            <Play className="fill-current" style={{ width: 12, height: 12 }} aria-hidden />
            {analizando ? "Jugando…" : `Analizar en ${entero(Number(manos))} manos`}
          </button>
        }
      >
        <Seccion titulo="Política que se mira" para="far-pol">
          <ControlPolitica id="far-pol" rivales={rivales} valor={politica} onCambio={setPolitica} />
        </Seccion>
        <Seccion titulo="Contra" para="far-rival">
          <ControlPolitica id="far-rival" rivales={rivales} valor={rival} onCambio={setRival} />
        </Seccion>
        <Seccion titulo="Manos">
          <Segmentado
            etiqueta="Manos para el análisis"
            valor={manos}
            onChange={setManos}
            sm
            block
            opciones={[
              { valor: "2000", etiqueta: "2 mil" },
              { valor: "5000", etiqueta: "5 mil" },
              { valor: "20000", etiqueta: "20 mil" },
            ]}
          />
        </Seccion>
      </PanelConfig>

      <section className="panel enter flex min-h-0 flex-col" style={{ ["--delay" as string]: "120ms" }} aria-label="Cómo canta">
        <div className="panel-head">
          <h2 className="panel-title">Cómo canta</h2>
          {perfil && (
            <span className="panel-meta ml-auto">
              {nombrePolitica(perfil.politica, rivales)} contra {nombrePolitica(perfil.rival, rivales)} · {entero(perfil.datos.manos)} manos
            </span>
          )}
        </div>
        {error && (
          <p className="border-b border-line px-4 py-2 text-label text-danger" role="alert">
            {error}
          </p>
        )}
        {!perfil || !m ? (
          <Vacio titulo="Mirar cómo canta un jugador" escena={escenaOjo} etiquetaEscena="Un ojo tramado que sigue al puntero.">
            Se juegan miles de manos y, en cada decisión, se mira con qué probabilidad canta o quiere según lo que tiene en la mano. Un jugador que nunca canta sin
            cartas es fácil de leer; uno que a veces canta con nada, no tanto.
          </Vacio>
        ) : (
          <div className="min-h-0 flex-1 overflow-y-auto max-lg:overflow-visible" tabIndex={0} aria-label="Mapa de cantos y faroles">
            <div className="grid grid-cols-4 divide-x divide-line border-b border-line max-md:grid-cols-2">
              <Lectura
                etiqueta="Faroles de envido"
                valor={porcentaje(perfil.datos.faroles.envido.de_los_cantos ?? 0, 0)}
                detalle={`de sus envidos · ${porcentaje(perfil.datos.faroles.envido.frecuencia, 1)} de las manos`}
                tono="accent"
                tip="Envido cantado con 23 tantos o menos"
              />
              <Lectura
                etiqueta="Le salen bien"
                valor={perfil.datos.faroles.envido.exito === null ? "—" : porcentaje(perfil.datos.faroles.envido.exito, 0)}
                detalle={`el rival no quiso · ${signo(perfil.datos.faroles.envido.puntos_por_farol)} pts por farol`}
              />
              <Lectura
                etiqueta="Faroles de truco"
                valor={porcentaje(perfil.datos.faroles.truco.de_los_cantos ?? 0, 0)}
                detalle={`de sus trucos · ${porcentaje(perfil.datos.faroles.truco.frecuencia, 1)} de las manos`}
                tip="Truco cantado en la primera baza con una figura o menos como mejor carta"
              />
              <Lectura
                etiqueta="Le salen bien"
                valor={perfil.datos.faroles.truco.exito === null ? "—" : porcentaje(perfil.datos.faroles.truco.exito, 0)}
                detalle={`el rival no quiso · ${signo(perfil.datos.faroles.truco.puntos_por_farol)} pts por farol`}
              />
            </div>
            <div className="space-y-2 p-4">
              <Segmentado etiqueta="Qué decisión mirar" valor={mapa} onChange={setMapa} sm opciones={MAPAS.map((x) => ({ valor: x.id, etiqueta: x.etiqueta }))} />
              <h3 className="panel-title pt-2">{def.titulo}</h3>
              <Barras
                titulo={def.titulo}
                columnas={m.filas}
                series={[
                  { etiqueta: "siendo mano", color: series[0] },
                  { etiqueta: "siendo pie", color: series[1] },
                ]}
                valores={[m.mano.map((c) => (c.n >= 20 ? c.p : null)), m.pie.map((c) => (c.n >= 20 ? c.p : null))]}
                textos={[m.mano, m.pie].map((fila, i) =>
                  fila.map((c, j) => `${m.filas[j]} · ${i === 0 ? "mano" : "pie"} · ${c.p === null ? "sin casos" : porcentaje(c.p, 0)} (${entero(c.n)} decisiones)`),
                )}
                alto={300}
              />
              <p className="hint">
                Alto 1 = siempre; 0 = nunca. Una escalera que sube de golpe es una regla fija: lo que canta delata lo que tiene. Las columnas con menos de 20
                decisiones no se dibujan.
              </p>
            </div>
          </div>
        )}
      </section>

      <aside className="panel enter flex min-h-0 flex-col max-xl:col-span-2 max-lg:col-span-1" style={{ ["--delay" as string]: "150ms" }} aria-label="Explotabilidad">
        <div className="panel-head">
          <h2 className="panel-title">Cuánto se le puede sacar</h2>
          <Drama className="ml-auto h-4 w-4 text-muted" aria-hidden />
        </div>
        <div className="min-h-0 flex-1 divide-y divide-line overflow-y-auto" tabIndex={0} aria-label="Explotabilidad de las políticas">
          <div className="space-y-3 px-4 py-3">
            <p className="hint">
              Un Q-Learning nuevo aprende jugando contra <span className="text-ink">{nombrePolitica(politica, rivales)}</span>, que queda congelada. Lo que le
              termina sacando por mano es una cota de cuánto se la puede explotar: cuanto más previsible, más se le saca.
            </p>
            <Segmentado
              etiqueta="Manos para aprender a explotarla"
              valor={episodiosExp}
              onChange={setEpisodiosExp}
              sm
              block
              opciones={[
                { valor: "10000", etiqueta: "10 mil" },
                { valor: "30000", etiqueta: "30 mil" },
                { valor: "100000", etiqueta: "100 mil" },
              ]}
            />
            <BotonCorrer
              corriendo={!!midiendo}
              onCorrer={medir}
              onDetener={() => {
                control.current?.abort();
                setMidiendo(null);
              }}
              texto="Medir explotabilidad"
              hecho={midiendo?.curva.at(-1)?.n ?? 0}
              total={Number(episodiosExp)}
            />
            {midiendo && curvaViva.length > 0 && (
              <div className="h-32">
                <ResponsiveContainer width="100%" height="100%">
                  <ComposedChart data={curvaViva} margin={{ top: 6, right: 8, bottom: 0, left: -18 }}>
                    <CartesianGrid stroke={T.pista} strokeDasharray="2 3" vertical={false} />
                    <XAxis dataKey="n" type="number" scale="log" domain={["dataMin", "dataMax"]} allowDataOverflow tickFormatter={(v) => entero(v)} {...eje} />
                    <YAxis tickFormatter={(v) => signo(v, 1)} width={46} {...eje} />
                    <Tooltip content={<TipGrafico formato={(v) => signo(v, 2)} nombres={{ media: "le saca" }} formatoEtiqueta={(v) => `${entero(Number(v))} manos`} />} />
                    <Area dataKey="rango" stroke="none" fill={series[0]} fillOpacity={0.16} isAnimationActive={false} activeDot={false} tooltipType="none" />
                    <Line dataKey="media" stroke={series[0]} strokeWidth={2} dot={false} isAnimationActive={false} />
                  </ComposedChart>
                </ResponsiveContainer>
              </div>
            )}
          </div>
          <section className="px-4 py-3" aria-label="Comparación">
            <h3 className="label mb-2">Puntos por mano que le saca quien aprendió a explotarla</h3>
            {medidas.length === 0 ? (
              <p className="hint">Medí varias políticas (por ejemplo, un agente greedy y el mismo con temperatura) para compararlas.</p>
            ) : (
              <ul className="space-y-2">
                {medidas.map((x) => (
                  <li key={x.politica} className="grid grid-cols-[minmax(0,1fr)_auto] items-center gap-x-3 gap-y-0.5 text-label">
                    <span className="truncate text-ink">{nombrePolitica(x.politica, rivales)}</span>
                    <span className="num text-ink-2">
                      {signo(x.punto.media)} <span className="text-muted">± {num(x.punto.margen, 2)}</span>
                    </span>
                    <BarraTexto valor={Math.max(0, x.punto.media) / tope} largo={26} tono="accent" className="col-span-2" />
                  </li>
                ))}
              </ul>
            )}
          </section>
          <div className="space-y-2 px-4 py-3">
            <h3 className="label">Por qué mentir</h3>
            <p className="hint">
              En un MDP siempre hay una política óptima determinista. En el truco el rival también decide y no ve tus cartas: si siempre cantás igual con lo
              mismo, tus cantos le dicen qué tenés. Una política estocástica (temperatura, o algo de azar) esconde información y es más difícil de explotar, aunque
              en cada mano suelta no elija lo que más rinde.
            </p>
          </div>
        </div>
      </aside>
    </div>
  );
}
