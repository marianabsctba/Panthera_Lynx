import { Alert, Button, CopyButton, Group, Modal, Stack, Text, TextInput } from "@mantine/core";
import { IconCopy, IconKey } from "@tabler/icons-react";
import { useEffect, useState } from "react";

import { data, enviar, ler } from "./api";

interface Estado {
  ativa: boolean;
  criada_em: string | null;
  usada_em: string | null;
}

export function ChaveDaExtensao({ aberta, aoFechar }: { aberta: boolean; aoFechar: () => void }) {
  const [estado, setEstado] = useState<Estado | null>(null);
  const [chave, setChave] = useState<string | null>(null);
  const [confirmar, setConfirmar] = useState(false);

  const carregar = () => ler<Estado>("/api/conta/chave-extensao").then(setEstado).catch(() => undefined);

  useEffect(() => {
    if (!aberta) return;
    setChave(null);
    setConfirmar(false);
    carregar();
  }, [aberta]);

  const gerar = async () => {
    const r = await enviar("/api/conta/chave-extensao");
    if (r.ok) {
      setChave((await r.json()).chave);
      setConfirmar(false);
      carregar();
    }
  };

  const revogar = async () => {
    await enviar("/api/conta/chave-extensao", undefined, "DELETE");
    setChave(null);
    carregar();
  };

  return (
    <Modal opened={aberta} onClose={aoFechar} title="Chave da extensão">
      <Stack gap="md">
        <Text size="sm" c="dimmed">A extensão de captura usa esta chave. Ela só lista alvos e envia capturas; não abre a console. Gerar outra revoga a atual.</Text>
        {estado && (
          estado.ativa
            ? <Text size="sm">Chave ativa desde {data(estado.criada_em!)}{estado.usada_em ? `, usada pela última vez em ${data(estado.usada_em)}` : ", ainda não usada"}.</Text>
            : <Text size="sm">Nenhuma chave ativa.</Text>
        )}
        {chave && (
          <Alert color="rosa" variant="light" p="sm">
            <Stack gap="xs">
              <Text size="sm">Copie agora: ela não aparece de novo.</Text>
              <Group gap="xs" wrap="nowrap">
                <TextInput value={chave} readOnly className="mono" style={{ flex: 1 }} onFocus={(e) => e.currentTarget.select()} />
                <CopyButton value={chave}>{({ copied, copy }) => <Button leftSection={<IconCopy size={14} />} onClick={copy}>{copied ? "Copiada" : "Copiar"}</Button>}</CopyButton>
              </Group>
            </Stack>
          </Alert>
        )}
        <Group justify="flex-end">
          {estado?.ativa && <Button variant="subtle" color="gray" onClick={revogar}>Revogar</Button>}
          {estado?.ativa && !confirmar && !chave
            ? <Button variant="filled" leftSection={<IconKey size={14} />} onClick={() => setConfirmar(true)}>Gerar outra</Button>
            : !chave && <Button variant="filled" leftSection={<IconKey size={14} />} onClick={gerar}>{confirmar ? "Gerar e revogar a atual" : "Gerar chave"}</Button>}
        </Group>
      </Stack>
    </Modal>
  );
}
