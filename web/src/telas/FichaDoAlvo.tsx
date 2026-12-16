import { Alert, Anchor, Badge, Button, Card, Checkbox, Divider, Drawer, Group, Loader, Stack, Table, Tabs, Text, Tooltip } from "@mantine/core";
import { IconExternalLink, IconPlayerPlay, IconTrash } from "@tabler/icons-react";
import { useCallback, useEffect, useMemo, useState, type ReactNode } from "react";

import { data, detalhe, enviar, ler } from "../api";
import { EtiquetaDeModo, Hash } from "../componentes";
import { BASES_LEGAIS } from "../tema";
import { ACOES, ROTULOS_IDENT, type Alvo, type Identificadores } from "./Alvos";
import type { Registro } from "./Auditoria";
import { BotaoDeRelatorio } from "../Relatorio";
import { AlertasDoAlvo } from "./Alertas";
import { Capturas, type Captura } from "./Capturas";
import { Grafo } from "./Grafo";
import { LinhaDoTempo } from "./LinhaDoTempo";

interface Coletor {
  nome: string;
  rotulo: string;
  descricao: string;
  modos: string[];
  precisa: string[];
  intervalo_continuo_h: number;
}

interface ContaLida {
  rede: string;
  conta: string;
  origem: "endereco" | "apelido";
  existe: boolean;
  publicacoes: number;
  aviso: string;
}

interface Coleta {
  id: number;
  coletor: string;
  estado: "pendente" | "em_andamento" | "concluida" | "falhou";
  pedida_em: string;
  pedida_por: number | null;
  terminada_em: string | null;
  resumo: { novos?: number; vistos_de_novo?: number; avisos?: string[]; incertos?: string[]; consultas_feitas?: number; consultas?: number; checagens?: number; descartados?: number; contas?: ContaLida[] };
  erro: string;
}

interface Achado {
  id: number;
  coletor: string;
  tipo: string;
  fonte: string;
  url: string;
  titulo: string;
  trecho: string;
  dados: {
    consulta?: string;
    apelido?: string;
    categoria?: string;
    rede?: string;
    conta?: string;
    origem?: "endereco" | "apelido";
    endereco_da_conta?: string;
    publicada_em?: string | null;
    midias?: string[];
    visualizacoes?: string;
  };
  hash_conteudo: string;
  primeira_vez: string;
  ultima_vez: string;
}

const REDES: Record<string, string> = { telegram: "Telegram", mastodon: "Mastodon", bluesky: "Bluesky" };

const ESTADOS: Record<Coleta["estado"], { texto: string; cor: string }> = {
  pendente: { texto: "Na fila", cor: "gray" },
  em_andamento: { texto: "Coletando", cor: "blue" },
  concluida: { texto: "Concluída", cor: "teal" },
  falhou: { texto: "Falhou", cor: "red" },
};

export function FichaDoAlvo({ id, aoFechar, aoApagar }: { id: number | null; aoFechar: () => void; aoApagar: () => void }) {
  const [alvo, setAlvo] = useState<Alvo | null>(null);
  const [aba, setAba] = useState<string | null>("resumo");
  const [coletas, setColetas] = useState<Coleta[]>([]);
  const [achados, setAchados] = useState<Achado[]>([]);
  const [historico, setHistorico] = useState<Registro[]>([]);
  const [capturas, setCapturas] = useState<Captura[]>([]);

  const recarregar = useCallback(async () => {
    if (id === null) return;
    const [c, a, h, cap] = await Promise.all([
      ler<Coleta[]>(`/api/alvos/${id}/coletas`),
      ler<Achado[]>(`/api/alvos/${id}/achados`),
      ler<Registro[]>(`/api/auditoria?alvo_id=${id}`),
      ler<Captura[]>(`/api/alvos/${id}/capturas`),
    ]);
    setCapturas(cap);
    setColetas(c);
    setAchados(a);
    setHistorico(h);
  }, [id]);

  useEffect(() => {
    setAlvo(null);
    setAba("resumo");
    setColetas([]);
    setAchados([]);
    setHistorico([]);
    setCapturas([]);
    if (id === null) return;
    // Abrir a ficha gera um registro de consulta: o resto vem depois, já com ele no histórico.
    ler<Alvo>(`/api/alvos/${id}`).then((a) => { setAlvo(a); return recarregar(); }).catch(() => undefined);
  }, [id, recarregar]);

  // Enquanto houver coleta na fila ou rodando, a ficha se atualiza sozinha.
  const rodando = coletas.some((c) => c.estado === "pendente" || c.estado === "em_andamento");
  useEffect(() => {
    if (!rodando) return;
    const t = window.setInterval(() => { recarregar().catch(() => undefined); }, 3000);
    return () => window.clearInterval(t);
  }, [rodando, recarregar]);

  return (
    <Drawer opened={id !== null} onClose={aoFechar} title={alvo?.nome ?? ""} size="xl">
      {alvo && (
        <Stack gap="md">
          <Group gap="sm">
            <EtiquetaDeModo modo={alvo.modo} />
            {alvo.monitoramento_continuo && <Badge size="sm" variant="light">Contínuo</Badge>}
            {rodando && <Group gap={6}><Loader size={12} color="rosa" /><Text size="xs" c="dimmed">Coletando</Text></Group>}
            <span style={{ marginLeft: "auto" }}><BotaoDeRelatorio alvoId={alvo.id} /></span>
          </Group>
          <Tabs value={aba} onChange={setAba}>
            <Tabs.List>
              <Tabs.Tab value="resumo">Resumo</Tabs.Tab>
              <Tabs.Tab value="achados">Achados <Text span size="xs" c="dimmed" className="numero">{achados.length}</Text></Tabs.Tab>
              <Tabs.Tab value="capturas">Capturas <Text span size="xs" c="dimmed" className="numero">{capturas.length}</Text></Tabs.Tab>
              <Tabs.Tab value="linha">Linha do tempo</Tabs.Tab>
              <Tabs.Tab value="grafo">Grafo</Tabs.Tab>
              <Tabs.Tab value="alertas">Alertas</Tabs.Tab>
              <Tabs.Tab value="coletas">Coletas</Tabs.Tab>
              <Tabs.Tab value="historico">Histórico</Tabs.Tab>
            </Tabs.List>
            <Tabs.Panel value="resumo" pt="md"><Resumo alvo={alvo} aoApagar={aoApagar} /></Tabs.Panel>
            <Tabs.Panel value="achados" pt="md"><Achados achados={achados} /></Tabs.Panel>
            <Tabs.Panel value="capturas" pt="md"><Capturas capturas={capturas} /></Tabs.Panel>
            <Tabs.Panel value="linha" pt="md">{aba === "linha" && <LinhaDoTempo key={achados.length + capturas.length} alvoId={alvo.id} />}</Tabs.Panel>
            <Tabs.Panel value="grafo" pt="md">{aba === "grafo" && <Grafo key={achados.length + capturas.length} alvoId={alvo.id} />}</Tabs.Panel>
            <Tabs.Panel value="alertas" pt="md">{aba === "alertas" && <AlertasDoAlvo key={coletas.length + (coletas[0]?.estado ?? "")} alvoId={alvo.id} modo={alvo.modo} />}</Tabs.Panel>
            <Tabs.Panel value="coletas" pt="md"><Coletas alvo={alvo} coletas={coletas} aoPedir={() => recarregar()} /></Tabs.Panel>
            <Tabs.Panel value="historico" pt="md"><Historico registros={historico} /></Tabs.Panel>
          </Tabs>
        </Stack>
      )}
    </Drawer>
  );
}

function Resumo({ alvo, aoApagar }: { alvo: Alvo; aoApagar: () => void }) {
  const [confirmar, setConfirmar] = useState(false);
  const apagar = async () => {
    const r = await enviar(`/api/alvos/${alvo.id}`, undefined, "DELETE");
    if (r.ok) aoApagar();
  };
  return (
    <Stack gap="md">
      <Campo rotulo="Finalidade">{alvo.finalidade}</Campo>
      <Campo rotulo="Base legal">{BASES_LEGAIS[alvo.base_legal]}</Campo>
      {alvo.evidencia_base_legal && <Campo rotulo="Evidência da base legal">{alvo.evidencia_base_legal}</Campo>}
      {(Object.keys(ROTULOS_IDENT) as (keyof Identificadores)[]).map((k) => alvo.identificadores[k]?.length ? (
        <Campo key={k} rotulo={ROTULOS_IDENT[k]}><span className="mono">{alvo.identificadores[k].join(", ")}</span></Campo>
      ) : null)}
      <Campo rotulo="Retenção">{alvo.retencao_dias} dias, apaga em {data(alvo.expira_em)}</Campo>
      <Group justify="flex-end">
        {confirmar ? (
          <>
            <Text size="sm">Apagar o alvo e tudo o que foi coletado?</Text>
            <Button variant="subtle" color="gray" onClick={() => setConfirmar(false)}>Cancelar</Button>
            <Button color="red" variant="filled" onClick={apagar}>Apagar</Button>
          </>
        ) : (
          <Button leftSection={<IconTrash size={14} />} onClick={() => setConfirmar(true)}>Apagar alvo</Button>
        )}
      </Group>
    </Stack>
  );
}

function Coletas({ alvo, coletas, aoPedir }: { alvo: Alvo; coletas: Coleta[]; aoPedir: () => void }) {
  const [coletores, setColetores] = useState<Coletor[]>([]);
  const [escolhidos, setEscolhidos] = useState<string[]>([]);
  const [erro, setErro] = useState<string | null>(null);
  const [enviando, setEnviando] = useState(false);

  useEffect(() => { ler<Coletor[]>("/api/coletores").then(setColetores).catch(() => undefined); }, []);

  const ident = alvo.identificadores as unknown as Record<string, string[]>;
  const disponivel = (c: Coletor) => c.modos.includes(alvo.modo) && (!c.precisa.length || c.precisa.some((p) => ident[p]?.length > 0));
  const faltando = (c: Coletor) => `Precisa de ${c.precisa.map((p) => ROTULOS_IDENT[p as keyof Identificadores]?.toLowerCase() ?? p).join(" ou ")} no cadastro.`;
  const automatico = (h: number) => (h % 24 === 0 ? (h === 24 ? "todo dia" : `a cada ${h / 24} dias`) : `a cada ${h} horas`);

  const coletar = async () => {
    setErro(null);
    setEnviando(true);
    const r = await enviar(`/api/alvos/${alvo.id}/coletas`, { coletores: escolhidos }).finally(() => setEnviando(false));
    if (!r.ok) { setErro(await detalhe(r)); return; }
    setEscolhidos([]);
    aoPedir();
  };

  return (
    <Stack gap="md">
      <Card>
        <Stack gap="sm">
          <Checkbox.Group value={escolhidos} onChange={setEscolhidos}>
            <Stack gap="xs">
              {coletores.map((c) => (
                <Checkbox
                  key={c.nome}
                  value={c.nome}
                  disabled={!disponivel(c)}
                  label={c.rotulo}
                  description={disponivel(c)
                    ? `${c.descricao}${alvo.monitoramento_continuo && c.intervalo_continuo_h ? ` Roda sozinho ${automatico(c.intervalo_continuo_h)}.` : ""}`
                    : faltando(c)}
                />
              ))}
            </Stack>
          </Checkbox.Group>
          {erro && <Alert color="red" variant="light" p="xs"><Text size="sm">{erro}</Text></Alert>}
          <Group justify="flex-end">
            <Button variant="filled" leftSection={<IconPlayerPlay size={14} />} disabled={!escolhidos.length} loading={enviando} onClick={coletar}>Coletar</Button>
          </Group>
        </Stack>
      </Card>

      <Table>
        <Table.Thead>
          <Table.Tr><Table.Th>Pedida</Table.Th><Table.Th>Coletor</Table.Th><Table.Th>Estado</Table.Th><Table.Th>Resultado</Table.Th></Table.Tr>
        </Table.Thead>
        <Table.Tbody>
          {coletas.map((c) => (
            <Table.Tr key={c.id}>
              <Table.Td className="numero">{data(c.pedida_em)}</Table.Td>
              <Table.Td>
                {coletores.find((x) => x.nome === c.coletor)?.rotulo ?? c.coletor}
                {c.pedida_por === null && <Text size="xs" c="dimmed">automática</Text>}
              </Table.Td>
              <Table.Td><Badge size="sm" variant="light" color={ESTADOS[c.estado].cor}>{ESTADOS[c.estado].texto}</Badge></Table.Td>
              <Table.Td><ResultadoDaColeta coleta={c} /></Table.Td>
            </Table.Tr>
          ))}
          {!coletas.length && <Table.Tr><Table.Td colSpan={4}><Text size="sm" c="dimmed" ta="center" py="md">Nenhuma coleta ainda.</Text></Table.Td></Table.Tr>}
        </Table.Tbody>
      </Table>
    </Stack>
  );
}

function ResultadoDaColeta({ coleta }: { coleta: Coleta }) {
  if (coleta.estado === "falhou") return <Text size="xs" c="red.4">{coleta.erro}</Text>;
  if (coleta.estado !== "concluida") return null;
  const r = coleta.resumo;
  const avisos = [...(r.avisos ?? []), ...(r.incertos?.length ? [`Sem resposta clara: ${r.incertos.join(", ")}`] : [])];
  return (
    <Stack gap={2}>
      <Text size="xs" className="numero">{r.novos ?? 0} novos, {r.vistos_de_novo ?? 0} vistos de novo</Text>
      {r.contas && r.contas.map((ct) => (
        <Text key={`${ct.rede}:${ct.conta}`} size="xs" c={ct.existe ? undefined : "dimmed"}>
          {REDES[ct.rede] ?? ct.rede} {ct.conta}: {ct.existe ? `${ct.publicacoes} publicações` : "não existe ou não é pública"}
          {ct.origem === "apelido" && " (pelo apelido)"}
        </Text>
      ))}
      {(r.descartados ?? 0) > 0 && (
        <Tooltip label="O buscador devolveu resultados que não respeitavam a consulta (outro site, sem o termo pedido).">
          <Text size="xs" c="dimmed" className="numero">{r.descartados} fora da consulta, descartados</Text>
        </Tooltip>
      )}
      {avisos.map((a) => <Text key={a} size="xs" c="yellow.5">{a}</Text>)}
    </Stack>
  );
}

function Achados({ achados }: { achados: Achado[] }) {
  const contas = achados.filter((a) => a.tipo === "conta");
  const porContaDeRede = useMemo(() => {
    const grupos = new Map<string, Achado[]>();
    for (const a of achados.filter((x) => x.tipo === "publicacao")) {
      const k = `${a.fonte}|${a.dados.conta ?? ""}`;
      grupos.set(k, [...(grupos.get(k) ?? []), a]);
    }
    const quando = (a: Achado) => a.dados.publicada_em ?? a.primeira_vez;
    return [...grupos.entries()].map(([k, itens]) => [k, itens.sort((x, y) => quando(y).localeCompare(quando(x)))] as const);
  }, [achados]);
  const porConsulta = useMemo(() => {
    const grupos = new Map<string, Achado[]>();
    for (const a of achados.filter((x) => x.tipo === "resultado_de_busca")) {
      const k = a.dados.consulta ?? "";
      grupos.set(k, [...(grupos.get(k) ?? []), a]);
    }
    return [...grupos.entries()];
  }, [achados]);

  if (!achados.length) return <Text size="sm" c="dimmed" ta="center" py="lg">Nada coletado ainda. Use a aba Coletas.</Text>;

  return (
    <Stack gap="lg">
      {contas.length > 0 && (
        <Stack gap="xs">
          <Divider label={`Contas encontradas (${contas.length})`} labelPosition="left" />
          <Table>
            <Table.Tbody>
              {contas.map((a) => (
                <Table.Tr key={a.id}>
                  <Table.Td>{a.fonte}</Table.Td>
                  <Table.Td><Text size="xs" c="dimmed">{a.dados.categoria}</Text></Table.Td>
                  <Table.Td><Link url={a.url}>@{a.dados.apelido}</Link></Table.Td>
                  <Table.Td><Visto a={a} /></Table.Td>
                </Table.Tr>
              ))}
            </Table.Tbody>
          </Table>
          <Text size="xs" c="dimmed">Conta com o mesmo apelido não é prova de que seja a mesma pessoa. Confira antes de concluir.</Text>
        </Stack>
      )}
      {porContaDeRede.map(([chave, itens]) => {
        const p = itens[0];
        return (
          <Stack key={chave} gap="xs">
            <Divider
              labelPosition="left"
              label={
                <Group gap={6}>
                  <Text size="xs">{p.fonte}</Text>
                  <Link url={p.dados.endereco_da_conta ?? p.url}><span className="mono">{p.dados.conta}</span></Link>
                  <Text size="xs" c="dimmed">({itens.length})</Text>
                  {p.dados.origem === "apelido" && (
                    <Tooltip label="Conta achada pelo apelido, não informada no cadastro. Confira se é mesmo do alvo.">
                      <Badge size="xs" variant="light" color="yellow">pelo apelido</Badge>
                    </Tooltip>
                  )}
                </Group>
              }
            />
            {itens.map((a) => (
              <Stack key={a.id} gap={2} pl="xs" style={{ borderLeft: "2px solid var(--mantine-color-dark-4)" }}>
                <Group gap="xs" justify="space-between" wrap="nowrap">
                  <Group gap={6}>
                    <Text size="xs" c="dimmed" className="numero">{a.dados.publicada_em ? data(a.dados.publicada_em) : "sem data"}</Text>
                    {a.dados.visualizacoes && <Text size="xs" c="dimmed">{a.dados.visualizacoes} visualizações</Text>}
                  </Group>
                  <Link url={a.url}>abrir</Link>
                </Group>
                {a.trecho && <Text size="sm" style={{ whiteSpace: "pre-wrap" }} lineClamp={8}>{a.trecho}</Text>}
                {!!a.dados.midias?.length && (
                  <Group gap={6}>{a.dados.midias.map((m, i) => <Link key={m} url={m}>mídia {i + 1}</Link>)}</Group>
                )}
              </Stack>
            ))}
          </Stack>
        );
      })}
      {porConsulta.map(([consulta, itens]) => (
        <Stack key={consulta} gap="xs">
          <Divider label={<span className="mono">{consulta}</span>} labelPosition="left" />
          {itens.map((a) => (
            <Stack key={a.id} gap={2}>
              <Group gap="xs" wrap="nowrap" justify="space-between">
                <Link url={a.url}>{a.titulo || a.url}</Link>
                <Visto a={a} />
              </Group>
              <Text size="xs" c="dimmed" className="mono" lineClamp={1}>{a.url}</Text>
              {a.trecho && <Text size="sm" c="dark.1">{a.trecho}</Text>}
            </Stack>
          ))}
        </Stack>
      ))}
    </Stack>
  );
}

function Link({ url, children }: { url: string; children: ReactNode }) {
  const seguro = /^https?:\/\//i.test(url);
  if (!seguro) return <Text size="sm">{children}</Text>;
  return (
    <Anchor href={url} target="_blank" rel="noopener noreferrer" size="sm" c="rosa.3">
      <Group gap={4} wrap="nowrap" component="span">{children}<IconExternalLink size={12} /></Group>
    </Anchor>
  );
}

function Visto({ a }: { a: Achado }) {
  return (
    <Tooltip label={<>Primeira vez: {data(a.primeira_vez)}<br />Última vez: {data(a.ultima_vez)}<br />Hash: {a.hash_conteudo}</>} multiline maw={420}>
      <Text size="xs" c="dimmed" className="numero" style={{ whiteSpace: "nowrap" }}>{data(a.ultima_vez)}</Text>
    </Tooltip>
  );
}

function Historico({ registros }: { registros: Registro[] }) {
  return (
    <Table>
      <Table.Tbody>
        {registros.map((h) => (
          <Table.Tr key={h.id}>
            <Table.Td className="numero">{data(h.quando)}</Table.Td>
            <Table.Td>{h.operador_nome}</Table.Td>
            <Table.Td>{ACOES[h.acao] ?? h.acao}</Table.Td>
            <Table.Td><Hash valor={h.hash} /></Table.Td>
          </Table.Tr>
        ))}
      </Table.Tbody>
    </Table>
  );
}

function Campo({ rotulo, children }: { rotulo: string; children: ReactNode }) {
  return (
    <Stack gap={2}>
      <Text size="xs" c="dimmed">{rotulo}</Text>
      <Text size="sm" style={{ whiteSpace: "pre-wrap" }}>{children}</Text>
    </Stack>
  );
}
