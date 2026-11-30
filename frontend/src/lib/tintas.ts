// Los tokens de color de index.css en hex, para lo que no lee variables CSS:
// three.js, recharts y los lienzos. Si cambia la paleta, cambia acá y allá.

import { createContext, useContext } from "react";

export const TINTA = {
  fondo: "#030806",
  panel: "#050d08",
  tinta: "#8af7ad", // fósforo suave: el texto
  apagada: "#72c993",
  senal: "#5ff59a", // fósforo encendido: lo elegido
  duda: "#ffb238",
  pista: "#1d6a3b", // cobre bajo la máscara
  serigrafia: "#dce8d9",
} as const;

/** Serie categórica validada para fondo oscuro (dataviz): fósforo, azul, ámbar, magenta. */
export const SERIES_HEX = ["#2aa961", "#3a93d0", "#c4831c", "#c75a8d"];

/** Sección de aprendizaje por refuerzo: los mismos papeles en naranja flúor. */
export const TINTA_REFUERZO = {
  fondo: "#080503",
  panel: "#0d0805",
  tinta: "#ffcd98",
  apagada: "#e8aa77",
  senal: "#ffa64f",
  duda: "#7fd3e6", // acá la duda es cian: el ámbar se perdería en el naranja
  pista: "#6a3a1d",
  serigrafia: "#ebdfd5",
} as const;

/** Serie para la sección de refuerzo, validada con dataviz contra #0d0805: naranja, azul, verde, violeta. */
export const SERIES_HEX_REFUERZO = ["#d9782a", "#3a93d0", "#2aa961", "#b569c9"];

export type Tintas = { [K in keyof typeof TINTA]: string };

/** Paleta de la sección actual. Las vistas de RL envuelven su contenido con la naranja. */
export const ContextoTintas = createContext<{ tinta: Tintas; series: string[] }>({ tinta: TINTA, series: SERIES_HEX });
export const TINTAS_REFUERZO = { tinta: TINTA_REFUERZO, series: SERIES_HEX_REFUERZO };

export function useTintas() {
  return useContext(ContextoTintas);
}
