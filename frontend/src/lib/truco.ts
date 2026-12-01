// Cliente del Truco (aprendizaje por refuerzo): la mesa, el historial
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
  /** Lo que dijo el LLM en esta mano, si el rival es un LLM. */
  razones_rival: RazonLLM[];
  llm: EstadisticasLLM | null;
};

export type RazonLLM = { accion: string; texto: string; razon: string };
export type EstadisticasLLM = {
  modelo: string;
  pensar: boolean;
  decisiones: number;
  segundos_por_decision: number | null;
  tokens: number;
  respaldos: number;
  razones: RazonLLM[];
};

/** "llm:qwen3:8b" o "llm:qwen3:8b~p" (que razone antes de contestar). */
export const esLLM = (spec: string) => spec.startsWith("llm:");
export const armarLLM = (modelo: string, pensar: boolean) => `llm:${modelo}${pensar ? "~p" : ""}`;
export function partirLLM(spec: string): { modelo: string; pensar: boolean } {
  const resto = spec.slice(4);
  return resto.endsWith("~p") ? { modelo: resto.slice(0, -2), pensar: true } : { modelo: resto, pensar: false };
}

export type Evaluacion = { media: number; margen: number; ganadas: number; n: number };

/** Un agente guardado: una foto de la tabla Q (o una red) en un momento del entrenamiento. */
export type Agente = {
  id: number;
  politica: string;
  nombre: string;
  entrenamiento_id: number;
  algoritmo: Algoritmo;
  rival: string;
  episodios: number;
  estados: number;
  pares: number;
  evaluacion: { heuristico: Evaluacion; aleatorio: Evaluacion; partidos?: EvalPartidos };
  tipo?: "tabla" | "red";
  parametros?: number | null;
  config?: ConfigRed | null;
};

/** Una política para la mesa o para Monte Carlo: fija ("heuristico") o un agente ("agente:7"). */
export type Rival = { id: string; nombre: string; descripcion: string; agente: Agente | null };

export const NOMBRE_POLITICA: Record<string, string> = { heuristico: "Heurístico", aleatorio: "Aleatorio" };

/**
 * Una política con su modificador: "agente:7~t0.5" (softmax de temperatura τ sobre Q)
 * o "heuristico~e0.2" (con probabilidad ε elige al azar). Sin modificador, tal cual.
 */
export type Modificador = { modo: "t" | "e"; valor: number } | null;

export function partirPolitica(spec: string): { base: string; mod: Modificador } {
  const [base, resto] = spec.split("~");
  if (!resto) return { base, mod: null };
  return { base, mod: { modo: resto[0] as "t" | "e", valor: Number(resto.slice(1)) } };
}

export const armarPolitica = (base: string, mod: Modificador) => (mod ? `${base}~${mod.modo}${Number(mod.valor.toFixed(2))}` : base);

const decimal = (v: number) => String(Number(v.toFixed(2))).replace(".", ",");

/** Nombre de una política aunque todavía no se haya cargado la lista. */
export function nombrePolitica(spec: string, rivales: Rival[] = []) {
  if (esLLM(spec)) {
    const { modelo, pensar } = partirLLM(spec);
    return `LLM ${modelo}${pensar ? " · razonando" : ""}`;
  }
  const { base, mod } = partirPolitica(spec);
  const nombre =
    rivales.find((r) => r.id === base)?.nombre ?? NOMBRE_POLITICA[base] ?? (base.startsWith("agente:") ? `Agente ${base.slice(7)}` : base);
  if (!mod) return nombre;
  return `${nombre} · ${mod.modo === "t" ? "τ" : "ε"} ${decimal(mod.valor)}`;
}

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
export type OpcionConsejo = { accion: string; abstracta: string; q: number | null; n: number | null };
export type Consejo = {
  estado: string | null;
  descripcion: [string, string][];
  opciones: OpcionConsejo[];
  elige: string | null;
  conocido: boolean;
  /** Solo si el agente es una red: para qué aprendió (sus Q se leen distinto). */
  red?: { objetivo: ObjetivoRed };
};
export const verConsejo = (partido: number, agente: number) =>
  fetch(`/api/truco/partidos/${partido}/consejo?agente=${agente}`).then(json<Consejo>);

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
  yield* leerSSE<EventoMC>(await post("/api/truco/montecarlo", pedido), signal);
}

// --- Agentes que aprenden ----------------------------------------------------------

export type Algoritmo = "monte_carlo" | "sarsa" | "q_learning";
export const NOMBRE_ALGORITMO: Record<Algoritmo, string> = { monte_carlo: "Monte Carlo", sarsa: "SARSA", q_learning: "Q-Learning" };
export const NOMBRE_RIVAL_ENTRENAMIENTO: Record<string, string> = { propio: "Sí mismo", heuristico: "Heurístico", aleatorio: "Aleatorio" };

export type PuntoCurva = {
  n: number;
  entrenamiento: number;
  heuristico: Evaluacion;
  aleatorio: Evaluacion;
  estados: number;
  pares: number;
  segundos: number;
};

export type Entrenamiento = {
  id: number;
  tipo?: "tabla" | "red";
  config?: ConfigRed | null;
  algoritmo: Algoritmo;
  rival: string;
  episodios: number;
  alfa: number;
  gamma: number;
  epsilon: number;
  semilla: number | null;
  curva: PuntoCurva[];
  estado: "corriendo" | "listo" | "cancelado" | "error";
  segundos: number | null;
  creado: string | null;
  agentes: Agente[];
};

export type PedidoEntrenamiento = {
  algoritmo: Algoritmo;
  rival: string;
  episodios: number;
  alfa: number;
  gamma: number;
  epsilon: number;
  semilla: number | null;
};

export type EventoEntrenamiento =
  | { type: "inicio"; entrenamiento_id: number | null; episodios: number }
  | { type: "progreso"; punto: PuntoCurva }
  | { type: "agente"; agente: Agente }
  | { type: "aviso"; message: string }
  | { type: "fin"; entrenamiento: Entrenamiento | null; estados: number; pares: number }
  | { type: "error"; message: string };

async function* leerSSE<T>(res: Response, signal?: AbortSignal): AsyncGenerator<T> {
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
        if (linea) yield JSON.parse(linea.slice(6)) as T;
      }
    }
  } finally {
    signal?.removeEventListener("abort", cancelar);
  }
}

export async function* entrenar(pedido: PedidoEntrenamiento, signal?: AbortSignal): AsyncGenerator<EventoEntrenamiento> {
  yield* leerSSE<EventoEntrenamiento>(await post("/api/truco/entrenar", pedido), signal);
}

export const listarEntrenamientos = () => fetch("/api/truco/entrenamientos").then(json<Entrenamiento[]>);
export const listarRedes = () => fetch("/api/truco/entrenamientos?tipo=red").then(json<EntrenamientoRed[]>);
export const borrarEntrenamiento = async (id: number) => {
  const res = await fetch(`/api/truco/entrenamientos/${id}`, { method: "DELETE" });
  if (!res.ok) await json(res);
};

export type FilaDecision = { grupo: string; valores: Record<string, { q: number | null; n: number }>; elige: string | null };
export type Aprendido = {
  inicio: { filas: string[]; columnas: string[]; valores: (number | null)[][]; visitas: number[][] };
  envido: FilaDecision[];
  truco: FilaDecision[];
};
export const verAprendido = (agente: number) => fetch(`/api/truco/agentes/${agente}/aprendido`).then(json<Aprendido>);

// --- Red neuronal --------------------------------------------------------------------

export type AlgoritmoRed = "monte_carlo" | "q_learning";
export const NOMBRE_ALGORITMO_RED: Record<AlgoritmoRed, string> = { monte_carlo: "Monte Carlo", q_learning: "Q-Learning (DQN)" };
export type ObjetivoRed = "puntos" | "partido";
export type TamanoRed = "chica" | "mediana" | "grande";
export const NEURONAS: Record<TamanoRed, number[]> = { chica: [128, 128], mediana: [256, 256], grande: [512, 512, 256] };

export type Dispositivo = { tipo: "cuda" | "cpu" | null; nombre: string; memoria_gb: number | null };
export type EvalPartidos = { ganados: number; margen: number; n: number; manos_por_partido: number };

export type ConfigRed = {
  objetivo: ObjetivoRed;
  a_puntos: number;
  forma?: boolean;
  capas: TamanoRed;
  neuronas: number[];
  paralelos: number;
  lote: number;
  memoria: number;
  epsilon_inicial: number;
  sincronizar: number;
  dispositivo?: Dispositivo;
  parametros?: number;
};

export type PuntoRed = {
  n: number;
  heuristico: Evaluacion;
  aleatorio: Evaluacion;
  partidos: EvalPartidos | null;
  perdida: number | null;
  epsilon: number;
  manos: number;
  decisiones: number;
  pasos: number;
  segundos: number;
  segundos_juego: number;
  segundos_red: number;
  memoria_gpu_mb: number | null;
};

export type EntrenamientoRed = Omit<Entrenamiento, "curva" | "algoritmo"> & { algoritmo: AlgoritmoRed; curva: PuntoRed[]; config: ConfigRed };

export type PedidoRed = {
  algoritmo: AlgoritmoRed;
  objetivo: ObjetivoRed;
  a_puntos: number;
  forma: boolean;
  rival: string;
  episodios: number;
  capas: TamanoRed;
  lr: number;
  epsilon: number;
  semilla: number | null;
};

export type EventoRed =
  | { type: "inicio"; entrenamiento_id: number | null; episodios: number; dispositivo: Dispositivo; parametros: number }
  | { type: "progreso"; punto: PuntoRed }
  | { type: "aviso"; message: string }
  | { type: "fin"; entrenamiento: EntrenamientoRed | null; segundos: number }
  | { type: "error"; message: string };

export async function* entrenarRed(pedido: PedidoRed, signal?: AbortSignal): AsyncGenerator<EventoRed> {
  yield* leerSSE<EventoRed>(await post("/api/truco/red/entrenar", pedido), signal);
}
export const verDispositivo = () => fetch("/api/truco/red/dispositivo").then(json<Dispositivo>);

/** Cómo cambia lo que piensa la red con el tanteador (filas: mis puntos; columnas: los del rival). */
export type Tanteador = {
  a_puntos: number;
  valor: number[][];
  abre: number[][];
  falta: Record<string, number[][]>;
  manos_falta: Record<string, [number, string][]>;
};
export const verTanteador = (agente: number) => fetch(`/api/truco/agentes/${agente}/tanteador`).then(json<Tanteador>);

// --- Faroles, explotabilidad y off-policy -------------------------------------------

export type CeldaPerfil = { p: number | null; n: number };
export type MapaPerfil = { filas: string[]; mano: CeldaPerfil[]; pie: CeldaPerfil[] };
export type EstadisticaFaroles = {
  cantos: number;
  faroles: number;
  no_quiso: number;
  puntos: number;
  frecuencia: number;
  de_los_cantos: number | null;
  exito: number | null;
  puntos_por_farol: number | null;
};
export type Perfil = {
  manos: number;
  mapas: Record<"abrir_envido" | "responder_envido" | "cantar_truco" | "responder_truco", MapaPerfil>;
  faroles: Record<"envido" | "truco", EstadisticaFaroles>;
};
export const verPerfil = (politica: string, rival: string, manos: number) =>
  post("/api/truco/faroles", { politica, rival, manos }).then(json<Perfil>);

export type PuntoExplotar = Evaluacion & { n: number; manos_eval: number; segundos: number };
export type EventoExplotar =
  | { type: "inicio"; episodios: number }
  | { type: "progreso"; punto: PuntoExplotar }
  | { type: "fin"; segundos: number }
  | { type: "error"; message: string };
export async function* explotar(objetivo: string, episodios: number, signal?: AbortSignal): AsyncGenerator<EventoExplotar> {
  yield* leerSSE<EventoExplotar>(await post("/api/truco/explotar", { objetivo, episodios }), signal);
}

export type PuntoOff = {
  n: number;
  ordinario: number;
  margen_ordinario: number;
  ponderado: number | null;
  comportamiento: number;
  con_peso: number;
  rho_max: number;
  rho_medio: number;
  muestra_efectiva: number;
};
export type EventoOff =
  | { type: "inicio"; episodios: number }
  | { type: "referencia"; referencia: { media: number; margen: number; n: number } }
  | { type: "progreso"; punto: PuntoOff }
  | { type: "fin"; segundos: number }
  | { type: "error"; message: string };
export type PedidoOff = { objetivo: string; comportamiento: string; rival: string; episodios: number; referencia: number; semilla: number | null };
export async function* offpolicy(pedido: PedidoOff, signal?: AbortSignal): AsyncGenerator<EventoOff> {
  yield* leerSSE<EventoOff>(await post("/api/truco/offpolicy", pedido), signal);
}

// --- Torneo -------------------------------------------------------------------------

export type CeldaTorneo = { media: number; margen: number; manos: number; ganadas: number } | null;
export type FilaRanking = { nombre: string; elo: number; bt: number; manos: number; puntos_por_mano: number | null; ganadas: number | null };
export type ResumenTorneo = {
  participantes: string[];
  ranking: FilaRanking[];
  puntos: CeldaTorneo[][];
  historia: { mano: number; elo: number[] }[];
  manos: number;
};
export type EventoTorneo =
  | { type: "inicio"; torneo_id: number | null; cruces: [number, number][]; manos: number }
  | { type: "progreso"; cruce: [number, number]; manos: number; total: number; resumen: ResumenTorneo; llm: EstadisticasLLM | null; segundos: number }
  | { type: "fin"; resumen: ResumenTorneo; llm: EstadisticasLLM | null; segundos: number }
  | { type: "error"; message: string };

export async function* torneo(participantes: string[], repartos: number, signal?: AbortSignal): AsyncGenerator<EventoTorneo> {
  yield* leerSSE<EventoTorneo>(await post("/api/truco/torneo", { participantes, repartos }), signal);
}

export type TorneoGuardado = {
  id: number;
  participantes: string[];
  repartos: number;
  semilla: number | null;
  resultado: ResumenTorneo | null;
  llm: EstadisticasLLM | null;
  estado: string;
  segundos: number | null;
  creado: string | null;
};
export const listarTorneos = () => fetch("/api/truco/torneos").then(json<TorneoGuardado[]>);
