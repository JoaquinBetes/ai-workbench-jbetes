import { RefreshCw } from "lucide-react";
import { useEffect, useState } from "react";
import { escenaCubo } from "../../lib/ascii";
import { entero, num, porcentaje } from "../../lib/formato";
import { nombrePolitica, verHistorial, type Historial as THistorial, type Rival } from "../../lib/truco";
import { Vacio } from "../ui/Vista";

const ESTADO: Record<string, { texto: string; clase: string }> = {
  ganado: { texto: "ganado", clase: "tag--accent" },
  perdido: { texto: "perdido", clase: "tag--ink" },
  en_juego: { texto: "en juego", clase: "" },
  abandonado: { texto: "abandonado", clase: "" },
};

export default function Historial({ activa, rivales }: { activa: boolean; rivales: Rival[] }) {
  const [datos, setDatos] = useState<THistorial | null>(null);
  const [error, setError] = useState<string | null>(null);

  const cargar = () => {
    setError(null);
    verHistorial()
      .then(setDatos)
      .catch((e) => setError(e instanceof Error ? e.message : String(e)));
  };
  useEffect(() => {
    if (activa) cargar();
  }, [activa]);

  const porRival = Object.entries(datos?.por_rival ?? {});

  return (
    <section className="panel enter flex min-h-0 flex-1 flex-col" style={{ ["--delay" as string]: "90ms" }} aria-label="Historial de partidos">
      <div className="panel-head">
        <h2 className="panel-title">Historial</h2>
        <button type="button" className="btn btn--quiet btn--sm ml-auto" onClick={cargar}>
          <RefreshCw aria-hidden /> Actualizar
        </button>
      </div>
      {error && (
        <p className="border-b border-line px-4 py-2 text-label text-danger" role="alert">
          {error}
        </p>
      )}
      {!datos || datos.partidos.length === 0 ? (
        <Vacio titulo="Todavía no jugaste" escena={escenaCubo} etiquetaEscena="Un cubo de caracteres que gira.">
          Cada mano que jugás en la mesa se guarda con sus cartas, sus cantos y sus puntos: es la experiencia de la que va a aprender el agente.
        </Vacio>
      ) : (
        <div className="min-h-0 flex-1 overflow-y-auto max-lg:overflow-visible" tabIndex={0} aria-label="Partidos y resumen por rival">
          <div className="grid grid-cols-[repeat(auto-fill,minmax(15rem,1fr))] gap-3 border-b border-line p-4">
            {porRival.map(([rival, r]) => {
              const g = r.manos ? (r.puntos_yo - r.puntos_rival) / r.manos : null;
              return (
                <div key={rival} className="border border-line px-4 py-3">
                  <div className="label">Contra {nombrePolitica(rival, rivales)}</div>
                  <div className="lectura mt-1 text-[24px] leading-none text-ink">
                    {g === null ? "—" : `${g >= 0 ? "+" : "−"}${num(Math.abs(g), 2)}`}
                    <span className="ml-1 text-label text-muted">pts por mano</span>
                  </div>
                  <div className="hint mt-1.5">
                    {entero(r.manos)} manos · partidos {r.ganados} ganados, {r.perdidos} perdidos
                    {r.ganados + r.perdidos > 0 && ` (${porcentaje(r.ganados / (r.ganados + r.perdidos), 0)})`}
                  </div>
                </div>
              );
            })}
          </div>
          <div className="relative overflow-x-auto">
            <table className="w-full min-w-[34rem] text-left text-label">
              <caption className="sr-only">Últimos partidos</caption>
              <thead>
                <tr className="border-b border-line text-muted">
                  <th scope="col" className="px-4 py-2 font-normal">#</th>
                  <th scope="col" className="px-4 py-2 font-normal">Rival</th>
                  <th scope="col" className="px-4 py-2 font-normal">A</th>
                  <th scope="col" className="px-4 py-2 font-normal">Tanteador</th>
                  <th scope="col" className="px-4 py-2 font-normal">Resultado</th>
                  <th scope="col" className="px-4 py-2 font-normal">Fecha</th>
                </tr>
              </thead>
              <tbody>
                {datos.partidos.map((p) => (
                  <tr key={p.id} className="border-b border-line">
                    <td className="num px-4 py-2 text-muted">{p.id}</td>
                    <td className="px-4 py-2 text-ink">{nombrePolitica(p.rival, rivales)}</td>
                    <td className="num px-4 py-2 text-ink-2">{p.a_puntos}</td>
                    <td className="num px-4 py-2 text-ink">
                      {p.puntos_yo} a {p.puntos_rival}
                    </td>
                    <td className="px-4 py-2">
                      <span className={`tag ${ESTADO[p.estado]?.clase ?? ""}`}>{ESTADO[p.estado]?.texto ?? p.estado}</span>
                    </td>
                    <td className="num px-4 py-2 text-muted">{p.creado ? new Date(p.creado).toLocaleString("es-AR", { dateStyle: "short", timeStyle: "short" }) : "—"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </section>
  );
}
