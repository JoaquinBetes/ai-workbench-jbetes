# AI Workbench JBetes

Plataforma web propia para experimentar con modelos de lenguaje locales, construida
módulo a módulo mientras leo *AI Engineering* (Chip Huyen). Tiene además una sección aparte,
en naranja, de aprendizaje por refuerzo: un agente que aprende a jugar al Truco. Corre en mi servidor
casero con una RTX 3060 Ti y Ollama, y se accede desde cualquier lado por Tailscale.

## Stack

| Capa | Tecnología |
|---|---|
| Backend | Python · FastAPI · cliente oficial de Ollama |
| Frontend | React 19 · TypeScript · Vite · Tailwind CSS · three.js (React Three Fiber) |
| Comunicación | API REST + Server-Sent Events (streaming de tokens) |
| Modelos | Ollama, corriendo directo en el servidor |
| Datos | PostgreSQL 18 con pgvector · SQLAlchemy (async) · Alembic |
| Despliegue | Docker Compose (una sola imagen sirve API y frontend) |

## Estructura

```
ai-workbench-jbetes/
├── backend/
│   ├── pyproject.toml          dependencias de Python
│   ├── alembic.ini · migrations/   migraciones de la base (Alembic)
│   ├── tests/                  pytest (plantilla, salidas estructuradas, métricas)
│   └── app/
│       ├── main.py             arranque de FastAPI, /api/health, sirve el frontend
│       ├── config.py           configuración (OLLAMA_HOST, DATABASE_URL, etc.)
│       ├── db.py               conexión a Postgres (SQLAlchemy async)
│       ├── ollama_client.py    cliente de Ollama compartido
│       ├── structured.py       extraer, reparar, validar y puntuar JSON
│       ├── eval/
│       │   ├── modelos.py      tablas: conjuntos, casos, corridas, resultados, embeddings
│       │   ├── metricas.py     exacta, normalizada, contiene, edición, ROUGE-L, BLEU, coseno, perplejidad
│       │   ├── arranque.py     migraciones al iniciar y carga de los conjuntos curados
│       │   └── conjuntos/      los conjuntos curados (JSON)
│       └── routers/
│           ├── models.py       GET  /api/models          modelos disponibles
│           ├── structured.py   POST /api/structured/sample  salidas estructuradas (3 métodos)
│           ├── chat.py         POST /api/chat/stream     chat con streaming y logprobs
│           │                   POST /api/chat/continue   seguir una respuesta desde un prefijo (ramas)
│           ├── evaluacion.py   /api/eval/conjuntos        conjuntos de casos (CRUD)
│                               POST /api/eval/corridas    evaluar modelos contra un conjunto (SSE)
│                               GET  /api/eval/mapa        embeddings proyectados a 3D
│           └── truco.py        /api/truco/partidos        la mesa: jugar contra una política fija
│                               POST /api/truco/montecarlo V(s) por Monte Carlo (SSE)
│                               POST /api/truco/entrenar   entrenar un agente (SSE)
│                               POST /api/truco/faroles    mapa de cantos y faroles
│                               POST /api/truco/explotar   explotabilidad (SSE)
│                               POST /api/truco/offpolicy  importance sampling (SSE)
│                               POST /api/truco/torneo     torneo con Elo y Bradley-Terry (SSE)
│                               POST /api/truco/red/entrenar  entrenar una red neuronal (SSE)
├── frontend/
│   ├── package.json
│   ├── vite.config.ts          en desarrollo reenvía /api al backend
│   ├── scripts/revisar-diseno.mjs  comprueba las reglas de DESIGN.md (npm run lint:diseno)
│   └── src/
│       ├── App.tsx                 shell: vistas, atajos globales, paleta de comandos, fondo vivo
│       ├── index.css               sistema visual (tokens, paneles, botones, movimiento)
│       ├── lib/
│       │   ├── ascii.ts            motor de arte ASCII: placa con pulsos, chip, globo, ojo y más
│       │   ├── tintas.ts           los colores de index.css en hex, para three.js y recharts
│       │   ├── movimiento.ts       un solo interruptor para pausar todo lo que se mueve
│       │   ├── paisaje.ts          datos de la cordillera 3D (una cresta por token)
│       │   ├── api.ts              cliente de la API (incluye el lector de SSE)
│       │   ├── evaluacion.ts       cliente de la evaluación (conjuntos, corridas, mapa)
│       │   ├── telemetria.ts       velocidad en vivo, historial de la sesión, salud
│       │   ├── comandos.ts         registro de comandos para la paleta (Ctrl+K)
│       │   ├── formato.ts          números con formato argentino
│       │   ├── useStreamingChat.ts hook de conversación con streaming
│       │   ├── probs.ts            probabilidad, entropía, duda, perplejidad
│       │   ├── agrupar.ts          agrupar respuestas iguales y su entropía
│       │   ├── ramas.ts            modelo de datos de las ramas
│       │   └── useModelos.ts       lista de modelos de Ollama
│       └── components/
│           ├── shell/              barra superior, barra de estado, paleta y atajos
│           ├── ui/                 piezas compartidas (controles, selector de modelo, compositor)
│           ├── ascii/              lienzo ASCII, fondo vivo y efectos de texto (descifrar, barras)
│           ├── graficos3d/         cordillera, barras y nube de embeddings en 3D, con modo ASCII
│           ├── Chat.tsx            chat simple
│           ├── playground/         capítulo 2: playground, inspector y ramas
│           ├── comparador/         capítulo 2: comparador de modelos
│           └── evaluacion/         capítulo 3: evaluación con referencia
├── Dockerfile
├── docker-compose.yml
└── .env.example
```

## Hoja de ruta (un módulo por capítulo)

- [x] **Base:** chat con streaming y tokens coloreados por probabilidad
- [x] **Cap. 2 · Entrega 1 — Playground:** controles de sampling, inspector de tokens con alternativas, métricas (confianza, perplejidad, token más dudoso)
- [x] **Cap. 2 · Entrega 2 — Ramas:** forzar un token alternativo, seguir la respuesta desde ahí y navegar las ramas en un árbol
- [x] **Cap. 2 · Entrega 3a — Comparador, lado a lado:** el mismo prompt a varios modelos, con métricas y gráficos de resumen
- [x] **Cap. 2 · Entrega 3b — Variabilidad:** el mismo prompt N veces, histograma de respuestas, respuesta mayoritaria, entropía e historial por temperatura
- [x] **Cap. 2 · Entrega 3c — Salidas estructuradas:** solo prompt vs. post-proceso vs. sampling restringido, con validez, esquema y exactitud
- [x] **Rediseño de la interfaz:** sistema visual propio, barra de estado con telemetría en vivo, paleta de comandos y atajos de teclado
- [x] **Modo texto:** arte ASCII animado y gráficos 3D con modo ASCII
- [x] **Fósforo:** consola de los 90 en verde fósforo sobre una placa de circuito; cada token dispara un pulso
- [x] **Pulido:** contraste, tipografía de lectura, menos ruido, control de movimiento y accesibilidad WCAG 2.2 AA
- [x] **Cap. 3 · Entrega 4a — Evaluación con referencia:** conjuntos de casos (curados y propios), siete métricas contra la respuesta correcta, similitud de embeddings, mapa 3D e historial en Postgres
- [ ] **Cap. 3-4 · Entrega 4b — LLM juez:** criterios, rúbricas y sesgos del juez (posición, largo, propio)
- [ ] **Cap. 3-4 · Entrega 4c — Arena:** comparaciones a ciegas y ranking Elo / Bradley-Terry
- [ ] **Cap. 5 — Prompt studio:** versionado, A/B, pruebas de inyección
- [ ] **Cap. 6 — RAG y agentes:** documentos, chunks, mapa de embeddings, trazas de agente
- [ ] **Cap. 7-8 — Fine-tuning studio:** datos sintéticos, QLoRA, curva de pérdida, publicar en Ollama
- [ ] **Cap. 9 — Panel de inferencia:** TTFT, tokens/s, VRAM, pruebas de carga
- [ ] **Cap. 10 — Gateway y observabilidad:** guardrails, caché, trazas, feedback

### Aprendizaje por refuerzo (sección aparte, en naranja)

Se toman los conceptos de la materia (MDP, Bellman, programación dinámica, Monte Carlo,
diferencia temporal) y se aplican a un problema propio: el Truco argentino.

- [x] **T1 — El motor y la mesa:** reglas del truco escritas desde cero (sin Gym) con tests, mesa para jugar contra políticas fijas, manos guardadas en Postgres y predicción de V(s) por Monte Carlo
- [x] **T2 — El agente aprende:** tablas Q entrenadas con control Monte Carlo, SARSA o Q-Learning, contra sí mismo o contra una política fija; curvas de aprendizaje, fotos del agente para jugarle y Q(s,a) de cada decisión en la mesa
- [x] **T3 — Mentir:** políticas estocásticas (temperatura y azar), mapa de cantos y faroles, explotabilidad comparada y evaluación off-policy con importance sampling
- [x] **T4 — Contra el LLM:** un modelo de Ollama juega en la mesa con salidas estructuradas (y explica cada jugada); torneo todos contra todos con repartos duplicados, Elo y Bradley-Terry
- [x] **T5 — Red neuronal en la GPU:** Q(s,a) con una red (Monte Carlo y DQN), muchas mesas en paralelo, y el partido entero a 15 o a 30 como episodio

## Interfaz

"Fósforo": una consola de los 90 en verde fósforo, con arte ASCII animado, montada sobre una
placa de circuito. El negro manda y el verde es la voz; ámbar para la duda y rojo para los
errores. Las reglas completas están en [DESIGN.md](DESIGN.md).

- **La placa del fondo trabaja con el modelo:** pistas, vías y chips con nombres de las piezas
  de un modelo (ATTN, SOFTMAX, KV CACHE…). Cada token que llega dispara un pulso que recorre
  una pista. Vive en los márgenes: hacia el centro de la pantalla se apaga.
- **Un solo botón pausa todo lo que se mueve** ("pausar animaciones", en la barra de estado o en
  la paleta de comandos). Si el sistema pide reducir movimiento, arranca en pausa.
- **Arte ASCII animado** en los estados vacíos: un chip que sortea tokens, un globo de
  ciberespacio, un ojo tramado que sigue al puntero, el toro de Sloane, lluvia de muestras y un cubo.
- **Gráficos 3D:** la respuesta del playground como cordillera (una cresta por token), resúmenes
  del comparador, el histograma de variabilidad y las métricas de evaluación en barras 3D, y las
  respuestas evaluadas como nube de embeddings. Se giran con el mouse y tienen un modo ASCII.
- **Letras:** VT323 (títulos y números grandes), IBM Plex Mono (interfaz y números) e IBM Plex
  Sans (lo que escribe el modelo y los textos para leer). Están dentro del proyecto, así que
  funciona sin internet.
- **Accesible:** contraste medido con WCAG y APCA, foco visible, objetivos de 24 px (44 en
  pantallas táctiles) y 0 problemas de axe-core (WCAG 2.2 AA) en todas las vistas.

| Atajo | Qué hace |
|---|---|
| `Ctrl` `K` | Paleta de comandos |
| `Alt` `1` / `2` / `3` / `4` | Playground, Comparador, Evaluación, Chat (Chrome se reserva Ctrl + número) |
| `Alt` `5` | Truco (sección de aprendizaje por refuerzo) |
| `/` | Escribir en el prompt de la vista |
| `←` `→` | Recorrer los tokens en el inspector |
| `1` … `9` | Forzar esa alternativa del token elegido (crea una rama) |
| `Esc` | Detener la generación o soltar el token |
| `?` | Lista de atajos |

## Evaluación (capítulo 3)

Cada respuesta se compara con una referencia, la respuesta correcta que escribió una persona:

| Métrica | Qué mide |
|---|---|
| Exacta | Igual carácter por carácter |
| Normalizada | Igual sin mayúsculas, tildes, puntuación ni artículos |
| Contiene | La referencia aparece entera dentro de la respuesta |
| Edición | 1 − distancia de Levenshtein (sobre el texto normalizado) |
| ROUGE-L | La secuencia de palabras en común más larga (F1) |
| BLEU | Grupos de hasta 4 palabras compartidos, con penalización por brevedad |
| Semántica | Coseno entre los embeddings de la respuesta y de la referencia |

Se corre con temperatura 0 y semilla fija, así las diferencias son de los modelos y no del azar.
Hay cuatro conjuntos curados (datos concretos, cuentas, traducción y extracción); para editarlos
se duplican. Las corridas quedan en Postgres y se pueden abrir de nuevo, varias juntas. La
dispersión ROUGE-L contra semántica muestra dónde fallan las métricas léxicas: arriba a la
izquierda quedan las respuestas que dicen lo mismo con otras palabras.

La similitud semántica usa un modelo de embeddings de Ollama:

```bash
ollama pull qwen3-embedding:0.6b
```

Si no está bajado, la corrida termina igual, sin la columna semántica, y la vista avisa.

## Truco (aprendizaje por refuerzo, T1)

El entorno es un truco de dos jugadores, sin flor, a 15 o a 30, escrito desde cero en
`backend/app/truco/`:

| Archivo | Qué tiene |
|---|---|
| `cartas.py` | Mazo de 40, jerarquía del truco (ancho de espada = 14) y tantos de envido |
| `motor.py` | Una `Mano` es un episodio: `actor()`, `legales(j)`, `aplicar(j, a)`, `observacion(j)`; `Partido` encadena manos |
| `rivales.py` | Políticas fijas: aleatoria (π(a\|s) uniforme) y heurística (reglas a mano, determinista) |
| `montecarlo.py` | Juega N manos y estima V(s) promediando el retorno G = puntos míos − del rival |
| `agente.py` | La tabla Q: resumen del estado, acciones relativas ("alta", "media", "baja"), y las actualizaciones de Monte Carlo, SARSA y Q-Learning |
| `politicas.py` | Toda política como distribución π(a\|s): greedy, softmax de temperatura `~t<τ>` y mezcla con el azar `~e<ε>` |
| `faroles.py` | Con qué probabilidad canta y quiere una política según sus tantos o su mejor carta, y sus faroles |
| `offpolicy.py` | V de π con manos jugadas por b: importance sampling ordinario y ponderado |
| `llm.py` | Un LLM de Ollama como jugador: la mesa en palabras, la acción con un esquema JSON restringido a las permitidas |
| `torneo.py` | Todos contra todos con repartos duplicados; Elo mano a mano, Bradley-Terry y puntos por mano |

Reglas que se eligieron: el envido se canta en la primera baza antes de tirar y "va primero" si
te cantan truco; envido, envido-envido, real envido y falta envido; subir el truco solo puede el
que tiene el quiero; irse al mazo en la primera sin envido cantado da 2 puntos; con pardas define
la siguiente baza o, si todo es parda, el mano.

La observación de cada jugador nunca incluye las cartas del rival (hasta que termina la mano):
lo que ve el agente no es el estado completo. En la mesa, la columna derecha muestra justamente
eso. Los partidos en juego viven en memoria; cada mano terminada se guarda en `truco_manos`
(cartas, eventos y puntos), que es la experiencia para la entrega T2.

### El agente que aprende

La observación tiene demasiadas combinaciones para una tabla, así que el agente la resume en una
clave: qué tiene que decidir, cómo salieron las bazas, si es mano, sus cartas por categoría de
fuerza, la carta del rival en la mesa, sus tantos por tramos (mientras el envido se juega), cuánto
valdría la falta y el estado del truco. Las cartas se juegan por lugar ("alta", "media", "baja").
La recompensa es la diferencia de puntos desde su decisión anterior (el envido paga al resolverse).

Cada mano de entrenamiento arranca con un tanteador al azar, así el falta envido vale lo que
valdría en un partido. En cada punto de la curva se lo hace jugar sin explorar contra las dos
políticas fijas, siempre en las mismas manos. Se guardan fotos de la tabla a las 1.000, 10.000 y
100.000 manos y al final (`truco_entrenamientos`, `truco_agentes`); cada foto es un rival para la
mesa y una política para Monte Carlo (`agente:<id>`). Si una foto nunca vio una situación, juega
como el heurístico.

### Mentir y evaluar off-policy

Una política se nombra `heuristico`, `aleatorio` o `agente:<id>`, con un modificador opcional:
`agente:7~t0.5` elige con softmax sobre Q a temperatura 0,5 y `heuristico~e0.2` elige al azar el
20 % de las veces. Sirve en la mesa, en Monte Carlo, como rival de entrenamiento y en:

- **Faroles:** el mapa de cantos (P de cantar o querer según tantos o mejor carta, mano y pie) y
  cuántos cantos son faroles (envido con 23 o menos, truco en la primera con una figura o menos).
- **Explotabilidad:** un Q-Learning nuevo aprende contra la política congelada; lo que le saca
  por mano es una cota de cuánto se la puede explotar.
- **Off-policy:** b juega las manos y se estima V(π) pesando cada una con ρ = Π π/b; se compara
  el estimador ordinario con el ponderado y con V(π) jugando π.

### Contra un LLM

`llm:qwen3:8b` (o cualquier modelo de Ollama; `~p` para que razone) juega en la mesa y en el
torneo. En cada decisión recibe las reglas y la mesa en palabras (sus cartas, las bazas, los
cantos, el tanteador) y contesta con salida estructurada: el esquema restringe `accion` a las
permitidas y le pide antes una `razon` corta, que se muestra en la mesa. Si el modelo no
responde, esa jugada la hace el heurístico y se cuenta. No aprende entre manos.

El torneo admite hasta cuatro participantes y un solo LLM (dos modelos no entran juntos en la
VRAM), con hasta 100 repartos por cruce si hay un LLM. Cada reparto se juega dos veces cambiando
de asiento. Se guarda en `truco_torneos`.

### Red neuronal

En Entrenar → Red neuronal, Q(s,a) la da una red (torch) en vez de una tabla. Recibe la
observación entera codificada en 109 números (las cartas por su jerarquía, las bazas, los
cantos, los tantos del rival si los dijo y lo que le falta a cada uno para ganar) y devuelve
Q de las 12 acciones; las no permitidas se tapan. Generaliza: tiene opinión en situaciones que
nunca vio.

- `red.py` (solo numpy): rasgos, la red ya entrenada (juega en la mesa, el torneo, Faroles y
  Evaluar como `agente:<id>`), lo que aprendió y los mapas del tanteador.
- `entrenar_red.py` (torch): 128 mesas en paralelo con una sola pasada de la red por turno,
  memoria de repetición, Huber y Adam. Monte Carlo (objetivo G) o Q-Learning con red objetivo
  y Double DQN.
- **Objetivo puntos:** episodio = mano, R = puntos (como la tabla). **Objetivo partido:** episodio
  = partido a 15 o a 30, R = ±1 al final. Con la recompensa intermedia basada en un potencial
  Φ(s) = diferencia en el partido / a cuánto se juega, la política óptima es la misma y aprende
  mucho más rápido.
- El tanteador entra como "puntos que faltan": una red de partidos a 30 sirve para uno a 15.
- Las redes se guardan en `truco_agentes` (pesos en npz; migración `0005`).

Entrena en la GPU si torch la ve; si no, en la CPU. El motor del juego está en Python y corre
en la CPU, así que buena parte del tiempo se va en jugar: la interfaz muestra cuánto.

## Desarrollo (en el servidor, con VS Code Remote)

Requisitos: `uv`, Node.js 22+ y Docker (para Postgres).

**Base de datos** (una vez; queda corriendo):
```bash
docker compose up -d db
```
Escucha solo en `127.0.0.1:5432`. El backend aplica las migraciones al arrancar.

**Backend** (terminal 1):
```bash
cd backend
uv sync
uv run uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```
Documentación interactiva de la API: `http://<servidor>:8000/docs`

**Tests del backend:**
```bash
cd backend
uv run --group dev pytest
```

**Frontend** (terminal 2):
```bash
cd frontend
npm install
npm run dev
```
App en modo desarrollo: `http://<servidor>:5173` (se recarga sola al guardar cambios).

## Producción (Docker)

```bash
docker compose up -d --build
```
App: `http://<servidor>:8501`. Arranca sola cuando se prende el servidor, junto con Postgres
(`ai-workbench-db`, con los datos en el volumen `datos-db`).

Para actualizar después de cambios: `docker compose up -d --build`.

### GPU en Docker (para la red neuronal)

Sin esto la red entrena igual, en la CPU. Una vez, en el servidor, instalar el NVIDIA
Container Toolkit:
```bash
curl -fsSL https://nvidia.github.io/libnvidia-container/gpgkey | sudo gpg --dearmor -o /usr/share/keyrings/nvidia-container-toolkit-keyring.gpg
curl -s -L https://nvidia.github.io/libnvidia-container/stable/deb/nvidia-container-toolkit.list \
  | sed 's#deb https://#deb [signed-by=/usr/share/keyrings/nvidia-container-toolkit-keyring.gpg] https://#g' \
  | sudo tee /etc/apt/sources.list.d/nvidia-container-toolkit.list
sudo apt-get update && sudo apt-get install -y nvidia-container-toolkit
sudo nvidia-ctk runtime configure --runtime=docker
sudo systemctl restart docker
```
Y que Compose sume `docker-compose.gpu.yml` siempre:
```bash
echo "COMPOSE_FILE=docker-compose.yml:docker-compose.gpu.yml" >> .env
docker compose up -d --build
```
La imagen pesa varios GB más por torch con CUDA.
Logs: `docker compose logs -f`.
