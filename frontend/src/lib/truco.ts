// Cliente del Truco (aprendizaje por refuerzo, entrega T1): la mesa, el historial
// y la predicción por Monte Carlo.

export type Carta = [number, string];
export type Quien = "yo" | "rival";

export type EventoMano =
  | { tipo: "accion"; jugador: Quien; accion: string; texto: string }
  | { tipo: "baza"; numero: number; ganador: Quien | null }
  | {
      tipo: "envido";
      querido: boolean;
      cadena: string[];
      ganador: Quien;
      puntos: number;
      tantos_mios: number | null;
      tantos_rival: number | null;
    }
  | { tipo: "fin_mano"; ganador: Quien; puntos_mios: number; puntos_rival: number; motivo: string };

/** Lo que ve un jugador: sus cartas, la mesa y los cantos. Nunca las cartas del rival (hasta el final). */
export type Observacion = {
  soy_mano: boolean;
  mis_cartas: Carta[];
  mis_tantos: number;
  bazas: { mia: Carta | null; rival: Carta | null }[];
  resultados: (Quien | null)[];
  cartas_rival_en_mano: number;
  turno: Quien | null;
  legales: string[];
  truco_nivel: number;
  truco_quiero: Quien | null;
  pendiente: { tipo: "envido"; canto: Quien; cadena: string[] } | { tipo: "truco"; canto: Quien; nivel: number } | null;
  envido_estado: "abierto" | "cantando" | "cerrado";
  envido: {
    querido: boolean;
    cadena: string[];
    ganador: Quien;
    puntos: number;
    tantos_mios: number | null;
    tantos_rival: number | null;
  } | null;
  puntos_mano: Record<Quien, number>;
  puntos_partido: Record<Quien, number>;
  a_puntos: number;
  terminada: boolean;
  ganador: Quien | null;
  motivo: string | null;
  cartas_rival: Carta[] | null;
  eventos: EventoMano[];
};

export type EstadoPartido = {
  id: number;
  rival: string;
  a_puntos: number;
  numero_mano: number;
  puntos: Record<Quien, number>;
  terminado: boolean;
  ganador: Quien | null;
  mano: Observacion | null;
  aviso: string | null;
};

export type Rival = { id: string; descripcion: string };

export const NOMBRE_POLITICA: Record<string, string> = { heuristico: "Heurístico", aleatorio: "Aleatorio" };

/** Cómo se dice cada acción en la mesa (los botones y la historia). */
export const TEXTO_ACCION: Record<string, string> = {
  envido: "Envido",
  real_envido: "Real envido",
  falta_envido: "Falta envido",
  truco: "Truco",
  retruco: "Quiero retruco",
  vale_cuatro: "Quiero vale cuatro",
  quiero: "Quiero",
  no_quiero: "No quiero",
  mazo: "Irme al mazo",
};

export const PALO_CORTO: Record<string, string> = { espada: "espada", basto: "basto", oro: "oro", copa: "copa" };

export const accionJugar = (c: Carta) => `jugar:${c[0]}:${c[1]}`;
export const nombreCarta = (c: Carta) => `${c[0]} de ${c[1]}`;
export const iguales = (a: Carta | null, b: Carta | null) => !!a && !!b && a[0] === b[0] && a[1] === b[1];

async function json<T>(res: Response): Promise<T> {
  if (!res.ok) {
    let detalle = `HTTP ${res.status}`;
    try {
      const cuerpo = await res.json();
      if (typeof cuerpo.detail === "string") detalle = cuerpo.detail;
    } catch {
      /* sin JSON */
    }
    throw new Error(detalle);
  }
  return res.json();
}

const post = (url: string, body?: unknown) =>
  fetch(url, { method: "POST", headers: { "Content-Type": "application/json" }, body: body === undefined ? undefined : JSON.stringify(body) });

export const listarRivales = () => fetch("/api/truco/rivales").then(json<Rival[]>);
export const empezarPartido = (rival: string, a_puntos: number) =>
  post("/api/truco/partidos", { rival, a_puntos }).then(json<EstadoPartido>);
export const verPartido = (id: number) => fetch(`/api/truco/partidos/${id}`).then(json<EstadoPartido>);
export const accionar = (id: number, accion: string) => post(`/api/truco/partidos/${id}/accion`, { accion }).then(json<EstadoPartido>);
export const repartir = (id: number) => post(`/api/truco/partidos/${id}/repartir`).then(json<EstadoPartido>);

export type PartidoGuardado = {
  id: number;
  rival: string;
  a_puntos: number;
  puntos_yo: number;
  puntos_rival: number;
  estado: "en_juego" | "ganado" | "perdido" | "abandonado";
  creado: string | null;
};
export type Historial = {
  partidos: PartidoGuardado[];
  por_rival: Record<string, { manos: number; puntos_yo: number; puntos_rival: number; ganados: number; perdidos: number }>;
};
export const verHistorial = () => fetch("/api/truco/historial").then(json<Historial>);

// --- Monte Carlo -------------------------------------------------------------------

export type Media = { n: number; media: number | null; margen: number | null };
export type ResumenMC = {
  episodios: number;
  total: Media;
  por_rol: Record<"mano" | "pie", Media>;
  ganadas: number;
  perdidas: number;
  motivos: Record<string, number>;
  tantos: { columnas: string[]; mano: Media[]; pie: Media[] };
  mejor: { columnas: string[]; mano: Media[]; pie: Media[] };
  curva: { n: number; media: number | null; margen: number | null }[];
};
export type EventoMC =
  | { type: "inicio"; episodios: number }
  | { type: "progreso"; resumen: ResumenMC }
  | { type: "fin"; resumen: ResumenMC; segundos: number }
  | { type: "error"; message: string };

export type PedidoMC = { yo: string; rival: string; episodios: number; semilla: number | null };

/** Juega N manos entre dos políticas y va devolviendo la estimación (SSE). */
export async function* montecarlo(pedido: PedidoMC, signal?: AbortSignal): AsyncGenerator<EventoMC> {
  const res = await post("/api/truco/montecarlo", pedido);
  if (!res.ok || !res.body) {
    await json(res);
    return;
  }
  const lector = res.body.getReader();
  const deco = new TextDecoder();
  let buffer = "";
  const cancelar = () => lector.cancel().catch(() => undefined);
  signal?.addEventListener("abort", cancelar);
  try {
    while (true) {
      const { value, done } = await lector.read();
      if (done) break;
      buffer += deco.decode(value, { stream: true });
      let corte: number;
      while ((corte = buffer.indexOf("\n\n")) >= 0) {
        const bloque = buffer.slice(0, corte);
        buffer = buffer.slice(corte + 2);
        const linea = bloque.split("\n").find((l) => l.startsWith("data: "));
        if (linea) yield JSON.parse(linea.slice(6)) as EventoMC;
      }
    }
  } finally {
    signal?.removeEventListener("abort", cancelar);
  }
}
