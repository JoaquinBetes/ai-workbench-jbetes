import { Brain, Drama, History, Sigma, Spade, Trophy } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { getModels } from "../../lib/api";
import { listarRivales, type Rival } from "../../lib/truco";
import Segmentado from "../ui/Segmentado";
import { EncabezadoVista } from "../ui/Vista";
import Entrenar from "./Entrenar";
import Historial from "./Historial";
import Mesa from "./Mesa";
import Faroles from "./Faroles";
import MonteCarlo from "./MonteCarlo";
import OffPolicy from "./OffPolicy";
import RedNeuronal from "./RedNeuronal";
import Torneo from "./Torneo";

type Pestana = "mesa" | "entrenar" | "faroles" | "evaluar" | "torneo" | "historial";

const RESERVA: Rival[] = [
  { id: "heuristico", nombre: "Heurístico", descripcion: "", agente: null },
  { id: "aleatorio", nombre: "Aleatorio", descripcion: "", agente: null },
];

/**
 * Truco (aprendizaje por refuerzo): el entorno escrito desde cero, una mesa para
 * jugar, agentes que aprenden con tablas Q y la predicción de V(s) por Monte Carlo.
 * Las pestañas quedan montadas: cambiar no corta el partido, el entrenamiento ni la simulación.
 */
export default function Truco({ activa = true }: { activa?: boolean }) {
  const [pestana, setPestana] = useState<Pestana>("mesa");
  const [visitadas, setVisitadas] = useState<Set<Pestana>>(() => new Set(["mesa"]));
  const [rivales, setRivales] = useState<Rival[]>(RESERVA);
  const [rival, setRival] = useState("heuristico");
  const [evaluar, setEvaluar] = useState<"on" | "off">("on");
  const [aprende, setAprende] = useState<"tabla" | "red">("tabla");

  const ir = (p: Pestana) => {
    setPestana(p);
    setVisitadas((v) => (v.has(p) ? v : new Set(v).add(p)));
  };
  const recargarRivales = useCallback(() => {
    listarRivales()
      .then(setRivales)
      .catch(() => setRivales(RESERVA));
  }, []);
  useEffect(recargarRivales, [recargarRivales]);
  // Los modelos de Ollama, para jugar contra un LLM (si Ollama no responde, la opción no aparece).
  const [modelos, setModelos] = useState<string[]>([]);
  useEffect(() => {
    getModels()
      .then((m) => setModelos(m.map((x) => x.name).filter((n) => !n.includes("embedding"))))
      .catch(() => setModelos([]));
  }, []);

  return (
    <div className="flex h-full flex-col px-3 pb-3 max-lg:h-auto">
      <EncabezadoVista
        capitulo="RL"
        titulo="Truco"
        descripcion="Un truco escrito desde cero como entorno: jugá, entrená agentes con tablas Q o redes neuronales, mirá cómo mienten, evaluá políticas y enfrentalas con un LLM."
        acciones={
          <Segmentado
            etiqueta="Sección del truco"
            valor={pestana}
            onChange={ir}
            opciones={[
              { valor: "mesa", etiqueta: "Mesa", icono: <Spade aria-hidden /> },
              { valor: "entrenar", etiqueta: "Entrenar", icono: <Brain aria-hidden /> },
              { valor: "faroles", etiqueta: "Faroles", icono: <Drama aria-hidden /> },
              { valor: "evaluar", etiqueta: "Evaluar", icono: <Sigma aria-hidden /> },
              { valor: "torneo", etiqueta: "Torneo", icono: <Trophy aria-hidden /> },
              { valor: "historial", etiqueta: "Historial", icono: <History aria-hidden /> },
            ]}
          />
        }
      />
      <div hidden={pestana !== "mesa"} className="flex min-h-0 flex-1 flex-col">
        <Mesa activa={activa && pestana === "mesa"} rivales={rivales} rival={rival} onRival={setRival} modelos={modelos} />
      </div>
      {visitadas.has("entrenar") && (
        <div hidden={pestana !== "entrenar"} className="flex min-h-0 flex-1 flex-col gap-3">
          <div className="self-start">
            <Segmentado
              etiqueta="Qué aprende"
              valor={aprende}
              onChange={setAprende}
              sm
              opciones={[
                { valor: "tabla", etiqueta: "Tabla Q" },
                { valor: "red", etiqueta: "Red neuronal" },
              ]}
            />
          </div>
          <div hidden={aprende !== "tabla"} className="flex min-h-0 flex-1 flex-col">
            <Entrenar
              activa={activa && pestana === "entrenar" && aprende === "tabla"}
              rivales={rivales}
              onAgentes={recargarRivales}
              onJugarContra={(p) => {
                setRival(p);
                ir("mesa");
              }}
            />
          </div>
          <div hidden={aprende !== "red"} className="flex min-h-0 flex-1 flex-col">
            <RedNeuronal
              activa={activa && pestana === "entrenar" && aprende === "red"}
              rivales={rivales}
              onAgentes={recargarRivales}
              onJugarContra={(p) => {
                setRival(p);
                ir("mesa");
              }}
            />
          </div>
        </div>
      )}
      {visitadas.has("faroles") && (
        <div hidden={pestana !== "faroles"} className="flex min-h-0 flex-1 flex-col">
          <Faroles rivales={rivales} />
        </div>
      )}
      {visitadas.has("evaluar") && (
        <div hidden={pestana !== "evaluar"} className="flex min-h-0 flex-1 flex-col gap-3">
          <div className="self-start">
            <Segmentado
              etiqueta="Cómo se evalúa"
              valor={evaluar}
              onChange={setEvaluar}
              sm
              opciones={[
                { valor: "on", etiqueta: "On-policy · Monte Carlo" },
                { valor: "off", etiqueta: "Off-policy · importance sampling" },
              ]}
            />
          </div>
          <div hidden={evaluar !== "on"} className="flex min-h-0 flex-1 flex-col">
            <MonteCarlo rivales={rivales} />
          </div>
          <div hidden={evaluar !== "off"} className="flex min-h-0 flex-1 flex-col">
            <OffPolicy rivales={rivales} />
          </div>
        </div>
      )}
      {visitadas.has("torneo") && (
        <div hidden={pestana !== "torneo"} className="flex min-h-0 flex-1 flex-col">
          <Torneo activa={activa && pestana === "torneo"} rivales={rivales} modelos={modelos} />
        </div>
      )}
      {visitadas.has("historial") && (
        <div hidden={pestana !== "historial"} className="flex min-h-0 flex-1 flex-col">
          <Historial activa={activa && pestana === "historial"} rivales={rivales} />
        </div>
      )}
    </div>
  );
}
