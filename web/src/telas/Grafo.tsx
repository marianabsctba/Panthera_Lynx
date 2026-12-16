import { ActionIcon, Alert, Anchor, Badge, Button, Checkbox, Divider, Group, Loader, Modal, Paper, ScrollArea, Stack, Text, TextInput, Tooltip } from "@mantine/core";
import { IconDownload, IconExternalLink, IconFocusCentered, IconMaximize, IconPhoto, IconRefresh, IconSearch } from "@tabler/icons-react";
import cytoscape, { type Core, type ElementDefinition } from "cytoscape";
import fcose from "cytoscape-fcose";
import { useEffect, useMemo, useRef, useState } from "react";

import { useDados } from "../api";

cytoscape.use(fcose);

interface No {
  id: string;
  tipo: string;
  rotulo: string;
  origem: string[];
  grau: number;
  url?: string;
  rede?: string;
  coletada?: boolean;
  ponte?: number;
  outros_alvos?: { id: number; nome: string }[];
}
interface Aresta {
  de: string;
  para: string;
  relacao: string;
  provas: string[];
  peso: number;
}
interface Cruzamento {
  alvo_id: number;
  nome: string;
  em_comum: string[];
  total: number;
}
export interface DadosDoGrafo {
  modo: string;
  nos: No[];
  arestas: Aresta[];
  cruzamentos: Cruzamento[];
  citacoes: number;
  cortados: number;
  regra: string;
}

const TIPOS: Record<string, { rotulo: string; forma: string }> = {
  alvo: { rotulo: "Alvo", forma: "star" },
  conta: { rotulo: "Conta", forma: "ellipse" },
  apelido: { rotulo: "Apelido", forma: "tag" },
  email: { rotulo: "E-mail", forma: "round-rectangle" },
  dominio: { rotulo: "Domínio", forma: "hexagon" },
  carteira_btc: { rotulo: "Carteira BTC", forma: "diamond" },
  carteira_eth: { rotulo: "Carteira ETH", forma: "diamond" },
  carteira_xmr: { rotulo: "Carteira XMR", forma: "diamond" },
  ip: { rotulo: "IP", forma: "triangle" },
};

// Três grupos, validados contra daltonismo no fundo escuro. A forma diz o tipo; a cor diz de onde veio.
const GRUPOS = {
  cadastro: { cor: "#ff33ae", rotulo: "Alvo e cadastro" },
  coleta: { cor: "#338ced", rotulo: "Coletado" },
  citacao: { cor: "#e76624", rotulo: "Citado nas publicações" },
} as const;
const grupo = (n: No): keyof typeof GRUPOS => (n.origem.includes("cadastro") ? "cadastro" : n.origem.includes("coleta") ? "coleta" : "citacao");
const encurtar = (s: string, n = 30) => (s.length > n ? `${s.slice(0, n - 1)}…` : s);

export function Grafo({ alvoId }: { alvoId: number }) {
  const { dados, erro, recarregar } = useDados<DadosDoGrafo>(`/api/alvos/${alvoId}/grafo`);
  const [aberto, setAberto] = useState(false);

  if (erro) return <Alert color="red">{erro}</Alert>;
  if (!dados) return <Loader size="sm" color="rosa" />;
  const porTipo = Object.entries(
    dados.nos.reduce<Record<string, number>>((acc, n) => ({ ...acc, [n.tipo]: (acc[n.tipo] ?? 0) + 1 }), {}),
  ).filter(([t]) => t !== "alvo");
  const pontes = dados.nos.filter((n) => n.ponte).sort((a, b) => (b.ponte ?? 0) - (a.ponte ?? 0));

  return (
    <Stack gap="md">
      {dados.regra && <Alert variant="light" color="gray">{dados.regra}</Alert>}
      <Group gap="xs">
        {porTipo.map(([t, n]) => (
          <Badge key={t} variant="default" size="lg" radius="sm">{TIPOS[t]?.rotulo ?? t} <span className="numero">{n}</span></Badge>
        ))}
        <Badge variant="default" size="lg" radius="sm">Ligações <span className="numero">{dados.arestas.length}</span></Badge>
      </Group>
      <Group>
        <Button leftSection={<IconMaximize size={16} />} onClick={() => setAberto(true)} disabled={dados.nos.length < 2}>Abrir o grafo</Button>
        <Button variant="default" leftSection={<IconRefresh size={16} />} onClick={recarregar}>Recalcular</Button>
        <Button variant="default" component="a" href={`/api/alvos/${alvoId}/grafo/exportar`} leftSection={<IconDownload size={16} />}>Exportar JSON</Button>
      </Group>
      {dados.cortados > 0 && <Text size="xs" c="dimmed">{dados.cortados} entidades com menos provas ficaram fora para o grafo continuar legível.</Text>}

      {dados.cruzamentos.length > 0 && (
        <Stack gap="xs">
          <Divider label="Em comum com outros alvos" labelPosition="left" />
          {dados.cruzamentos.map((c) => (
            <Paper key={c.alvo_id} p="xs" withBorder>
              <Group justify="space-between">
                <Text size="sm" fw={600}>{c.nome}</Text>
                <Text size="xs" c="dimmed">{c.total} em comum</Text>
              </Group>
              <Text size="xs" className="mono" c="dimmed" lineClamp={2}>{c.em_comum.map((i) => i.split(":").slice(1).join(":")).join(" · ")}</Text>
            </Paper>
          ))}
        </Stack>
      )}
      {pontes.length > 0 && (
        <Stack gap="xs">
          <Divider label="Pontes: aparecem em mais de uma conta" labelPosition="left" />
          {pontes.slice(0, 10).map((n) => (
            <Group key={n.id} gap="xs">
              <Badge size="xs" variant="light" color="gray">{TIPOS[n.tipo]?.rotulo ?? n.tipo}</Badge>
              <Text size="sm" className="mono">{n.rotulo}</Text>
              <Text size="xs" c="dimmed">{n.ponte} contas</Text>
            </Group>
          ))}
        </Stack>
      )}
      <Modal opened={aberto} onClose={() => setAberto(false)} fullScreen title="Grafo de vínculos" padding="sm">
        {aberto && <Tela dados={dados} alvoId={alvoId} />}
      </Modal>
    </Stack>
  );
}

function Tela({ dados, alvoId }: { dados: DadosDoGrafo; alvoId: number }) {
  const caixa = useRef<HTMLDivElement>(null);
  const cy = useRef<Core | null>(null);
  const [tiposVisiveis, setTiposVisiveis] = useState<string[]>(() => [...new Set(dados.nos.map((n) => n.tipo))]);
  const [busca, setBusca] = useState("");
  const [escolhido, setEscolhido] = useState<{ tipo: "no"; no: No } | { tipo: "aresta"; aresta: Aresta } | null>(null);
  const nos = useMemo(() => new Map(dados.nos.map((n) => [n.id, n])), [dados]);

  useEffect(() => {
    if (!caixa.current) return;
    const elementos: ElementDefinition[] = [
      ...dados.nos.map((n) => ({
        data: { id: n.id, rotulo: encurtar(n.rotulo), cor: GRUPOS[grupo(n)].cor, forma: TIPOS[n.tipo]?.forma ?? "ellipse", tamanho: n.tipo === "alvo" ? 44 : 16 + 5 * Math.sqrt(n.grau), ponte: n.ponte ? 1 : 0, cruza: n.outros_alvos?.length ? 1 : 0 },
      })),
      ...dados.arestas.map((a, i) => ({ data: { id: `a${i}`, source: a.de, target: a.para, peso: a.peso, relacao: a.relacao, indice: i } })),
    ];
    const c = cytoscape({
      container: caixa.current,
      elements: elementos,
      minZoom: 0.15,
      maxZoom: 3,
      wheelSensitivity: 0.3,
      style: [
        {
          selector: "node",
          style: {
            "background-color": "data(cor)",
            shape: "data(forma)" as never,
            width: "data(tamanho)",
            height: "data(tamanho)",
            label: "data(rotulo)",
            color: "#c6c6cb",
            "font-size": 10,
            "font-family": "Inter Variable, sans-serif",
            "text-valign": "bottom",
            "text-margin-y": 4,
            "text-outline-color": "#111114",
            "text-outline-width": 2,
            "border-color": "#111114",
            "border-width": 2,
          },
        },
        { selector: "node[ponte = 1]", style: { "border-color": "#ececee", "border-width": 3 } },
        { selector: "node[cruza = 1]", style: { "border-color": "#ececee", "border-width": 3, "border-style": "dashed" } },
        {
          selector: "edge",
          style: {
            width: "mapData(peso, 1, 10, 1, 4)",
            "line-color": "#4a4a52",
            "curve-style": "bezier",
            "target-arrow-shape": "triangle",
            "target-arrow-color": "#4a4a52",
            "arrow-scale": 0.7,
          },
        },
        { selector: "edge[relacao = 'pelo apelido'], edge[relacao = 'mesmo apelido']", style: { "line-style": "dashed" } },
        { selector: ".apagado", style: { opacity: 0.12 } },
        { selector: ".achado", style: { "border-color": "#ececee", "border-width": 4 } },
        { selector: "node:selected", style: { "border-color": "#ffffff", "border-width": 4 } },
        { selector: "edge:selected", style: { "line-color": "#ff80cc", "target-arrow-color": "#ff80cc", width: 4 } },
      ],
      layout: { name: "fcose", animate: false, randomize: true, nodeRepulsion: 9000, idealEdgeLength: 90, packComponents: true } as never,
    });
    c.on("tap", "node", (ev) => {
      const n = nos.get(ev.target.id());
      if (!n) return;
      setEscolhido({ tipo: "no", no: n });
      c.elements().addClass("apagado");
      ev.target.closedNeighborhood().removeClass("apagado");
    });
    c.on("tap", "edge", (ev) => {
      setEscolhido({ tipo: "aresta", aresta: dados.arestas[ev.target.data("indice")] });
      c.elements().addClass("apagado");
      ev.target.union(ev.target.connectedNodes()).removeClass("apagado");
    });
    c.on("tap", (ev) => {
      if (ev.target === c) {
        setEscolhido(null);
        c.elements().removeClass("apagado");
      }
    });
    cy.current = c;
    return () => c.destroy();
  }, [dados, nos]);

  useEffect(() => {
    const c = cy.current;
    if (!c) return;
    c.batch(() => {
      c.nodes().forEach((n) => {
        const no = nos.get(n.id());
        n.style("display", no && tiposVisiveis.includes(no.tipo) ? "element" : "none");
      });
    });
  }, [tiposVisiveis, nos]);

  useEffect(() => {
    const c = cy.current;
    if (!c) return;
    c.nodes().removeClass("achado");
    const termo = busca.trim().toLowerCase();
    if (termo.length < 2) return;
    const achados = c.nodes().filter((n) => (nos.get(n.id())?.rotulo ?? "").toLowerCase().includes(termo));
    achados.addClass("achado");
    if (achados.length) c.animate({ fit: { eles: achados, padding: 120 }, duration: 300 });
  }, [busca, nos]);

  const tipos = [...new Set(dados.nos.map((n) => n.tipo))];
  const baixarPng = () => {
    const png = cy.current?.png({ full: true, scale: 2, bg: "#111114" });
    if (!png) return;
    const a = document.createElement("a");
    a.href = png;
    a.download = `lynx-grafo-alvo-${alvoId}.png`;
    a.click();
  };
  const ligacoes = escolhido?.tipo === "no" ? dados.arestas.filter((a) => a.de === escolhido.no.id || a.para === escolhido.no.id) : [];

  return (
    <div className="tela-grafo">
      <Stack gap="sm" className="painel-grafo">
        <TextInput size="xs" placeholder="Procurar no grafo" leftSection={<IconSearch size={14} />} value={busca} onChange={(e) => setBusca(e.currentTarget.value)} />
        <Text size="xs" fw={600}>Tipos</Text>
        <Checkbox.Group value={tiposVisiveis} onChange={setTiposVisiveis}>
          <Stack gap={6}>
            {tipos.map((t) => (
              <Checkbox key={t} size="xs" value={t} label={`${TIPOS[t]?.rotulo ?? t} (${dados.nos.filter((n) => n.tipo === t).length})`} disabled={t === "alvo"} />
            ))}
          </Stack>
        </Checkbox.Group>
        <Divider />
        <Text size="xs" fw={600}>Cor: de onde veio</Text>
        {Object.values(GRUPOS).map((g) => (
          <Group key={g.rotulo} gap={8} wrap="nowrap">
            <span className="amostra-cor" style={{ background: g.cor }} />
            <Text size="xs">{g.rotulo}</Text>
          </Group>
        ))}
        <Text size="xs" fw={600} mt={4}>Forma: o tipo</Text>
        <Text size="xs" c="dimmed">Estrela alvo · círculo conta · hexágono domínio · losango carteira · triângulo IP · retângulo e-mail</Text>
        <Text size="xs" c="dimmed">Borda clara: ponte entre contas. Borda tracejada: aparece em outro alvo. Linha tracejada: ligação só pelo apelido.</Text>
        <Divider />
        <Group gap="xs">
          <Tooltip label="Enquadrar tudo"><ActionIcon variant="default" onClick={() => cy.current?.fit(undefined, 40)}><IconFocusCentered size={16} /></ActionIcon></Tooltip>
          <Tooltip label="Reorganizar"><ActionIcon variant="default" onClick={() => cy.current?.layout({ name: "fcose", animate: true, randomize: false } as never).run()}><IconRefresh size={16} /></ActionIcon></Tooltip>
          <Tooltip label="Baixar imagem"><ActionIcon variant="default" onClick={baixarPng}><IconPhoto size={16} /></ActionIcon></Tooltip>
          <Tooltip label="Exportar JSON com as provas"><ActionIcon variant="default" component="a" href={`/api/alvos/${alvoId}/grafo/exportar`}><IconDownload size={16} /></ActionIcon></Tooltip>
        </Group>
      </Stack>

      <div ref={caixa} className="caixa-grafo" role="img" aria-label={`Grafo com ${dados.nos.length} nós e ${dados.arestas.length} ligações`} />

      <ScrollArea className="detalhe-grafo">
        {!escolhido && <Text size="sm" c="dimmed">Clique num nó ou numa ligação para ver as provas.</Text>}
        {escolhido?.tipo === "no" && (
          <Stack gap="xs">
            <Badge variant="light" color="gray" w="fit-content">{TIPOS[escolhido.no.tipo]?.rotulo ?? escolhido.no.tipo}</Badge>
            <Text fw={600} className="mono" style={{ wordBreak: "break-all" }}>{escolhido.no.rotulo}</Text>
            {escolhido.no.url && <Externo url={escolhido.no.url}>abrir</Externo>}
            <Text size="xs" c="dimmed">Origem: {escolhido.no.origem.map((o) => ({ cadastro: "cadastro", coleta: "coleta", citacao: "citação" })[o] ?? o).join(", ")} · {escolhido.no.grau} ligações</Text>
            {escolhido.no.ponte && <Text size="xs">Aparece em {escolhido.no.ponte} contas diferentes do alvo.</Text>}
            {!!escolhido.no.outros_alvos?.length && (
              <Alert variant="light" color="yellow" p="xs">Também aparece em: {escolhido.no.outros_alvos.map((o) => o.nome).join(", ")}</Alert>
            )}
            <Divider label="Ligações" labelPosition="left" />
            {ligacoes.map((a, i) => <Ligacao key={i} a={a} nos={nos} />)}
          </Stack>
        )}
        {escolhido?.tipo === "aresta" && <Ligacao a={escolhido.aresta} nos={nos} />}
      </ScrollArea>
    </div>
  );
}

function Ligacao({ a, nos }: { a: Aresta; nos: Map<string, No> }) {
  return (
    <Stack gap={4} className="ligacao">
      <Text size="xs">
        <span className="mono">{encurtar(nos.get(a.de)?.rotulo ?? a.de, 26)}</span>
        <Text span c="dimmed" size="xs"> {a.relacao} </Text>
        <span className="mono">{encurtar(nos.get(a.para)?.rotulo ?? a.para, 26)}</span>
      </Text>
      {a.provas.length ? (
        a.provas.map((p) => <Externo key={p} url={p}>{encurtar(p.replace(/^https?:\/\//, ""), 48)}</Externo>)
      ) : (
        <Text size="xs" c="dimmed">Informado no cadastro.</Text>
      )}
      {a.peso > a.provas.length && a.provas.length > 0 && <Text size="xs" c="dimmed">{a.peso} ocorrências no total.</Text>}
    </Stack>
  );
}

function Externo({ url, children }: { url: string; children: React.ReactNode }) {
  if (!/^https?:\/\//i.test(url)) return <Text size="xs">{children}</Text>;
  return (
    <Anchor href={url} target="_blank" rel="noopener noreferrer" size="xs" c="rosa.3">
      <Group gap={3} component="span" wrap="nowrap">{children}<IconExternalLink size={11} /></Group>
    </Anchor>
  );
}
