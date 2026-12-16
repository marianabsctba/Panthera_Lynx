import { Alert, Button, FileButton, Group, Menu, Modal, Stack, Text } from "@mantine/core";
import { IconFileDescription, IconFileSearch, IconFileTypePdf, IconJson, IconTable } from "@tabler/icons-react";
import { useState } from "react";

import { data, detalhe, enviar, pedir } from "./api";
import { Hash } from "./componentes";

const FORMATOS = [
  { formato: "pdf", rotulo: "PDF para ler e imprimir", icone: IconFileTypePdf },
  { formato: "json", rotulo: "JSON com tudo", icone: IconJson },
  { formato: "csv", rotulo: "Planilhas CSV (ZIP)", icone: IconTable },
] as const;

/** Gera o relatório, baixa o arquivo e mostra os hashes que ficaram na auditoria. */
export function BotaoDeRelatorio({ alvoId }: { alvoId: number }) {
  const [gerando, setGerando] = useState<string | null>(null);
  const [feito, setFeito] = useState<{ nome: string; sha: string; dados: string } | null>(null);
  const [erro, setErro] = useState<string | null>(null);

  const gerar = async (formato: string) => {
    setGerando(formato);
    setErro(null);
    try {
      const r = await pedir(`/api/alvos/${alvoId}/relatorio?formato=${formato}`);
      if (!r.ok) throw new Error(await detalhe(r));
      const nome = /filename="([^"]+)"/.exec(r.headers.get("content-disposition") ?? "")?.[1] ?? `relatorio.${formato}`;
      const blob = await r.blob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = nome;
      a.click();
      window.setTimeout(() => URL.revokeObjectURL(url), 10_000);
      setFeito({ nome, sha: r.headers.get("x-lynx-sha256") ?? "", dados: r.headers.get("x-lynx-hash-dos-dados") ?? "" });
    } catch (e) {
      setErro((e as Error).message);
    } finally {
      setGerando(null);
    }
  };

  return (
    <>
      <Menu position="bottom-end" shadow="md">
        <Menu.Target>
          <Button size="xs" variant="default" leftSection={<IconFileDescription size={14} />} loading={!!gerando}>Relatório</Button>
        </Menu.Target>
        <Menu.Dropdown>
          {FORMATOS.map(({ formato, rotulo, icone: Icone }) => (
            <Menu.Item key={formato} fz="sm" leftSection={<Icone size={14} />} onClick={() => gerar(formato)}>{rotulo}</Menu.Item>
          ))}
        </Menu.Dropdown>
      </Menu>
      <Modal opened={!!feito || !!erro} onClose={() => { setFeito(null); setErro(null); }} title="Relatório" size="lg">
        {erro && <Alert color="red" variant="light">{erro}</Alert>}
        {feito && (
          <Stack gap="sm">
            <Text size="sm">Baixado como <span className="mono">{feito.nome}</span>. A geração ficou na auditoria com o hash do arquivo.</Text>
            <div>
              <Text size="xs" c="dimmed">SHA-256 do arquivo</Text>
              <Hash valor={feito.sha} />
            </div>
            <div>
              <Text size="xs" c="dimmed">Hash dos dados (o mesmo no PDF, no JSON e no CSV gerados do mesmo estado)</Text>
              <Hash valor={feito.dados} />
            </div>
            <Text size="xs" c="dimmed">Para conferir uma cópia mais tarde, use Conferir relatório na tela de auditoria.</Text>
          </Stack>
        )}
      </Modal>
    </>
  );
}

interface Resultado {
  encontrado: boolean;
  gerado_em?: string;
  gerado_por?: string;
  formato?: string;
  alvo_id?: number;
  alvo_nome?: string | null;
  hash_dos_dados?: string;
}

/** Lê o arquivo no navegador, calcula o SHA-256 e manda só o hash. O arquivo não sai do computador. */
export function ConferirRelatorio() {
  const [resultado, setResultado] = useState<(Resultado & { arquivo: string; sha: string }) | null>(null);
  const [lendo, setLendo] = useState(false);
  const [erro, setErro] = useState<string | null>(null);

  const conferir = async (arquivo: File | null) => {
    if (!arquivo) return;
    setLendo(true);
    setErro(null);
    try {
      const digest = await crypto.subtle.digest("SHA-256", await arquivo.arrayBuffer());
      const sha = [...new Uint8Array(digest)].map((b) => b.toString(16).padStart(2, "0")).join("");
      const r = await enviar("/api/relatorios/conferir", { sha256: sha });
      if (!r.ok) throw new Error(await detalhe(r));
      setResultado({ ...(await r.json()), arquivo: arquivo.name, sha });
    } catch (e) {
      setErro((e as Error).message);
    } finally {
      setLendo(false);
    }
  };

  return (
    <>
      <FileButton onChange={conferir} accept=".pdf,.json,.zip">
        {(props) => <Button {...props} variant="default" leftSection={<IconFileSearch size={14} />} loading={lendo}>Conferir relatório</Button>}
      </FileButton>
      <Modal opened={!!resultado || !!erro} onClose={() => { setResultado(null); setErro(null); }} title="Conferir relatório" size="lg">
        {erro && <Alert color="red" variant="light">{erro}</Alert>}
        {resultado && (
          <Stack gap="sm">
            <Group gap="xs"><Text size="sm">Arquivo</Text><Text size="sm" className="mono">{resultado.arquivo}</Text></Group>
            <div><Text size="xs" c="dimmed">SHA-256 calculado aqui no navegador</Text><Hash valor={resultado.sha} /></div>
            {resultado.encontrado ? (
              <Alert color="green" variant="light" title="Confere">
                Gerado pelo Lynx em {data(resultado.gerado_em!)} por {resultado.gerado_por}, formato {resultado.formato?.toUpperCase()}, alvo {resultado.alvo_id}
                {resultado.alvo_nome ? ` (${resultado.alvo_nome})` : " (já apagado)"}. O arquivo é idêntico ao que saiu daqui.
              </Alert>
            ) : (
              <Alert color="red" variant="light" title="Não confere">
                Nenhum relatório com esse hash foi gerado por este Lynx. O arquivo foi alterado depois de gerado ou veio de outro lugar.
              </Alert>
            )}
          </Stack>
        )}
      </Modal>
    </>
  );
}
