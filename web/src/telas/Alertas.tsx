import { ActionIcon, Alert, Anchor, Badge, Button, Card, Group, Loader, SegmentedControl, Select, Stack, Text, TextInput, Tooltip } from "@mantine/core";
import { IconBell, IconCheck, IconChecks, IconExternalLink, IconPlus, IconTrash } from "@tabler/icons-react";
import { useState } from "react";

import { data, detalhe, enviar, useDados } from "../api";
import { Cabecalho } from "../componentes";
import type { Modo } from "../tema";
import { FichaDoAlvo } from "./FichaDoAlvo";

export interface Alerta {
  id: number;
  alvo_id: number;
  alvo_nome: string;
  coleta_id: number | null;
  tipo: string;
  titulo: string;
  itens: { texto: string; url: string; fonte?: string; outros_alvos?: string[]; vista_por_ultimo?: string }[];
  total: number;
  criado_em: string;
  lido_em: string | null;
  lido_por: string;
}

interface TipoDeAlerta {
  tipo: string;
  rotulo: string;
  descricao: string;
  parametro: boolean;
  pessoa: boolean;
}

interface Regra {
  id: number;
  tipo: string;
  parametro: string;
  criada_em: string;
}

export const avisarMudanca = () => window.dispatchEvent(new Event("lynx:alertas"));

export function Alertas() {
  const [filtro, setFiltro] = useState("nao_lidos");
  const { dados, erro, recarregar } = useDados<Alerta[]>(`/api/alertas${filtro === "nao_lidos" ? "?nao_lidos=true" : ""}`);
  const [aberto, setAberto] = useState<number | null>(null);
  const tipos = useDados<TipoDeAlerta[]>("/api/tipos-de-alerta").dados ?? [];

  const lerTodos = async () => {
    await enviar("/api/alertas/lidos");
    avisarMudanca();
    recarregar();
  };

  return (
    <>
      <Cabecalho titulo="Alertas" ajuda="O que as regras de cada alvo encontraram nas coletas, com as provas.">
        <SegmentedControl size="xs" value={filtro} onChange={setFiltro} data={[{ value: "nao_lidos", label: "Não lidos" }, { value: "todos", label: "Todos" }]} />
        <Button variant="default" leftSection={<IconChecks size={14} />} onClick={lerTodos} disabled={!dados?.some((a) => !a.lido_em)}>Marcar todos como lidos</Button>
      </Cabecalho>
      {erro && <Alert color="red" variant="light" mb="md">{erro}</Alert>}
      {!dados && !erro && <Loader size="sm" color="rosa" />}
      {dados && !dados.length && (
        <Card p="xl">
          <Stack align="center" gap="xs">
            <IconBell size={28} stroke={1.4} />
            <Text c="dimmed" size="sm">{filtro === "nao_lidos" ? "Nenhum alerta por ler." : "Nenhum alerta ainda."} As regras ficam na aba Alertas da ficha de cada alvo.</Text>
          </Stack>
        </Card>
      )}
      <Stack gap="sm">
        {dados?.map((a) => <CartaoDeAlerta key={a.id} alerta={a} tipos={tipos} aoMudar={recarregar} aoAbrirAlvo={() => setAberto(a.alvo_id)} />)}
      </Stack>
      <FichaDoAlvo id={aberto} aoFechar={() => setAberto(null)} aoApagar={() => { setAberto(null); recarregar(); }} />
    </>
  );
}

export function CartaoDeAlerta({ alerta, tipos, aoMudar, aoAbrirAlvo }: { alerta: Alerta; tipos: TipoDeAlerta[]; aoMudar: () => void; aoAbrirAlvo?: () => void }) {
  const [todos, setTodos] = useState(false);
  const tipo = tipos.find((t) => t.tipo === alerta.tipo);
  const lido = !!alerta.lido_em;
  const marcar = async () => {
    await enviar(`/api/alertas/${alerta.id}/lido`);
    avisarMudanca();
    aoMudar();
  };
  const itens = todos ? alerta.itens : alerta.itens.slice(0, 5);

  return (
    <Card p="md" className={lido ? "alerta-lido" : "alerta-novo"}>
      <Group justify="space-between" align="flex-start" wrap="wrap" gap="xs">
        <Stack gap={4} style={{ minWidth: 0, flex: "1 1 260px" }}>
          <Group gap="xs">
            {!lido && <span className="ponto-novo" aria-label="Não lido" />}
            <Badge size="sm" variant="light" color="gray">{tipo?.rotulo ?? alerta.tipo}</Badge>
            {aoAbrirAlvo ? (
              <Anchor size="sm" fw={600} onClick={aoAbrirAlvo}>{alerta.alvo_nome}</Anchor>
            ) : null}
            <Text size="xs" c="dimmed" className="numero">{data(alerta.criado_em)}</Text>
          </Group>
          <Text fw={600}>{alerta.titulo}</Text>
        </Stack>
        {lido ? (
          <Tooltip label={`Lido por ${alerta.lido_por} em ${data(alerta.lido_em!)}`}><Text size="xs" c="dimmed">Lido</Text></Tooltip>
        ) : (
          <Button size="compact-sm" variant="default" leftSection={<IconCheck size={14} />} onClick={marcar}>Marcar como lido</Button>
        )}
      </Group>
      <Stack gap={4} mt="sm">
        {itens.map((i, n) => (
          <Group key={n} gap="xs" wrap="nowrap" align="flex-start" className="item-alerta">
            <Text size="sm" style={{ flex: 1, minWidth: 0, whiteSpace: "pre-wrap" }} lineClamp={3}>{i.texto}</Text>
            {/^https?:\/\//i.test(i.url) && (
              <Anchor href={i.url} target="_blank" rel="noopener noreferrer" size="xs" c="rosa.3" style={{ flex: "none" }}>
                <Group gap={3} component="span" wrap="nowrap">prova <IconExternalLink size={11} /></Group>
              </Anchor>
            )}
          </Group>
        ))}
        {alerta.itens.length > 5 && (
          <Button size="compact-xs" variant="subtle" w="fit-content" onClick={() => setTodos(!todos)}>
            {todos ? "Mostrar menos" : `Mostrar os ${alerta.itens.length}`}
          </Button>
        )}
        {alerta.total > alerta.itens.length && <Text size="xs" c="dimmed">Mais {alerta.total - alerta.itens.length} itens não guardados no alerta; estão nos achados do alvo.</Text>}
      </Stack>
    </Card>
  );
}

export function AlertasDoAlvo({ alvoId, modo }: { alvoId: number; modo: Modo }) {
  const regras = useDados<Regra[]>(`/api/alvos/${alvoId}/regras`);
  const alertas = useDados<Alerta[]>(`/api/alertas?alvo_id=${alvoId}`);
  const tipos = useDados<TipoDeAlerta[]>("/api/tipos-de-alerta").dados ?? [];
  const [tipo, setTipo] = useState<string | null>("palavra_chave");
  const [termo, setTermo] = useState("");
  const [erro, setErro] = useState<string | null>(null);

  const disponiveis = tipos.filter((t) => modo !== "pessoa" || t.pessoa);
  const escolhido = tipos.find((t) => t.tipo === tipo);
  const jaTem = (t: TipoDeAlerta) => !t.parametro && regras.dados?.some((r) => r.tipo === t.tipo);

  const criar = async () => {
    setErro(null);
    const r = await enviar(`/api/alvos/${alvoId}/regras`, { tipo, parametro: termo });
    if (!r.ok) return setErro(await detalhe(r));
    setTermo("");
    regras.recarregar();
  };
  const apagar = async (id: number) => {
    await enviar(`/api/regras/${id}`, undefined, "DELETE");
    regras.recarregar();
  };

  return (
    <Stack gap="md">
      <Card p="md" withBorder>
        <Text fw={600} size="sm" mb={4}>Regras</Text>
        <Text size="xs" c="dimmed" mb="sm">
          Avaliadas ao fim de cada coleta. Entidade nova, conta nova e pico comparam com o que já foi coletado, então só começam a valer a partir da segunda coleta.
          {modo === "pessoa" && " Para pessoa, ficam de fora as regras que olhariam o que outras pessoas citam."}
        </Text>
        <Stack gap={6} mb="sm">
          {regras.dados?.length === 0 && <Text size="sm" c="dimmed">Nenhuma regra neste alvo.</Text>}
          {regras.dados?.map((r) => {
            const t = tipos.find((x) => x.tipo === r.tipo);
            return (
              <Group key={r.id} justify="space-between" wrap="nowrap" className="item-alerta">
                <Group gap="xs" wrap="nowrap" style={{ minWidth: 0 }}>
                  <Badge size="sm" variant="light" color="gray" style={{ flexShrink: 0, overflow: "visible" }}>{t?.rotulo ?? r.tipo}</Badge>
                  {r.parametro && <Text size="sm" className="mono">{r.parametro}</Text>}
                  {!r.parametro && t && <Text size="xs" c="dimmed" lineClamp={1}>{t.descricao}</Text>}
                </Group>
                <Tooltip label="Apagar regra">
                  <ActionIcon variant="subtle" color="gray" onClick={() => apagar(r.id)} aria-label="Apagar regra"><IconTrash size={14} /></ActionIcon>
                </Tooltip>
              </Group>
            );
          })}
        </Stack>
        <Group gap="xs" align="flex-end" wrap="wrap">
          <Select
            size="xs"
            label="Nova regra"
            w={210}
            data={disponiveis.map((t) => ({ value: t.tipo, label: t.rotulo, disabled: !!jaTem(t) }))}
            value={tipo}
            onChange={setTipo}
            allowDeselect={false}
          />
          {escolhido?.parametro && <TextInput size="xs" label="Termo" placeholder="ex.: vazamento" value={termo} onChange={(e) => setTermo(e.currentTarget.value)} w={200} onKeyDown={(e) => e.key === "Enter" && criar()} />}
          <Button size="xs" leftSection={<IconPlus size={14} />} onClick={criar} disabled={!tipo || (escolhido?.parametro && termo.trim().length < 2) || !!(escolhido && jaTem(escolhido))}>Adicionar</Button>
        </Group>
        {escolhido && <Text size="xs" c="dimmed" mt={6}>{escolhido.descricao}</Text>}
        {erro && <Alert color="red" variant="light" mt="sm">{erro}</Alert>}
      </Card>
      {alertas.dados?.map((a) => <CartaoDeAlerta key={a.id} alerta={a} tipos={tipos} aoMudar={alertas.recarregar} />)}
      {alertas.dados?.length === 0 && <Text size="sm" c="dimmed">Nenhum alerta neste alvo ainda.</Text>}
    </Stack>
  );
}
