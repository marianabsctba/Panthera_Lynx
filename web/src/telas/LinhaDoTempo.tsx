import { Alert, Anchor, Badge, Button, Group, Loader, Paper, SegmentedControl, Select, Stack, Text, TextInput, Tooltip } from "@mantine/core";
import { IconExternalLink, IconSearch } from "@tabler/icons-react";
import { useMemo, useState } from "react";

import { useDados } from "../api";

interface Evento {
  quando: string;
  precisao: "publicada" | "vista" | "capturada";
  tipo: string;
  fonte: string;
  conta: string;
  titulo: string;
  trecho: string;
  url: string;
}

interface Estimativa {
  fuso: number | null;
  confianca: "alta" | "media" | "baixa" | "insuficiente";
  amostras: number;
  silencio_utc?: [number, number];
}

interface Padrao {
  disponivel: boolean;
  motivo?: string;
  horarios?: { quando: string; conta: string }[];
  estimativas?: Record<string, Estimativa>;
  contas?: string[];
}

const PRECISOES: Record<Evento["precisao"], { rotulo: string; ajuda: string }> = {
  publicada: { rotulo: "Publicada", ajuda: "Data que a própria rede mostra na publicação." },
  vista: { rotulo: "Vista", ajuda: "Primeira vez que o Lynx viu. Não diz quando aquilo surgiu." },
  capturada: { rotulo: "Capturada", ajuda: "Hora do navegador do operador na captura assistida." },
};
const CONFIANCA = { alta: "alta", media: "média", baixa: "baixa", insuficiente: "insuficiente" };
const DIAS = ["dom", "seg", "ter", "qua", "qui", "sex", "sáb"];
const POR_PAGINA = 100;

const fusoTexto = (f: number) => (f === 0 ? "UTC" : `UTC${f > 0 ? "+" : "−"}${Math.abs(f)}`);
const diaLocal = (iso: string) => new Date(iso).toLocaleDateString("sv-SE");

export function LinhaDoTempo({ alvoId }: { alvoId: number }) {
  const { dados, erro } = useDados<{ eventos: Evento[]; padrao: Padrao }>(`/api/alvos/${alvoId}/linha-do-tempo`);
  const [precisao, setPrecisao] = useState("todas");
  const [fonte, setFonte] = useState<string | null>(null);
  const [busca, setBusca] = useState("");
  const [dia, setDia] = useState<string | null>(null);
  const [limite, setLimite] = useState(POR_PAGINA);

  const fontes = useMemo(() => [...new Set((dados?.eventos ?? []).map((e) => e.fonte))].sort(), [dados]);
  const filtrados = useMemo(() => {
    const termo = busca.trim().toLowerCase();
    return (dados?.eventos ?? []).filter(
      (e) =>
        (precisao === "todas" || e.precisao === precisao) &&
        (!fonte || e.fonte === fonte) &&
        (!termo || `${e.titulo} ${e.trecho} ${e.conta} ${e.url}`.toLowerCase().includes(termo)),
    );
  }, [dados, precisao, fonte, busca]);
  const visiveis = useMemo(() => (dia ? filtrados.filter((e) => diaLocal(e.quando) === dia) : filtrados), [filtrados, dia]);

  if (erro) return <Alert color="red">{erro}</Alert>;
  if (!dados) return <Loader size="sm" color="rosa" />;
  if (!dados.eventos.length) return <Text c="dimmed" size="sm">Nada coletado ainda. Rode uma coleta ou faça uma captura.</Text>;

  return (
    <Stack gap="md">
      <Group gap="sm" wrap="wrap">
        <SegmentedControl
          size="xs"
          value={precisao}
          onChange={(v) => { setPrecisao(v); setLimite(POR_PAGINA); }}
          data={[{ value: "todas", label: "Todas" }, ...Object.entries(PRECISOES).map(([value, p]) => ({ value, label: p.rotulo }))]}
        />
        <Select size="xs" placeholder="Todas as fontes" data={fontes} value={fonte} onChange={setFonte} clearable w={180} />
        <TextInput size="xs" placeholder="Procurar no texto" leftSection={<IconSearch size={14} />} value={busca} onChange={(e) => setBusca(e.currentTarget.value)} w={220} />
      </Group>

      <Histograma eventos={filtrados} dia={dia} aoEscolher={(d) => { setDia(d === dia ? null : d); setLimite(POR_PAGINA); }} />
      <PadraoDeHorario padrao={dados.padrao} />

      <Group justify="space-between">
        <Text size="sm" c="dimmed">
          {visiveis.length} {visiveis.length === 1 ? "evento" : "eventos"}
          {dia && <> em {new Date(`${dia}T12:00`).toLocaleDateString("pt-BR")}</>}
        </Text>
        {dia && <Button size="compact-xs" variant="subtle" onClick={() => setDia(null)}>Ver todos os dias</Button>}
      </Group>
      <Stack gap={0}>
        {visiveis.slice(0, limite).map((e, i) => {
          const novoDia = i === 0 || diaLocal(visiveis[i - 1].quando) !== diaLocal(e.quando);
          return (
            <Stack key={`${e.url}-${i}`} gap={0}>
              {novoDia && (
                <Text size="xs" fw={600} c="dimmed" mt={i ? "md" : 0} mb={6} tt="uppercase">
                  {new Date(e.quando).toLocaleDateString("pt-BR", { weekday: "long", day: "2-digit", month: "long", year: "numeric" })}
                </Text>
              )}
              <ItemDaLinha e={e} />
            </Stack>
          );
        })}
      </Stack>
      {visiveis.length > limite && (
        <Button variant="default" size="xs" onClick={() => setLimite(limite + POR_PAGINA)}>Mostrar mais {Math.min(POR_PAGINA, visiveis.length - limite)}</Button>
      )}
    </Stack>
  );
}

function ItemDaLinha({ e }: { e: Evento }) {
  const p = PRECISOES[e.precisao];
  return (
    <Group gap="sm" align="flex-start" wrap="nowrap" className="evento-linha">
      <Text size="xs" c="dimmed" className="numero" w={44} pt={2}>
        {new Date(e.quando).toLocaleTimeString("pt-BR", { hour: "2-digit", minute: "2-digit" })}
      </Text>
      <span className={`ponto-linha ponto-${e.precisao}`} />
      <Stack gap={2} style={{ flex: 1, minWidth: 0 }}>
        <Group gap={6} wrap="wrap">
          <Text size="xs" fw={600}>{e.fonte}</Text>
          {e.conta && <Text size="xs" c="dimmed" className="mono">{e.conta}</Text>}
          <Tooltip label={p.ajuda}><Badge size="xs" variant="outline" color="gray">{p.rotulo}</Badge></Tooltip>
          <Anchor href={e.url} target="_blank" rel="noopener noreferrer" size="xs" c="rosa.3" ml="auto">
            <Group gap={3} component="span">abrir <IconExternalLink size={11} /></Group>
          </Anchor>
        </Group>
        {e.titulo && e.tipo !== "publicacao" && <Text size="sm" fw={500} lineClamp={1}>{e.titulo}</Text>}
        {e.trecho && <Text size="sm" style={{ whiteSpace: "pre-wrap" }} lineClamp={4}>{e.trecho}</Text>}
      </Stack>
    </Group>
  );
}

/** Eventos por dia. Uma série só, na cor da marca: clicar numa barra filtra a lista. */
function Histograma({ eventos, dia, aoEscolher }: { eventos: Evento[]; dia: string | null; aoEscolher: (d: string) => void }) {
  const [sobre, setSobre] = useState<{ dia: string; total: number; x: number } | null>(null);
  // Período longo vira barras por semana; a janela sempre termina no evento mais recente.
  const { dias, semanal } = useMemo(() => {
    if (!eventos.length) return { dias: [], semanal: false };
    const chaves = eventos.map((e) => diaLocal(e.quando)).sort();
    const primeiro = new Date(`${chaves[0]}T12:00`);
    const ultimo = new Date(`${chaves[chaves.length - 1]}T12:00`);
    const semanal = (ultimo.getTime() - primeiro.getTime()) / 86_400_000 > 120;
    const chaveDe = (k: string) => {
      if (!semanal) return k;
      const d = new Date(`${k}T12:00`);
      d.setDate(d.getDate() - ((d.getDay() + 6) % 7));
      return d.toLocaleDateString("sv-SE");
    };
    const contagem = new Map<string, number>();
    for (const k of chaves) contagem.set(chaveDe(k), (contagem.get(chaveDe(k)) ?? 0) + 1);
    const lista: { dia: string; total: number }[] = [];
    // Períodos sem nada entram com zero: o vazio também é informação.
    for (let d = new Date(`${chaveDe(chaves[chaves.length - 1])}T12:00`); lista.length < 160 && d >= new Date(`${chaveDe(chaves[0])}T00:00`); d.setDate(d.getDate() - (semanal ? 7 : 1))) {
      const k = d.toLocaleDateString("sv-SE");
      lista.unshift({ dia: k, total: contagem.get(k) ?? 0 });
    }
    return { dias: lista, semanal };
  }, [eventos]);
  if (dias.length < 2) return null;

  const L = 640, A = 110, base = A - 18;
  const max = Math.max(...dias.map((d) => d.total));
  const passo = L / dias.length;
  const largura = Math.max(1, Math.min(14, passo - 2));
  const rotulo = (k: string) => new Date(`${k}T12:00`).toLocaleDateString("pt-BR", { day: "2-digit", month: "short", year: "numeric" });

  return (
    <Paper p="sm" withBorder className="cartao-grafico">
      <Group justify="space-between" mb={4}>
        <Text size="xs" fw={600}>Eventos por {semanal ? "semana" : "dia"}</Text>
        <Text size="xs" c="dimmed">máximo {max} {semanal ? "numa semana" : "num dia"}{!semanal && " · clique numa barra para filtrar"}</Text>
      </Group>
      <div style={{ position: "relative" }}>
        <svg viewBox={`0 0 ${L} ${A}`} width="100%" role="img" aria-label={`Eventos por ${semanal ? "semana" : "dia"}, de ${rotulo(dias[0].dia)} a ${rotulo(dias[dias.length - 1].dia)}`} onMouseLeave={() => setSobre(null)}>
          <line x1={0} x2={L} y1={base + 0.5} y2={base + 0.5} stroke="var(--mantine-color-dark-4)" />
          {dias.map((d, i) => {
            const h = d.total ? Math.max(3, (d.total / max) * (base - 6)) : 0;
            const x = i * passo + (passo - largura) / 2;
            const escolhido = dia === d.dia;
            return (
              <g key={d.dia} onMouseEnter={() => setSobre({ ...d, x: ((i + 0.5) * passo) / L })} onClick={() => !semanal && d.total && aoEscolher(d.dia)} style={{ cursor: d.total && !semanal ? "pointer" : "default" }}>
                <rect x={i * passo} y={0} width={passo} height={base} fill="transparent" />
                {h > 0 && (
                  <path
                    d={`M${x},${base} v${-(h - 2)} q0,-2 2,-2 h${largura - 4} q2,0 2,2 v${h - 2} z`}
                    fill={escolhido || !dia ? "var(--mantine-color-rosa-5)" : "var(--mantine-color-rosa-9)"}
                    opacity={sobre && sobre.dia !== d.dia && !escolhido ? 0.75 : 1}
                  />
                )}
              </g>
            );
          })}
          <text x={0} y={A - 3} fontSize={10} fill="var(--mantine-color-dark-2)">{rotulo(dias[0].dia)}</text>
          <text x={L} y={A - 3} fontSize={10} textAnchor="end" fill="var(--mantine-color-dark-2)">{rotulo(dias[dias.length - 1].dia)}</text>
        </svg>
        {sobre && (
          <div className="dica-grafico" style={{ left: `${sobre.x * 100}%` }}>
            <b>{semanal ? "Semana de " : ""}{new Date(`${sobre.dia}T12:00`).toLocaleDateString("pt-BR", semanal ? { day: "2-digit", month: "short", year: "numeric" } : { weekday: "short", day: "2-digit", month: "short" })}</b>
            <span>{sobre.total} {sobre.total === 1 ? "evento" : "eventos"}</span>
          </div>
        )}
      </div>
    </Paper>
  );
}

/** Mapa de calor dia da semana × hora, só com datas de publicação. Uma cor, do fundo ao rosa. */
function PadraoDeHorario({ padrao }: { padrao: Padrao }) {
  const [conta, setConta] = useState<string | null>(padrao.contas?.[0] ?? null);
  const est = conta ? padrao.estimativas?.[conta] : undefined;
  const [fuso, setFuso] = useState<string>(String(est?.fuso ?? -3));
  const [sobre, setSobre] = useState<{ d: number; h: number; n: number } | null>(null);
  const grade = useMemo(() => {
    const g = Array.from({ length: 7 }, () => Array(24).fill(0) as number[]);
    for (const h of padrao.horarios ?? []) {
      if (h.conta !== conta) continue;
      const t = new Date(new Date(h.quando).getTime() + Number(fuso) * 3600_000);
      g[t.getUTCDay()][t.getUTCHours()] += 1;
    }
    return g;
  }, [padrao, fuso, conta]);
  const escolherConta = (c: string | null) => {
    if (!c) return;
    setConta(c);
    const f = padrao.estimativas?.[c]?.fuso;
    if (f !== null && f !== undefined) setFuso(String(f));
  };

  if (!padrao.disponivel) return <Alert variant="light" color="gray" title="Padrão de horário">{padrao.motivo}</Alert>;
  if (!padrao.horarios?.length || !conta || !est) return null;

  const max = Math.max(1, ...grade.flat());
  const C = 22, E = 34, T = 16;
  const opcoes = Array.from({ length: 27 }, (_, i) => i - 12).map((f) => ({ value: String(f), label: fusoTexto(f) + (f === est.fuso ? " (estimado)" : "") }));

  return (
    <Paper p="sm" withBorder className="cartao-grafico">
      <Group justify="space-between" mb="xs" wrap="wrap">
        <Text size="xs" fw={600}>Padrão de horário das publicações</Text>
        <Group gap="xs">
        <Select
          size="xs"
          w={230}
          data={(padrao.contas ?? []).map((c) => ({ value: c, label: `${c} (${padrao.estimativas?.[c]?.amostras ?? 0})` }))}
          value={conta}
          onChange={escolherConta}
          allowDeselect={false}
          aria-label="Conta"
        />
        <Select size="xs" w={170} data={opcoes} value={fuso} onChange={(v) => v && setFuso(v)} allowDeselect={false} aria-label="Fuso para mostrar o mapa" />
        </Group>
      </Group>
      <div style={{ position: "relative", overflowX: "auto" }}>
        <svg viewBox={`0 0 ${E + 24 * C} ${T + 7 * C}`} width="100%" style={{ minWidth: 420 }} role="img" aria-label="Publicações por dia da semana e hora" onMouseLeave={() => setSobre(null)}>
          {[0, 6, 12, 18].map((h) => (
            <text key={h} x={E + h * C + 2} y={11} fontSize={10} fill="var(--mantine-color-dark-2)">{h}h</text>
          ))}
          {grade.map((linha, d) => (
            <g key={d}>
              <text x={0} y={T + d * C + C / 2 + 4} fontSize={10} fill="var(--mantine-color-dark-2)">{DIAS[d]}</text>
              {linha.map((n, h) => (
                <rect
                  key={h}
                  x={E + h * C + 1}
                  y={T + d * C + 1}
                  width={C - 2}
                  height={C - 2}
                  rx={3}
                  fill={n ? "var(--mantine-color-rosa-5)" : "var(--mantine-color-dark-6)"}
                  fillOpacity={n ? 0.18 + 0.82 * (n / max) : 1}
                  stroke={sobre?.d === d && sobre.h === h ? "var(--mantine-color-dark-0)" : "none"}
                  onMouseEnter={() => setSobre({ d, h, n })}
                >
                  <title>{`${DIAS[d]} ${h}h: ${n}`}</title>
                </rect>
              ))}
            </g>
          ))}
        </svg>
        {sobre && (
          <div className="dica-grafico" style={{ left: `${((E + (sobre.h + 0.5) * C) / (E + 24 * C)) * 100}%`, top: -6 }}>
            <b>{DIAS[sobre.d]}, {sobre.h}h às {sobre.h + 1}h ({fusoTexto(Number(fuso))})</b>
            <span>{sobre.n} {sobre.n === 1 ? "publicação" : "publicações"}</span>
          </div>
        )}
      </div>
      <Text size="xs" c="dimmed" mt="xs">
        {est.confianca === "insuficiente"
          ? `Só ${est.amostras} publicações com data nesta conta: são precisas pelo menos 30 para estimar o fuso.`
          : `O silêncio entre ${est.silencio_utc?.[0]}h e ${est.silencio_utc?.[1]}h UTC sugere ${fusoTexto(est.fuso ?? 0)} (confiança ${CONFIANCA[est.confianca]}, ${est.amostras} publicações). É hipótese de trabalho: publicação agendada, equipe em vários fusos e turno noturno enganam a conta.`}
      </Text>
    </Paper>
  );
}
