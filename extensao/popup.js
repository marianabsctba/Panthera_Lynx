// Captura assistida: só age na aba ativa, e só quando a pessoa clica em Capturar.
// Não navega, não clica, não rola a página e não lê nada em segundo plano.

const $ = (id) => document.getElementById(id);
const PADRAO = "http://127.0.0.1:8700";

function mostrar(texto, tipo) {
  const m = $("mensagem");
  m.hidden = !texto;
  m.textContent = texto || "";
  m.className = tipo || "";
}

async function config() {
  const { servidor = PADRAO, chave = "" } = await chrome.storage.local.get(["servidor", "chave"]);
  return { servidor: servidor.replace(/\/+$/, ""), chave };
}

async function pedir(caminho, opcoes = {}) {
  const { servidor, chave } = await config();
  const r = await fetch(servidor + caminho, {
    ...opcoes,
    headers: { ...(opcoes.headers || {}), Authorization: `Bearer ${chave}` },
    credentials: "omit",
  });
  if (!r.ok) {
    let detalhe = `Erro ${r.status}.`;
    try {
      const corpo = await r.json();
      if (typeof corpo.detail === "string") detalhe = corpo.detail;
      else if (Array.isArray(corpo.detail)) detalhe = corpo.detail.map((e) => String(e.msg || "").replace(/^Value error, /, "")).join(" ");
    } catch (_) { /* resposta sem JSON */ }
    const erro = new Error(detalhe);
    erro.status = r.status;
    throw erro;
  }
  return r.status === 204 ? null : r.json();
}

async function sha256(bytes) {
  const h = await crypto.subtle.digest("SHA-256", bytes);
  return [...new Uint8Array(h)].map((b) => b.toString(16).padStart(2, "0")).join("");
}

function base64ParaBytes(dataUrl) {
  const b64 = dataUrl.slice(dataUrl.indexOf(",") + 1);
  const bin = atob(b64);
  const bytes = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
  return bytes;
}

async function abaAtiva() {
  // O teste automatizado abre este popup como página e diz qual aba capturar em ?aba=.
  const indicada = new URLSearchParams(location.search).get("aba");
  if (indicada) return chrome.tabs.get(Number(indicada));
  const [aba] = await chrome.tabs.query({ active: true, currentWindow: true });
  return aba;
}

function telaDeConfig(conectado) {
  $("captura").hidden = true;
  $("config").hidden = false;
  $("abrir-config").hidden = true;
  $("desconectar").hidden = !conectado;
}

async function telaDeCaptura() {
  $("config").hidden = true;
  $("captura").hidden = false;
  $("abrir-config").hidden = false;

  const aba = await abaAtiva();
  $("pagina-titulo").textContent = aba?.title || "";
  $("pagina-url").textContent = aba?.url || "";
  const web = /^https?:\/\//i.test(aba?.url || "");
  $("capturar").disabled = !web;
  if (!web) mostrar("Só páginas http ou https podem ser capturadas.", "erro");

  const select = $("alvo");
  select.replaceChildren();
  const alvos = await pedir("/api/extensao/alvos");
  if (!alvos.length) {
    mostrar("Nenhum alvo cadastrado. Cadastre na console antes de capturar.", "erro");
    $("capturar").disabled = true;
    return;
  }
  const modos = { pessoa: "Pessoa", organizacao: "Organização", ator: "Ator de ameaça" };
  const { ultimoAlvo } = await chrome.storage.local.get("ultimoAlvo");
  for (const a of alvos) {
    const op = document.createElement("option");
    op.value = String(a.id);
    op.textContent = `${a.nome} (${modos[a.modo] || a.modo})`;
    select.append(op);
  }
  if (alvos.some((a) => String(a.id) === String(ultimoAlvo))) select.value = String(ultimoAlvo);
}

async function iniciar() {
  const { chave, servidor } = await config();
  $("servidor").value = servidor;
  if (!chave) return telaDeConfig(false);
  try {
    await telaDeCaptura();
  } catch (e) {
    telaDeConfig(true);
    mostrar(e.status === 401 ? "Chave inválida ou revogada. Gere outra na console." : `Não foi possível falar com o servidor: ${e.message}`, "erro");
  }
}

$("salvar").addEventListener("click", async () => {
  mostrar("");
  let servidor;
  try {
    servidor = new URL($("servidor").value.trim());
  } catch (_) {
    return mostrar("Endereço do servidor inválido.", "erro");
  }
  const local = ["127.0.0.1", "localhost"].includes(servidor.hostname);
  if (!local && servidor.protocol !== "https:") return mostrar("Fora do computador local, o servidor precisa ser https.", "erro");
  if (!local) {
    const ok = await chrome.permissions.request({ origins: [`${servidor.origin}/*`] });
    if (!ok) return mostrar("Sem permissão para falar com esse servidor.", "erro");
  }
  const chave = $("chave").value.trim();
  if (!chave.startsWith("lynx_ext_")) return mostrar("A chave começa com lynx_ext_.", "erro");
  await chrome.storage.local.set({ servidor: servidor.origin, chave });
  $("chave").value = "";
  iniciar();
});

$("desconectar").addEventListener("click", async () => {
  await chrome.storage.local.remove(["chave", "ultimoAlvo"]);
  mostrar("Chave apagada deste navegador.", "ok");
  telaDeConfig(false);
});

$("abrir-config").addEventListener("click", () => { mostrar(""); telaDeConfig(true); });

$("capturar").addEventListener("click", async () => {
  const botao = $("capturar");
  botao.disabled = true;
  mostrar("Capturando…");
  try {
    const aba = await abaAtiva();
    const capturadaEm = new Date().toISOString();
    const imagem = await chrome.tabs.captureVisibleTab(aba.windowId, { format: "png" });
    const [{ result: pagina }] = await chrome.scripting.executeScript({
      target: { tabId: aba.id },
      func: () => ({
        url: location.href,
        titulo: document.title,
        html: "<!DOCTYPE html>\n" + document.documentElement.outerHTML,
        selecao: String(window.getSelection() || ""),
      }),
    });
    const bytesDoHtml = new TextEncoder().encode(pagina.html);
    const alvoId = Number($("alvo").value);
    const resposta = await pedir("/api/extensao/capturas", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        alvo_id: alvoId,
        url: pagina.url,
        titulo: pagina.titulo.slice(0, 500),
        capturada_em: capturadaEm,
        nota: $("nota").value.trim(),
        texto_selecionado: pagina.selecao.slice(0, 20000),
        imagem_base64: imagem,
        html: pagina.html,
        imagem_sha256: await sha256(base64ParaBytes(imagem)),
        html_sha256: await sha256(bytesDoHtml),
        agente: navigator.userAgent.slice(0, 400),
      }),
    });
    await chrome.storage.local.set({ ultimoAlvo: alvoId });
    $("nota").value = "";
    mostrar(`Captura ${resposta.id} gravada. Selo: ${resposta.hash_manifesto}`, "ok");
  } catch (e) {
    mostrar(`Não gravou: ${e.message}`, "erro");
  } finally {
    botao.disabled = false;
  }
});

iniciar();
