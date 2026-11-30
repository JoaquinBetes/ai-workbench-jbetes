import { Brain, History, Sigma, Spade } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { listarRivales, type Rival } from "../../lib/truco";
import Segmentado from "../ui/Segmentado";
import { EncabezadoVista } from "../ui/Vista";
import Entrenar from "./Entrenar";
import Historial from "./Historial";
import Mesa from "./Mesa";
import MonteCarlo from "./MonteCarlo";

type Pestana = "mesa" | "entrenar" | "montecarlo" | "historial";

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

  return (
    <div className="flex h-full flex-col px-3 pb-3 max-lg:h-auto">
      <EncabezadoVista
        capitulo="RL"
        titulo="Truco"
        descripcion="Un truco escrito desde cero como entorno: jugá, entrená agentes que aprenden con tablas Q y estimá cuánto vale cada mano."
        acciones={
          <Segmentado
            etiqueta="Sección del truco"
            valor={pestana}
            onChange={ir}
            opciones={[
              { valor: "mesa", etiqueta: "Mesa", icono: <Spade aria-hidden /> },
              { valor: "entrenar", etiqueta: "Entrenar", icono: <Brain aria-hidden /> },
              { valor: "montecarlo", etiqueta: "Monte Carlo", icono: <Sigma aria-hidden /> },
              { valor: "historial", etiqueta: "Historial", icono: <History aria-hidden /> },
            ]}
          />
        }
      />
      <div hidden={pestana !== "mesa"} className="flex min-h-0 flex-1 flex-col">
        <Mesa activa={activa && pestana === "mesa"} rivales={rivales} rival={rival} onRival={setRival} />
      </div>
      {visitadas.has("entrenar") && (
        <div hidden={pestana !== "entrenar"} className="flex min-h-0 flex-1 flex-col">
          <Entrenar
            activa={activa && pestana === "entrenar"}
            onAgentes={recargarRivales}
            onJugarContra={(p) => {
              setRival(p);
              ir("mesa");
            }}
          />
        </div>
      )}
      {visitadas.has("montecarlo") && (
        <div hidden={pestana !== "montecarlo"} className="flex min-h-0 flex-1 flex-col">
          <MonteCarlo rivales={rivales} />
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
