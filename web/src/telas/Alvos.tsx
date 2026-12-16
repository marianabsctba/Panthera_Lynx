import { Alert, Badge, Button, Card, Divider, Drawer, Group, Modal, NumberInput, SegmentedControl, Select, Stack, Switch, Table, TagsInput, Text, Textarea, TextInput } from "@mantine/core";
import { IconPlus, IconTrash } from "@tabler/icons-react";
import { useEffect, useState } from "react";

import { data, detalhe, enviar, ler, useDados } from "../api";
import { Cabecalho, EtiquetaDeModo, Hash } from "../componentes";
import { BASES_LEGAIS, MODOS, type BaseLegal, type Modo } from "../tema";
import type { Registro } from "./Auditoria";

interface Identificadores {
  apelidos: string[];
  dominios: string[];
  emails: string[];
  enderecos: string[];
}

export interface Alvo {
  id: number;
  modo: Modo;
  nome: string;
  identificadores: Identificadores;
  finalidade: string;
  base_legal: BaseLegal;
  evidencia_base_legal: string;
  monitoramento_continuo: boolean;
  retencao_dias: number;
  criado_em: string;
  expira_em: string;
}

const ROTULOS_IDENT: Record<keyof Identificadores, string> = { apelidos: "Apelidos", dominios: "Domínios", emails: "E-mails", enderecos: "Endereços públicos" };

export function Alvos() {
  const [filtro, setFiltro] = useState<"todos" | Modo>("todos");
  const { dados, erro, recarregar } = useDados<Alvo[]>(filtro === "todos" ? "/api/alvos" : `/api/alvos?modo=${filtro}`);
  const [novo, setNovo] = useState(false);
  const [aberto, setAberto] = useState<number | null>(null);

  return (
    <>
      <Cabecalho titulo="Alvos" ajuda="Quem está sob investigação, por quê e até quando.">
        <SegmentedControl
          size="xs"
          value={filtro}
          onChange={(v) => setFiltro(v as typeof filtro)}
          data={[{ value: "todos", label: "Todos" }, ...Object.entries(MODOS).map(([value, m]) => ({ value, label: m.texto }))]}
        />
        <Button variant="filled" leftSection={<IconPlus size={14} />} onClick={() => setNovo(true)}>Novo alvo</Button>
      </Cabecalho>

      {erro && <Alert color="red" variant="light" mb="md">{erro}</Alert>}

      <Card p={0}>
        <Table>
          <Table.Thead>
            <Table.Tr>
              <Table.Th>Nome</Table.Th>
              <Table.Th>Modo</Table.Th>
              <Table.Th>Base legal</Table.Th>
              <Table.Th>Contínuo</Table.Th>
              <Table.Th>Criado</Table.Th>
              <Table.Th>Apaga em</Table.Th>
            </Table.Tr>
          </Table.Thead>
          <Table.Tbody>
            {dados?.map((a) => (
              <Table.Tr key={a.id} className="linha-clicavel" tabIndex={0} onClick={() => setAberto(a.id)} onKeyDown={(e) => e.key === "Enter" && setAberto(a.id)}>
                <Table.Td>{a.nome}</Table.Td>
                <Table.Td><EtiquetaDeModo modo={a.modo} /></Table.Td>
                <Table.Td>{BASES_LEGAIS[a.base_legal]}</Table.Td>
                <Table.Td>{a.monitoramento_continuo ? "Sim" : "Não"}</Table.Td>
                <Table.Td className="numero">{data(a.criado_em)}</Table.Td>
                <Table.Td className="numero">{data(a.expira_em)}</Table.Td>
              </Table.Tr>
            ))}
            {dados && !dados.length && (
              <Table.Tr><Table.Td colSpan={6}><Text size="sm" c="dimmed" ta="center" py="lg">Nenhum alvo cadastrado.</Text></Table.Td></Table.Tr>
            )}
          </Table.Tbody>
        </Table>
      </Card>

      <NovoAlvo aberto={novo} aoFechar={() => setNovo(false)} aoCriar={() => { setNovo(false); recarregar(); }} />
      <FichaDoAlvo id={aberto} aoFechar={() => setAberto(null)} aoApagar={() => { setAberto(null); recarregar(); }} />
    </>
  );
}

const VAZIO = { modo: "organizacao" as Modo, nome: "", finalidade: "", base_legal: "legitimo_interesse" as BaseLegal, evidencia_base_legal: "", monitoramento_continuo: false, retencao_dias: 90 };
const IDENT_VAZIO: Identificadores = { apelidos: [], dominios: [], emails: [], enderecos: [] };

function NovoAlvo({ aberto, aoFechar, aoCriar }: { aberto: boolean; aoFechar: () => void; aoCriar: () => void }) {
  const [f, setF] = useState(VAZIO);
  const [ident, setIdent] = useState<Identificadores>(IDENT_VAZIO);
  const [erro, setErro] = useState<string | null>(null);
  const [enviando, setEnviando] = useState(false);

  useEffect(() => {
    if (aberto) { setF(VAZIO); setIdent(IDENT_VAZIO); setErro(null); }
  }, [aberto]);

  const pessoa = f.modo === "pessoa";
  const precisaEvidencia = pessoa || f.base_legal === "consentimento";
  const continuoBloqueado = pessoa && f.base_legal !== "consentimento";

  const salvar = async () => {
    setErro(null);
    setEnviando(true);
    const r = await enviar("/api/alvos", { ...f, monitoramento_continuo: continuoBloqueado ? false : f.monitoramento_continuo, identificadores: ident }).finally(() => setEnviando(false));
    if (!r.ok) { setErro(await detalhe(r)); return; }
    aoCriar();
  };

  return (
    <Modal opened={aberto} onClose={aoFechar} title="Novo alvo" size="lg">
      <Stack gap="sm">
        <SegmentedControl
          fullWidth
          value={f.modo}
          onChange={(v) => setF({ ...f, modo: v as Modo, base_legal: v === "pessoa" ? "consentimento" : f.base_legal })}
          data={Object.entries(MODOS).map(([value, m]) => ({ value, label: m.texto }))}
        />
        {pessoa && (
          <Alert color="gray" variant="light" p="xs">
            <Text size="xs">Pessoa física: só avaliação de exposição. Monitoramento contínuo exige consentimento, e o termo ou relatório de impacto precisa estar referenciado.</Text>
          </Alert>
        )}
        <TextInput label="Nome" value={f.nome} onChange={(e) => setF({ ...f, nome: e.currentTarget.value })} required />
        <Group grow align="flex-start">
          {(Object.keys(ROTULOS_IDENT) as (keyof Identificadores)[]).slice(0, 2).map((k) => (
            <TagsInput key={k} label={ROTULOS_IDENT[k]} value={ident[k]} onChange={(v) => setIdent({ ...ident, [k]: v })} placeholder="Enter para adicionar" />
          ))}
        </Group>
        <Group grow align="flex-start">
          {(Object.keys(ROTULOS_IDENT) as (keyof Identificadores)[]).slice(2).map((k) => (
            <TagsInput key={k} label={ROTULOS_IDENT[k]} value={ident[k]} onChange={(v) => setIdent({ ...ident, [k]: v })} placeholder="Enter para adicionar" />
          ))}
        </Group>
        <Textarea label="Finalidade" description="Por que este alvo está sendo investigado." autosize minRows={2} value={f.finalidade} onChange={(e) => setF({ ...f, finalidade: e.currentTarget.value })} required />
        <Select label="Base legal" data={Object.entries(BASES_LEGAIS).map(([value, label]) => ({ value, label }))} value={f.base_legal} onChange={(v) => v && setF({ ...f, base_legal: v as BaseLegal })} allowDeselect={false} />
        <Textarea
          label="Evidência da base legal"
          description="Onde está o termo de consentimento, o relatório de impacto ou o ofício."
          autosize
          minRows={2}
          value={f.evidencia_base_legal}
          onChange={(e) => setF({ ...f, evidencia_base_legal: e.currentTarget.value })}
          required={precisaEvidencia}
        />
        <Group grow align="flex-end">
          <NumberInput label="Retenção (dias)" min={1} max={365} value={f.retencao_dias} onChange={(v) => setF({ ...f, retencao_dias: Number(v) || 1 })} />
          <Switch
            label="Monitoramento contínuo"
            checked={!continuoBloqueado && f.monitoramento_continuo}
            disabled={continuoBloqueado}
            onChange={(e) => setF({ ...f, monitoramento_continuo: e.currentTarget.checked })}
            mb={8}
          />
        </Group>
        {erro && <Alert color="red" variant="light" p="xs"><Text size="sm">{erro}</Text></Alert>}
        <Group justify="flex-end" mt="xs">
          <Button variant="subtle" color="gray" onClick={aoFechar}>Cancelar</Button>
          <Button variant="filled" loading={enviando} onClick={salvar}>Cadastrar</Button>
        </Group>
      </Stack>
    </Modal>
  );
}

function FichaDoAlvo({ id, aoFechar, aoApagar }: { id: number | null; aoFechar: () => void; aoApagar: () => void }) {
  const [alvo, setAlvo] = useState<Alvo | null>(null);
  const [historico, setHistorico] = useState<Registro[]>([]);
  const [confirmar, setConfirmar] = useState(false);

  useEffect(() => {
    setAlvo(null);
    setHistorico([]);
    setConfirmar(false);
    if (id === null) return;
    // Abrir a ficha gera um registro de consulta: o histórico vem depois, já com ele.
    ler<Alvo>(`/api/alvos/${id}`).then((a) => {
      setAlvo(a);
      return ler<Registro[]>(`/api/auditoria?alvo_id=${id}`).then(setHistorico);
    }).catch(() => undefined);
  }, [id]);

  const apagar = async () => {
    const r = await enviar(`/api/alvos/${id}`, undefined, "DELETE");
    if (r.ok) aoApagar();
  };

  return (
    <Drawer opened={id !== null} onClose={aoFechar} title={alvo?.nome ?? ""}>
      {alvo && (
        <Stack gap="md">
          <Group gap="sm">
            <EtiquetaDeModo modo={alvo.modo} />
            {alvo.monitoramento_continuo && <Badge size="sm" variant="light">Contínuo</Badge>}
          </Group>
          <Campo rotulo="Finalidade">{alvo.finalidade}</Campo>
          <Campo rotulo="Base legal">{BASES_LEGAIS[alvo.base_legal]}</Campo>
          {alvo.evidencia_base_legal && <Campo rotulo="Evidência da base legal">{alvo.evidencia_base_legal}</Campo>}
          {(Object.keys(ROTULOS_IDENT) as (keyof Identificadores)[]).map((k) => alvo.identificadores[k]?.length ? (
            <Campo key={k} rotulo={ROTULOS_IDENT[k]}><span className="mono">{alvo.identificadores[k].join(", ")}</span></Campo>
          ) : null)}
          <Campo rotulo="Retenção">{alvo.retencao_dias} dias, apaga em {data(alvo.expira_em)}</Campo>

          <Divider label="Histórico" labelPosition="left" />
          <Table>
            <Table.Tbody>
              {historico.map((h) => (
                <Table.Tr key={h.id}>
                  <Table.Td className="numero">{data(h.quando)}</Table.Td>
                  <Table.Td>{h.operador_nome}</Table.Td>
                  <Table.Td>{ACOES[h.acao] ?? h.acao}</Table.Td>
                  <Table.Td><Hash valor={h.hash} /></Table.Td>
                </Table.Tr>
              ))}
            </Table.Tbody>
          </Table>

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
      )}
    </Drawer>
  );
}

function Campo({ rotulo, children }: { rotulo: string; children: React.ReactNode }) {
  return (
    <Stack gap={2}>
      <Text size="xs" c="dimmed">{rotulo}</Text>
      <Text size="sm" style={{ whiteSpace: "pre-wrap" }}>{children}</Text>
    </Stack>
  );
}

export const ACOES: Record<string, string> = {
  "alvo.criado": "Cadastrou o alvo",
  "alvo.consultado": "Abriu a ficha",
  "alvo.apagado": "Apagou o alvo",
  "alvo.apagado_por_retencao": "Apagado pelo prazo de retenção",
  "sessao.entrou": "Entrou",
  "sessao.falha": "Tentativa de entrada recusada",
  "operador.criado": "Operador criado",
};
