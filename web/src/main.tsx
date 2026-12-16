import "@fontsource-variable/inter";
import "@mantine/core/styles.css";
import "./estilo.css";

import { MantineProvider } from "@mantine/core";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";

import { Aplicacao } from "./Aplicacao";
import { tema } from "./tema";

createRoot(document.getElementById("raiz")!).render(
  <StrictMode>
    <MantineProvider theme={tema} defaultColorScheme="dark" forceColorScheme="dark">
      <Aplicacao />
    </MantineProvider>
  </StrictMode>,
);
