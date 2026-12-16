import { Alert, Anchor, Badge, Button, Card, Group, Image, Modal, Stack, Text, Tooltip } from "@mantine/core";
import { IconDownload, IconExternalLink, IconShieldCheck } from "@tabler/icons-react";
import { useState } from "react";

import { data, ler } from "../api";
import { Hash } from "../componentes";

export interface Captura {
  id: number;
  operador_nome: string;
  url: string;
  titulo: string;
  nota: string;
  texto_selecionado: string;
  capturada_em: string;
  recebida_em: string;
  imagem_sha256: string;
  imagem_bytes: number;
  html_sha256: string;
  html_bytes: number;
  agente: string;
  hash_manifesto: string;
}

interface Conferencia {
  imagem: boolean;
  html: boolean;
  manifesto: boolean;
  integra: boolean;
}

const tamanho = (b: number) => (b > 1024 * 1024 ? `${(b / 1024 / 1024).toFixed(1)} MB` : `${Math.max(1, Math.round(b / 1024))} KB`);

export function Capturas({ capturas }: { capturas: Captura[] }) {
  const [ampliada, setAmpliada] = useState<Captura | null>(null);

  if (!capturas.length) {
    return (
      <Text size="sm" c="dimmed" ta="center" py="lg">
        Nenhuma captura. Com a extensão Panthera Lynx, abra a página no navegador, escolha este alvo e clique em Capturar.
      </Text>
    );
  }

  return (
    <Stack gap="md">
      {capturas.map((c) => <Cartao key={c.id} c={c} aoAmpliar={() => setAmpliada(c)} />)}
      <Modal opened={!!ampliada} onClose={() => setAmpliada(null)} size="90%" title={ampliada?.titulo || ampliada?.url}>
        {ampliada && <Image src={`/api/capturas/${ampliada.id}/imagem`} alt={`Captura ${ampliada.id}`} />}
      </Modal>
    </Stack>
  );
}

function Cartao({ c, aoAmpliar }: { c: Captura; aoAmpliar: () => void }) {
  const [conferencia, setConferencia] = useState<Conferencia | null>(null);
  const conferir = async () => setConferencia(await ler<Conferencia>(`/api/capturas/${c.id}/conferir`));

  return (
    <Card p="sm">
      <Group align="flex-start" gap="md" wrap="nowrap">
        <button type="button" className="miniatura" onClick={aoAmpliar} aria-label="Ampliar o print">
          <img src={`/api/capturas/${c.id}/imagem`} alt="" loading="lazy" />
        </button>
        <Stack gap={4} style={{ flex: 1, minWidth: 0 }}>
          <Anchor href={/^https?:\/\//i.test(c.url) ? c.url : undefined} target="_blank" rel="noopener noreferrer" size="sm" c="rosa.3" lineClamp={1}>
            {c.titulo || c.url} <IconExternalLink size={12} />
          </Anchor>
          <Text size="xs" c="dimmed" className="mono" lineClamp={1}>{c.url}</Text>
          {c.nota && <Text size="sm">{c.nota}</Text>}
          {c.texto_selecionado && <Text size="sm" c="dark.1" fs="italic" lineClamp={3}>“{c.texto_selecionado}”</Text>}
          <Text size="xs" c="dimmed">
            {c.operador_nome}, capturada em <span className="numero">{data(c.capturada_em)}</span>, recebida em <span className="numero">{data(c.recebida_em)}</span>
          </Text>
          <Group gap="xs">
            <Text size="xs" c="dimmed">Selo</Text>
            <Hash valor={c.hash_manifesto} />
            <Tooltip label={`Print ${tamanho(c.imagem_bytes)}, HTML ${tamanho(c.html_bytes)}`}><Text size="xs" c="dimmed">{tamanho(c.imagem_bytes + c.html_bytes)}</Text></Tooltip>
          </Group>
          <Group gap="xs" mt={4}>
            <Button size="xs" component="a" href={`/api/capturas/${c.id}/html`} leftSection={<IconDownload size={12} />}>Baixar HTML</Button>
            <Button size="xs" leftSection={<IconShieldCheck size={12} />} onClick={conferir}>Conferir</Button>
            {conferencia && (
              conferencia.integra
                ? <Badge size="sm" color="teal" variant="light">Íntegra</Badge>
                : <Alert color="red" variant="light" p={4}><Text size="xs">Alterada: {[!conferencia.imagem && "print", !conferencia.html && "HTML", !conferencia.manifesto && "dados"].filter(Boolean).join(", ")}</Text></Alert>
            )}
          </Group>
        </Stack>
      </Group>
    </Card>
  );
}
