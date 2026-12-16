import { AppShell, Avatar, Box, Burger, Center, Group, Loader, Menu, ScrollArea, Text, UnstyledButton } from "@mantine/core";
import { useDisclosure } from "@mantine/hooks";
import { IconBell, IconChevronDown, IconKey, IconListCheck, IconLogout, IconTarget, type Icon } from "@tabler/icons-react";
import { useCallback, useEffect, useState, type ComponentType } from "react";

import { enviar, ler, type Operador } from "./api";
import { ChaveDaExtensao } from "./ChaveDaExtensao";
import { Entrada } from "./Entrada";
import { Alertas } from "./telas/Alertas";
import { Alvos } from "./telas/Alvos";
import { Auditoria } from "./telas/Auditoria";

interface Item {
  id: string;
  rotulo: string;
  icone: Icon;
  tela: ComponentType;
}

const GRUPOS: { titulo: string; itens: Item[] }[] = [
  {
    titulo: "Investigação",
    itens: [
      { id: "alvos", rotulo: "Alvos", icone: IconTarget, tela: Alvos },
      { id: "alertas", rotulo: "Alertas", icone: IconBell, tela: Alertas },
    ],
  },
  { titulo: "Conformidade", itens: [{ id: "auditoria", rotulo: "Auditoria", icone: IconListCheck, tela: Auditoria }] },
];
const TELAS = GRUPOS.flatMap((g) => g.itens);

const vistaDoEndereco = () => window.location.hash.replace(/^#\/?/, "") || "alvos";

export function Aplicacao() {
  const [eu, setEu] = useState<Operador | null>(null);
  const [fase, setFase] = useState<"carregando" | "entrada" | "dentro">("carregando");
  const [vista, setVista] = useState(vistaDoEndereco);
  const [aberto, { toggle, close }] = useDisclosure();
  const [verChave, setVerChave] = useState(false);
  const [naoLidos, setNaoLidos] = useState(0);

  // Contador de alertas por ler: a cada 30 segundos e sempre que uma tela marca algo como lido.
  useEffect(() => {
    if (fase !== "dentro") return;
    const contar = () => ler<{ nao_lidos: number }>("/api/alertas/contagem").then((c) => setNaoLidos(c.nao_lidos), () => undefined);
    contar();
    const t = window.setInterval(contar, 30_000);
    window.addEventListener("lynx:alertas", contar);
    return () => {
      window.clearInterval(t);
      window.removeEventListener("lynx:alertas", contar);
    };
  }, [fase]);

  useEffect(() => {
    document.title = naoLidos ? `(${naoLidos}) Panthera Lynx` : "Panthera Lynx";
  }, [naoLidos]);

  const abrir = useCallback(() => {
    ler<Operador>("/api/eu").then(
      (o) => { setEu(o); setFase("dentro"); },
      () => setFase("entrada"),
    );
  }, []);

  useEffect(() => {
    abrir();
    const semSessao = () => { setEu(null); setFase("entrada"); };
    const voltar = () => setVista(vistaDoEndereco());
    window.addEventListener("lynx:sem-sessao", semSessao);
    window.addEventListener("hashchange", voltar);
    return () => {
      window.removeEventListener("lynx:sem-sessao", semSessao);
      window.removeEventListener("hashchange", voltar);
    };
  }, [abrir]);

  if (fase === "carregando") return <Center h="100%"><Loader color="gray" size="sm" /></Center>;
  if (fase === "entrada" || !eu) return <Entrada aoEntrar={abrir} />;

  const atual = TELAS.find((i) => i.id === vista) ?? TELAS[0];
  const Tela = atual.tela;

  const ir = (i: Item) => {
    window.location.hash = `/${i.id}`;
    setVista(i.id);
    close();
  };

  const sair = async () => {
    await enviar("/api/sair");
    setEu(null);
    setFase("entrada");
  };

  return (
    <AppShell header={{ height: 48 }} navbar={{ width: 224, breakpoint: "sm", collapsed: { mobile: !aberto } }} padding="lg">
      <AppShell.Header className="barra-metal">
        <Group h="100%" px="md" justify="space-between" wrap="nowrap">
          <Group gap="sm" wrap="nowrap">
            <Burger opened={aberto} onClick={toggle} hiddenFrom="sm" size="sm" aria-label="Abrir o menu" />
            <Avatar src="/estatico/pantera.webp" size={24} radius="sm" alt="" />
            <Text fw={600} size="sm">Panthera Lynx</Text>
          </Group>
          <Menu position="bottom-end" shadow="md">
            <Menu.Target>
              <UnstyledButton aria-label="Menu da conta">
                <Group gap={6} wrap="nowrap">
                  <Avatar size={24} radius="xl" color="dark" variant="filled" name={eu.nome} />
                  <Text size="sm" visibleFrom="sm">{eu.nome}</Text>
                  <IconChevronDown size={14} />
                </Group>
              </UnstyledButton>
            </Menu.Target>
            <Menu.Dropdown>
              <Menu.Item fz="sm" leftSection={<IconKey size={14} />} onClick={() => setVerChave(true)}>Chave da extensão</Menu.Item>
              <Menu.Divider />
              <Menu.Item fz="sm" leftSection={<IconLogout size={14} />} onClick={sair}>Sair</Menu.Item>
            </Menu.Dropdown>
          </Menu>
        </Group>
      </AppShell.Header>

      <AppShell.Navbar style={{ background: "var(--mantine-color-dark-7)", borderColor: "var(--lynx-borda)" }}>
        <ScrollArea style={{ flex: 1 }} px={8} pb={8} component="nav" aria-label="Seções">
          {GRUPOS.map((g) => (
            <Box key={g.titulo}>
              <div className="menu-grupo">{g.titulo}</div>
              {g.itens.map((i) => {
                const Icone = i.icone;
                return (
                  <button key={i.id} type="button" className="menu-item" aria-current={atual.id === i.id ? "page" : undefined} onClick={() => ir(i)}>
                    <Icone size={16} stroke={1.6} />
                    <span>{i.rotulo}</span>
                    {i.id === "alertas" && naoLidos > 0 && <span className="contador-menu numero">{naoLidos > 99 ? "99+" : naoLidos}</span>}
                  </button>
                );
              })}
            </Box>
          ))}
        </ScrollArea>
        <div className="assinatura">Powered by<b>Mariana BS</b></div>
      </AppShell.Navbar>

      <ChaveDaExtensao aberta={verChave} aoFechar={() => setVerChave(false)} />

      <AppShell.Main style={{ background: "var(--mantine-color-dark-8)" }}>
        <Box maw={1400} mx="auto"><Tela /></Box>
      </AppShell.Main>
    </AppShell>
  );
}
