import { Alert, Button, Card, Group, Table, Text } from "@mantine/core";
import { IconShieldCheck } from "@tabler/icons-react";
import { useState } from "react";

import { data, ler, useDados } from "../api";
import { Cabecalho, Hash } from "../componentes";
import { ConferirRelatorio } from "../Relatorio";
import { ACOES } from "./Alvos";

export interface Registro {
  id: number;
  quando: string;
  operador_nome: string;
  acao: string;
  alvo_id: number | null;
  detalhe: Record<string, unknown>;
  hash: string;
}

interface Conferencia {
  integra: boolean;
  registros: number;
  quebra_em: number | null;
}

export function Auditoria() {
  const { dados, erro } = useDados<Registro[]>("/api/auditoria");
  const [conferencia, setConferencia] = useState<Conferencia | null>(null);
  const [conferindo, setConferindo] = useState(false);

  const conferir = async () => {
    setConferindo(true);
    setConferencia(await ler<Conferencia>("/api/auditoria/conferir").finally(() => setConferindo(false)));
  };

  return (
    <>
      <Cabecalho titulo="Auditoria" ajuda="Tudo o que foi feito, por quem. Cada registro sela o anterior.">
        <ConferirRelatorio />
        <Button variant="filled" leftSection={<IconShieldCheck size={14} />} loading={conferindo} onClick={conferir}>Conferir selos</Button>
      </Cabecalho>

      {erro && <Alert color="red" variant="light" mb="md">{erro}</Alert>}
      {conferencia && (
        <Alert color={conferencia.integra ? "teal" : "red"} variant="light" mb="md" p="xs">
          <Text size="sm">
            {conferencia.integra
              ? `${conferencia.registros} registros conferidos, nenhum alterado.`
              : `Corrente quebrada no registro ${conferencia.quebra_em}: algo foi alterado ou apagado.`}
          </Text>
        </Alert>
      )}

      <Card p={0}>
        <Table>
          <Table.Thead>
            <Table.Tr>
              <Table.Th>Quando</Table.Th>
              <Table.Th>Quem</Table.Th>
              <Table.Th>O quê</Table.Th>
              <Table.Th>Alvo</Table.Th>
              <Table.Th>Selo</Table.Th>
            </Table.Tr>
          </Table.Thead>
          <Table.Tbody>
            {dados?.map((r) => (
              <Table.Tr key={r.id}>
                <Table.Td className="numero">{data(r.quando)}</Table.Td>
                <Table.Td>{r.operador_nome}</Table.Td>
                <Table.Td>{ACOES[r.acao] ?? r.acao}</Table.Td>
                <Table.Td className="numero">{r.alvo_id ?? ""}</Table.Td>
                <Table.Td><Group gap={4}><Hash valor={r.hash} /></Group></Table.Td>
              </Table.Tr>
            ))}
          </Table.Tbody>
        </Table>
      </Card>
    </>
  );
}
