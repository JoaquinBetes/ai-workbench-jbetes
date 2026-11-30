import { History, Sigma, Spade } from "lucide-react";
import { useState } from "react";
import Segmentado from "../ui/Segmentado";
import { EncabezadoVista } from "../ui/Vista";
import Historial from "./Historial";
import Mesa from "./Mesa";
import MonteCarlo from "./MonteCarlo";

type Pestana = "mesa" | "montecarlo" | "historial";

/**
 * Truco (aprendizaje por refuerzo, entrega T1): el entorno escrito desde cero,
 * una mesa para jugar contra políticas fijas y la predicción de V(s) por Monte Carlo.
 * Las pestañas quedan montadas: cambiar no corta el partido ni la simulación.
 */
export default function Truco({ activa = true }: { activa?: boolean }) {
  const [pestana, setPestana] = useState<Pestana>("mesa");
  const [visitadas, setVisitadas] = useState<Set<Pestana>>(() => new Set(["mesa"]));
  const ir = (p: Pestana) => {
    setPestana(p);
    setVisitadas((v) => (v.has(p) ? v : new Set(v).add(p)));
  };

  return (
    <div className="flex h-full flex-col px-3 pb-3 max-lg:h-auto">
      <EncabezadoVista
        capitulo="RL · T1"
        titulo="Truco"
        descripcion="El entorno es un truco escrito desde cero: jugá contra políticas fijas y estimá cuánto vale cada mano."
        acciones={
          <Segmentado
            etiqueta="Sección del truco"
            valor={pestana}
            onChange={ir}
            opciones={[
              { valor: "mesa", etiqueta: "Mesa", icono: <Spade aria-hidden /> },
              { valor: "montecarlo", etiqueta: "Monte Carlo", icono: <Sigma aria-hidden /> },
              { valor: "historial", etiqueta: "Historial", icono: <History aria-hidden /> },
            ]}
          />
        }
      />
      <div hidden={pestana !== "mesa"} className="flex min-h-0 flex-1 flex-col">
        <Mesa activa={activa && pestana === "mesa"} />
      </div>
      {visitadas.has("montecarlo") && (
        <div hidden={pestana !== "montecarlo"} className="flex min-h-0 flex-1 flex-col">
          <MonteCarlo />
        </div>
      )}
      {visitadas.has("historial") && (
        <div hidden={pestana !== "historial"} className="flex min-h-0 flex-1 flex-col">
          <Historial activa={activa && pestana === "historial"} />
        </div>
      )}
    </div>
  );
}
