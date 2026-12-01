import { Eye, Hand, Play, RotateCcw } from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";
import { emitirPulso, escenaReparto } from "../../lib/ascii";
import { escribiendo } from "../../lib/comandos";
import {
  TEXTO_ACCION,
  accionJugar,
  accionar,
  empezarPartido,
  iguales,
  nombreCarta,
  nombrePolitica,
  repartir,
  verConsejo,
  type Consejo,
  type Carta as TCarta,
  type EstadoPartido,
  type EventoMano,
  type Observacion,
  type Quien,
  type Rival,
} from "../../lib/truco";
import { PanelConfig } from "../comparador/comun";
import { Seccion, Teclas } from "../ui/Controles";
import Segmentado from "../ui/Segmentado";
import { Vacio } from "../ui/Vista";
import { Carta, Dorso, Fosforos, Hueco } from "./Carta";
import { SelectorRival } from "./Politicas";

const NIVEL_TRUCO: Record<number, string> = { 1: "sin truco", 2: "truco", 3: "retruco", 4: "vale cuatro" };
const ORDINAL = ["1ª", "2ª", "3ª"];
const quienTexto = (q: Quien | null) => (q === "yo" ? "vos" : q === "rival" ? "el rival" : "nadie");

/** Una línea de la historia de la mano, en castellano de mesa. */
function textoEvento(e: EventoMano): { quien: string; texto: string; tono: "ink" | "accent" | "muted" } {
  switch (e.tipo) {
    case "accion":
      if (e.accion.startsWith("jugar:")) return { quien: e.jugador === "yo" ? "Vos" : "Rival", texto: `tira el ${e.texto}`, tono: "muted" };
      return { quien: e.jugador === "yo" ? "Vos" : "Rival", texto: `«${e.texto}»`, tono: "ink" };
    case "baza":
      return {
        quien: `${ORDINAL[e.numero - 1]} baza`,
        texto: e.ganador === null ? "parda" : e.ganador === "yo" ? "la ganaste vos" : "la ganó el rival",
        tono: "muted",
      };
    case "envido": {
      if (!e.querido) return { quien: "Envido", texto: `no querido: +${e.puntos} para ${quienTexto(e.ganador)}`, tono: "accent" };
      const mios = e.tantos_mios ?? "son buenas";
      const suyos = e.tantos_rival ?? "son buenas";
      return { quien: "Envido", texto: `vos ${mios} · rival ${suyos} → +${e.puntos} para ${quienTexto(e.ganador)}`, tono: "accent" };
    }
    case "fin_mano":
      return {
        quien: "Mano",
        texto: `${e.ganador === "yo" ? "para vos" : "para el rival"} (${e.motivo}) · vos +${e.puntos_mios}, rival +${e.puntos_rival}`,
        tono: "accent",
      };
  }
}

/** Lo que el rival dijo desde tu última acción (para el globo de la mesa). */
function dichosDelRival(eventos: EventoMano[]): string[] {
  const dichos: string[] = [];
  for (let i = eventos.length - 1; i >= 0; i--) {
    const e = eventos[i];
    if (e.tipo === "accion" && e.jugador === "yo") break;
    if (e.tipo === "accion" && e.jugador === "rival" && !e.accion.startsWith("jugar:")) dichos.unshift(e.texto);
  }
  return dichos;
}

/** Las cartas que le quedaban al rival al terminar la mano (las tiradas ya están en la mesa). */
function restoDelRival(mano: Observacion): TCarta[] {
  if (!mano.cartas_rival) return [];
  const tiradas = mano.bazas.map((b) => b.rival).filter(Boolean) as TCarta[];
  return mano.cartas_rival.filter((c) => !tiradas.some((t) => iguales(t, c)));
}

export default function Mesa({
  activa,
  rivales,
  rival,
  onRival,
  modelos,
}: {
  activa: boolean;
  rivales: Rival[];
  rival: string;
  onRival: (id: string) => void;
  modelos: string[];
}) {
  const [aPuntos, setAPuntos] = useState<"15" | "30">("15");
  const [estado, setEstado] = useState<EstadoPartido | null>(null);
  const [ocupado, setOcupado] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const eventosVistos = useRef(0);

  // Con los ojos de un agente: su Q(s,a) para tu decisión de ahora.
  const [asesor, setAsesor] = useState("");
  const [consejo, setConsejo] = useState<Consejo | null>(null);

  const mano = estado?.mano ?? null;
  const idAsesor = asesor.startsWith("agente:") ? Number(asesor.slice(7)) : null;
  const meToca = !!mano && !mano.terminada && mano.turno === "yo";
  useEffect(() => {
    if (!estado || idAsesor === null || !meToca) {
      setConsejo(null);
      return;
    }
    let vivo = true;
    verConsejo(estado.id, idAsesor)
      .then((c) => vivo && setConsejo(c))
      .catch(() => vivo && setConsejo(null));
    return () => {
      vivo = false;
    };
  }, [estado, idAsesor, meToca]);
  const nuevos = mano ? mano.eventos.length - eventosVistos.current : 0;

  // La placa del fondo late con cada cosa que hace el rival.
  useEffect(() => {
    if (!mano) return;
    const delRival = mano.eventos.slice(eventosVistos.current).filter((e) => e.tipo === "accion" && e.jugador === "rival").length;
    for (let i = 0; i < delRival; i++) setTimeout(emitirPulso, i * 120);
    const t = setTimeout(() => (eventosVistos.current = mano.eventos.length), 0);
    return () => clearTimeout(t);
  }, [mano]);

  const pedir = async (f: () => Promise<EstadoPartido>, reiniciarEventos = false) => {
    setOcupado(true);
    setError(null);
    try {
      const nuevo = await f();
      if (reiniciarEventos) eventosVistos.current = 0;
      setEstado(nuevo);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setOcupado(false);
    }
  };
  const empezar = () => pedir(() => empezarPartido(rival, Number(aPuntos)), true);
  const jugar = (accion: string) => estado && !ocupado && pedir(() => accionar(estado.id, accion));
  const siguiente = () => estado && !ocupado && pedir(() => repartir(estado.id), true);

  const legales = mano?.legales ?? [];
  const cartasJugables = new Set(legales.filter((a) => a.startsWith("jugar:")));
  const cantos = legales.filter((a) => !a.startsWith("jugar:"));

  // Atajos de la mesa: 1–3 tirar, Q quiero, N no quiero, E envido, T truco (o subir), R repartir.
  useEffect(() => {
    if (!activa) return;
    const alTeclear = (e: KeyboardEvent) => {
      if (escribiendo(e) || e.ctrlKey || e.metaKey || e.altKey || ocupado || !estado || !mano) return;
      const k = e.key.toLowerCase();
      let accion: string | null = null;
      if (/^[1-3]$/.test(k)) {
        const c = mano.mis_cartas[Number(k) - 1];
        if (c && cartasJugables.has(accionJugar(c))) accion = accionJugar(c);
      } else if (k === "q" && legales.includes("quiero")) accion = "quiero";
      else if (k === "n" && legales.includes("no_quiero")) accion = "no_quiero";
      else if (k === "e" && legales.includes("envido")) accion = "envido";
      else if (k === "t") accion = ["truco", "retruco", "vale_cuatro"].find((a) => legales.includes(a)) ?? null;
      else if (k === "r" && mano.terminada && !estado.terminado) {
        e.preventDefault();
        siguiente();
        return;
      }
      if (accion) {
        e.preventDefault();
        jugar(accion);
      }
    };
    window.addEventListener("keydown", alTeclear);
    return () => window.removeEventListener("keydown", alTeclear);
  });

  const dichos = mano ? dichosDelRival(mano.eventos) : [];
  const enCurso = !!estado && !estado.terminado;

  return (
    <div className="grid min-h-0 flex-1 grid-cols-[17rem_minmax(0,1fr)_20rem] gap-3 max-xl:grid-cols-[16rem_minmax(0,1fr)] max-lg:h-auto max-lg:flex-none max-lg:grid-cols-1">
      <PanelConfig
        titulo="Partido"
        meta={estado ? `mano ${estado.numero_mano}` : undefined}
        pie={
          <button type="button" className={`btn w-full ${enCurso ? "" : "btn--primary"}`} onClick={empezar} disabled={ocupado}>
            {enCurso ? <RotateCcw aria-hidden /> : <Play className="fill-current" style={{ width: 12, height: 12 }} aria-hidden />}
            {enCurso ? "Empezar otro partido" : estado ? "Jugar la revancha" : "Empezar el partido"}
          </button>
        }
      >
        <Seccion titulo="Rival">
          <SelectorRival rivales={rivales} valor={rival} onCambio={onRival} modelos={modelos} />
        </Seccion>
        <Seccion titulo="A cuántos">
          <Segmentado
            etiqueta="Puntos del partido"
            valor={aPuntos}
            onChange={setAPuntos}
            sm
            block
            opciones={[
              { valor: "15", etiqueta: "15 puntos" },
              { valor: "30", etiqueta: "30 (malas y buenas)" },
            ]}
          />
        </Seccion>
        {estado && (
          <Seccion titulo="Tanteador">
            <div className="space-y-3">
              {(["yo", "rival"] as const).map((q) => (
                <div key={q} className="space-y-1.5">
                  <div className="flex items-baseline justify-between">
                    <span className="label">{q === "yo" ? "Vos" : `Rival · ${nombrePolitica(estado.rival, rivales)}`}</span>
                    <span className="lectura text-[22px] leading-none text-ink">{estado.puntos[q]}</span>
                  </div>
                  <Fosforos puntos={estado.puntos[q]} a_puntos={estado.a_puntos} etiqueta={q === "yo" ? "Vos" : "Rival"} />
                </div>
              ))}
            </div>
          </Seccion>
        )}
      </PanelConfig>

      <section className="panel enter flex min-h-0 flex-col" style={{ ["--delay" as string]: "120ms" }} aria-label="Mesa">
        <div className="panel-head">
          <h2 className="panel-title">Mesa</h2>
          {mano && (
            <span className="panel-meta ml-auto" aria-live="polite">
              {ocupado && estado?.llm ? "el rival está pensando…" : mano.terminada ? "mano terminada" : mano.turno === "yo" ? "te toca" : "juega el rival…"}
            </span>
          )}
        </div>
        {error && (
          <p className="border-b border-line px-4 py-2 text-label text-danger" role="alert">
            {error}
          </p>
        )}
        {estado?.aviso && <p className="border-b border-line px-4 py-2 text-label text-doubt">{estado.aviso}</p>}
        {!estado || !mano ? (
          <Vacio titulo="Una mano de truco" escena={escenaReparto} etiquetaEscena="Se reparten tres cartas para cada lado: las tuyas boca arriba, las del rival boca abajo." altoEscena={200}>
            Elegí un rival y empezá el partido. Jugás con el mouse o con el teclado: 1 a 3 tiran una carta, Q quiero, N no quiero, E envido, T truco.
          </Vacio>
        ) : (
          <Tablero
            mano={mano}
            estado={estado}
            dichos={dichos}
            nuevos={nuevos}
            ocupado={ocupado}
            cartasJugables={cartasJugables}
            cantos={cantos}
            onJugar={jugar}
            onRepartir={siguiente}
            onRevancha={empezar}
            rivales={rivales}
          />
        )}
      </section>

      <Inspector mano={mano} rivales={rivales} asesor={asesor} onAsesor={setAsesor} consejo={consejo} estado={estado} />
    </div>
  );
}

function Tablero({
  mano,
  estado,
  dichos,
  nuevos,
  ocupado,
  cartasJugables,
  cantos,
  onJugar,
  onRepartir,
  onRevancha,
  rivales,
}: {
  rivales: Rival[];
  mano: Observacion;
  estado: EstadoPartido;
  dichos: string[];
  nuevos: number;
  ocupado: boolean;
  cartasJugables: Set<string>;
  cantos: string[];
  onJugar: (a: string) => void;
  onRepartir: () => void;
  onRevancha: () => void;
}) {
  const resto = restoDelRival(mano);
  const pendiente = mano.pendiente && mano.pendiente.canto === "rival" ? mano.pendiente : null;
  const bazas = [0, 1, 2].map((i) => mano.bazas[i] ?? { mia: null, rival: null });
  const finMano = [...mano.eventos].reverse().find((e) => e.tipo === "fin_mano") as Extract<EventoMano, { tipo: "fin_mano" }> | undefined;

  return (
    <div className="carril-suave flex min-h-0 flex-1 flex-col gap-4 overflow-y-auto p-4 max-lg:overflow-visible" tabIndex={0} aria-label="Cartas en la mesa">
      {/* Rival */}
      <div className="flex flex-wrap items-center gap-3">
        <div className="flex gap-2">
          {mano.terminada ? resto.map((c) => <Carta key={`${c[0]}${c[1]}`} carta={c} tam="sm" nueva />) : Array.from({ length: mano.cartas_rival_en_mano }, (_, i) => <Dorso key={i} tam="sm" />)}
        </div>
        <div className="min-w-0">
          <div className="label">
            Rival · {nombrePolitica(estado.rival, rivales)} · {mano.soy_mano ? "pie" : "mano"}
          </div>
          {dichos.length > 0 && !mano.terminada ? (
            <p className="display rise-in text-[28px] leading-tight text-accent" key={dichos.join("|") + nuevos} aria-live="polite">
              «{dichos.join("… ")}»
            </p>
          ) : (
            <p className="hint">{mano.terminada ? "Así quedaron sus cartas." : "Sus cartas no se ven: el agente tampoco las ve."}</p>
          )}
          {estado.razones_rival.length > 0 && (
            <p className="prosa mt-1 max-w-[60ch] text-small text-ink-2" key={estado.razones_rival.length}>
              <span className="text-muted">{estado.razones_rival.at(-1)!.texto}: </span>
              {estado.razones_rival.at(-1)!.razon}
            </p>
          )}
        </div>
      </div>

      {/* Las tres bazas */}
      <div className="grid grid-cols-3 gap-3 max-sm:gap-1.5">
        {bazas.map((b, i) => {
          const r = mano.resultados[i];
          const jugada = i < mano.resultados.length;
          return (
            <div key={i} className="flex flex-col items-center gap-2 border border-line px-1 py-2.5">
              <span className="label">
                {ORDINAL[i]} {jugada ? `· ${r === null ? "parda" : r === "yo" ? "vos" : "rival"}` : ""}
              </span>
              {b.rival ? <Carta carta={b.rival} tam="sm" ganadora={jugada && r === "rival"} nueva /> : <Hueco tam="sm" />}
              {b.mia ? <Carta carta={b.mia} tam="sm" ganadora={jugada && r === "yo"} /> : <Hueco tam="sm" />}
            </div>
          );
        })}
      </div>

      {/* Lo que hay que decidir */}
      {mano.terminada ? (
        <div className="rise-in flex flex-wrap items-center gap-3 border border-line-2 bg-raised px-4 py-3">
          <div className="min-w-0 flex-1">
            <p className={`display text-[26px] leading-tight ${mano.ganador === "yo" ? "text-accent" : "text-ink"}`}>
              {estado.terminado
                ? estado.ganador === "yo"
                  ? `¡Ganaste el partido ${estado.puntos.yo} a ${estado.puntos.rival}!`
                  : `Perdiste el partido ${estado.puntos.yo} a ${estado.puntos.rival}`
                : mano.ganador === "yo"
                  ? `Mano para vos: +${mano.puntos_mano.yo}`
                  : `Mano para el rival: +${mano.puntos_mano.rival}`}
            </p>
            <p className="hint">
              {finMano?.motivo ?? mano.motivo} · retorno de este episodio: G = {mano.puntos_mano.yo - mano.puntos_mano.rival >= 0 ? "+" : ""}
              {mano.puntos_mano.yo - mano.puntos_mano.rival}
            </p>
          </div>
          {estado.terminado ? (
            <button type="button" className="btn btn--primary" onClick={onRevancha} disabled={ocupado}>
              <RotateCcw aria-hidden /> Revancha
            </button>
          ) : (
            <button type="button" className="btn btn--primary" onClick={onRepartir} disabled={ocupado}>
              <Hand aria-hidden /> Repartir <span className="solo-teclado opacity-70"><Teclas teclas={["R"]} /></span>
            </button>
          )}
        </div>
      ) : (
        <div className="space-y-2.5">
          {pendiente && (
            <p className="text-small text-ink">
              El rival cantó{" "}
              <span className="text-accent">
                {pendiente.tipo === "truco" ? NIVEL_TRUCO[pendiente.nivel] : pendiente.cadena.map((c) => TEXTO_ACCION[c].toLowerCase()).join(" + ")}
              </span>
              : ¿qué contestás?
            </p>
          )}
          <div className="flex flex-wrap gap-2" role="group" aria-label="Cantos y respuestas">
            {cantos.map((a) => (
              <button
                key={a}
                type="button"
                disabled={ocupado || mano.turno !== "yo"}
                onClick={() => onJugar(a)}
                className={`btn btn--sm ${a === "mazo" ? "btn--quiet" : ""}`}
              >
                {TEXTO_ACCION[a] ?? a}
                {a === "quiero" && <span className="solo-teclado opacity-70"><Teclas teclas={["Q"]} /></span>}
                {a === "no_quiero" && <span className="solo-teclado opacity-70"><Teclas teclas={["N"]} /></span>}
              </button>
            ))}
          </div>
        </div>
      )}

      {/* Tus cartas */}
      <div className="mt-auto flex flex-wrap items-end gap-3">
        <div className="flex gap-2.5">
          {mano.mis_cartas.map((c, i) => {
            const accion = accionJugar(c);
            const puede = cartasJugables.has(accion) && !ocupado;
            return <Carta key={accion} carta={c} onJugar={puede ? () => onJugar(accion) : undefined} tecla={String(i + 1)} />;
          })}
        </div>
        <div className="min-w-0 pb-1">
          <div className="label">Vos · {mano.soy_mano ? "mano" : "pie"}</div>
          <div className="text-small text-ink">
            {mano.mis_tantos} de envido
            {mano.mis_cartas.length > 0 && !mano.terminada && cartasJugables.size > 0 && <span className="text-muted"> · tocá una carta para tirarla</span>}
          </div>
        </div>
      </div>
    </div>
  );
}

/** Columna derecha: la observación del agente y la historia de la mano. */
function Inspector({
  mano,
  rivales,
  asesor,
  onAsesor,
  consejo,
  estado,
}: {
  estado: EstadoPartido | null;
  mano: Observacion | null;
  rivales: Rival[];
  asesor: string;
  onAsesor: (id: string) => void;
  consejo: Consejo | null;
}) {
  const agentes = rivales.filter((r) => r.agente);
  const lineas = useMemo(() => {
    if (!mano) return [];
    const l: [string, string][] = [];
    l.push(["mis cartas", mano.mis_cartas.length ? mano.mis_cartas.map(nombreCarta).join(" · ") : "ninguna"]);
    l.push(["mis tantos", String(mano.mis_tantos)]);
    l.push(["soy", mano.soy_mano ? "mano (empato a mi favor)" : "pie"]);
    mano.bazas.forEach((b, i) => {
      if (!b.mia && !b.rival) return;
      const r = mano.resultados[i];
      const res = i < mano.resultados.length ? (r === null ? " → parda" : r === "yo" ? " → gané" : " → perdí") : "";
      l.push([`${ORDINAL[i]} baza`, `yo ${b.mia ? nombreCarta(b.mia) : "—"} · rival ${b.rival ? nombreCarta(b.rival) : "—"}${res}`]);
    });
    l.push([
      "truco",
      `${NIVEL_TRUCO[mano.truco_nivel]}${mano.truco_nivel > 1 ? ` (vale ${mano.truco_nivel})` : ""}${mano.truco_quiero ? ` · puede subir ${quienTexto(mano.truco_quiero)}` : ""}`,
    ]);
    l.push([
      "envido",
      mano.envido
        ? `${mano.envido.querido ? "querido" : "no querido"} · ganó ${quienTexto(mano.envido.ganador)}${mano.envido.tantos_rival !== null ? ` · el rival tenía ${mano.envido.tantos_rival}` : ""}`
        : mano.envido_estado === "abierto"
          ? "todavía se puede cantar"
          : mano.envido_estado === "cantando"
            ? "cantado, falta contestar"
            : "ya no se canta",
    ]);
    l.push(["tanteador", `${mano.puntos_partido.yo + mano.puntos_mano.yo} a ${mano.puntos_partido.rival + mano.puntos_mano.rival}, a ${mano.a_puntos}`]);
    l.push(["acciones posibles", String(mano.legales.length)]);
    l.push(["cartas del rival", mano.cartas_rival ? mano.cartas_rival.map(nombreCarta).join(" · ") : `? ? ? (no las ve)`]);
    return l;
  }, [mano]);

  return (
    <aside className="panel enter flex min-h-0 flex-col max-xl:col-span-2 max-lg:col-span-1" style={{ ["--delay" as string]: "150ms" }} aria-label="Lo que ve el agente">
      <div className="panel-head">
        <h2 className="panel-title">Lo que ve el agente</h2>
        <Eye className="ml-auto h-4 w-4 text-muted" aria-hidden />
      </div>
      <div className="min-h-0 flex-1 divide-y divide-line overflow-y-auto" tabIndex={0} aria-label="Observación e historia de la mano">
        {!mano ? (
          <p className="hint px-4 py-4">
            Acá aparece la <span className="text-ink">observación</span>: todo lo que sabe un jugador en este momento. No es el estado completo: le faltan las
            cartas del rival. Por eso, en el truco, lo que se ve no alcanza para cumplir la propiedad de Markov.
          </p>
        ) : (
          <>
            <dl className="space-y-1.5 px-4 py-3">
              {lineas.map(([k, v]) => (
                <div key={k} className="grid grid-cols-[7.5rem_minmax(0,1fr)] gap-2 text-label">
                  <dt className="text-muted">{k}</dt>
                  <dd className={`m-0 ${k === "cartas del rival" && !mano.cartas_rival ? "text-doubt" : "text-ink"}`}>{v}</dd>
                </div>
              ))}
            </dl>
            <p className="hint px-4 py-3">
              {mano.terminada
                ? "Al terminar se ven las cartas del rival: recién ahí se conoce el estado completo del episodio."
                : "Esto es una observación, no el estado: el estado completo incluye las tres cartas del rival."}
            </p>
            {agentes.length > 0 && (
              <section className="space-y-2 px-4 py-3" aria-label="Con los ojos de un agente">
                <label htmlFor="asesor" className="label block">
                  Con los ojos de un agente
                </label>
                <select id="asesor" className="field field--mono w-full" value={asesor} onChange={(e) => onAsesor(e.target.value)}>
                  <option value="">Ninguno</option>
                  {agentes.map((r) => (
                    <option key={r.id} value={r.id}>
                      {r.nombre}
                    </option>
                  ))}
                </select>
                {asesor && <PanelConsejo consejo={consejo} terminada={mano.terminada} />}
              </section>
            )}
            {estado?.llm && (
              <section className="space-y-2 px-4 py-3" aria-label="Lo que dijo el LLM">
                <h3 className="label">Lo que dijo el LLM en esta mano</h3>
                {estado.razones_rival.length === 0 ? (
                  <p className="hint">Todavía no decidió nada en esta mano.</p>
                ) : (
                  <ol className="space-y-1.5">
                    {estado.razones_rival.map((r, i) => (
                      <li key={i} className="text-label">
                        <span className="text-accent">{r.texto}</span> <span className="prosa text-ink-2">— {r.razon}</span>
                      </li>
                    ))}
                  </ol>
                )}
                <p className="hint">
                  {estado.llm.decisiones} decisiones en el partido
                  {estado.llm.segundos_por_decision !== null && ` · ${estado.llm.segundos_por_decision.toFixed(1).replace(".", ",")} s cada una`}
                  {estado.llm.respaldos > 0 && ` · ${estado.llm.respaldos} jugó el heurístico porque el modelo no respondió`}
                </p>
              </section>
            )}
            <section className="px-4 py-3" aria-label="Historia de la mano">
              <h3 className="label mb-2">Historia de la mano</h3>
              <ol className="space-y-1.5">
                {mano.eventos.map((e, i) => {
                  const t = textoEvento(e);
                  return (
                    <li key={i} className="grid grid-cols-[4.5rem_minmax(0,1fr)] gap-2 text-label">
                      <span className="text-muted">{t.quien}</span>
                      <span className={t.tono === "accent" ? "text-accent" : t.tono === "ink" ? "text-ink" : "text-ink-2"}>{t.texto}</span>
                    </li>
                  );
                })}
                {mano.eventos.length === 0 && <li className="hint">Todavía no pasó nada.</li>}
              </ol>
            </section>
          </>
        )}
      </div>
    </aside>
  );
}

/** Q(s,a) de cada acción posible según un agente, y cómo resume él la situación. */
function PanelConsejo({ consejo, terminada }: { consejo: Consejo | null; terminada: boolean }) {
  if (terminada) return <p className="hint">La mano terminó: no hay nada que decidir.</p>;
  if (!consejo || !consejo.estado) return <p className="hint">Cuando te toque decidir, acá aparece lo que haría.</p>;
  const valores = consejo.opciones.map((o) => o.q).filter((q): q is number => q !== null);
  const tope = Math.max(0.5, ...valores.map(Math.abs));
  return (
    <div className="space-y-2.5">
      <dl className="space-y-1">
        {consejo.descripcion.map(([k, v]) => (
          <div key={k} className="grid grid-cols-[6.5rem_minmax(0,1fr)] gap-2 text-label">
            <dt className="text-muted">{k}</dt>
            <dd className="m-0 text-ink-2">{v}</dd>
          </div>
        ))}
      </dl>
      {!consejo.conocido && <p className="hint text-doubt">Nunca vio esta situación: no tiene valores para ninguna acción.</p>}
      <ul className="space-y-1.5" aria-label="Q(s,a) de cada acción">
        {consejo.opciones.map((o) => {
          const elegida = o.accion === consejo.elige;
          const texto = o.accion.startsWith("jugar:") ? `${o.abstracta}: ${o.accion.split(":").slice(1).join(" de ")}` : (TEXTO_ACCION[o.accion] ?? o.accion);
          return (
            <li key={o.accion} className="grid grid-cols-[minmax(0,1fr)_4.5rem] items-center gap-x-2 gap-y-0.5 text-label">
              <span className={`truncate ${elegida ? "text-accent" : "text-ink"}`}>
                {texto}
                {elegida && " ←"}
              </span>
              <span className="num text-right text-ink-2">{o.q === null ? "sin ver" : `${o.q >= 0 ? "+" : "−"}${Math.abs(o.q).toFixed(2).replace(".", ",")}`}</span>
              <span className="col-span-2 flex h-1.5 items-center" aria-hidden>
                {o.q !== null && (
                  <span
                    className={`h-full ${o.q >= 0 ? "bg-accent" : "bg-[var(--danger)]"}`}
                    style={{ width: `${(Math.abs(o.q) / tope) * 100}%`, opacity: elegida ? 1 : 0.55 }}
                  />
                )}
              </span>
              {o.n !== null && <span className="col-span-2 text-[12px] text-muted">visto {o.n} veces</span>}
            </li>
          );
        })}
      </ul>
      <p className="hint">
        {consejo.red?.objetivo === "partido"
          ? "Q(s,a) ≈ 2 · P(ganar el partido) − 1 si elige esa acción y después juega como aprendió: +1 es ganarlo seguro, −1 perderlo."
          : consejo.red
            ? "Q(s,a): cuántos puntos espera sacar de acá al final de la mano si elige esa acción y después juega como aprendió. La red tiene una opinión aunque nunca haya visto esta situación."
            : "Q(s,a): cuántos puntos espera sacar de acá al final de la mano si elige esa acción y después juega como aprendió."}
      </p>
    </div>
  );
}
