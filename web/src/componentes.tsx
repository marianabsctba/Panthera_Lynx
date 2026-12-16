import { Group, Stack, Text, Title, Tooltip } from "@mantine/core";
import type { ReactNode } from "react";

import { MODOS, type Modo } from "./tema";

export function Cabecalho({ titulo, ajuda, children }: { titulo: string; ajuda: string; children?: ReactNode }) {
  return (
    <Group justify="space-between" align="flex-end" mb="lg" wrap="nowrap">
      <Stack gap={2}>
        <Title order={1}>{titulo}</Title>
        <Text size="sm" c="dimmed">{ajuda}</Text>
      </Stack>
      <Group gap="sm">{children}</Group>
    </Group>
  );
}

export function EtiquetaDeModo({ modo }: { modo: Modo }) {
  const m = MODOS[modo];
  return (
    <span className="etiqueta-modo" style={{ color: m.cor }}>
      <i style={{ background: m.cor }} />
      <Text span size="xs" c="dark.0">{m.texto}</Text>
    </span>
  );
}

export function Hash({ valor }: { valor: string }) {
  return (
    <Tooltip label={valor} multiline maw={360}>
      <Text span className="mono" c="dimmed">{valor.slice(0, 12)}…</Text>
    </Tooltip>
  );
}
