import { useCallback, useEffect, useState } from "react";

export interface Operador {
  id: number;
  nome: string;
  email: string;
}

export async function pedir(rota: string, opcoes?: RequestInit) {
  const r = await fetch(rota, { credentials: "same-origin", ...opcoes });
  if (r.status === 401 && rota !== "/api/entrar") {
    window.dispatchEvent(new Event("lynx:sem-sessao"));
    throw new Error("sem sessão");
  }
  return r;
}

export async function ler<T>(rota: string): Promise<T> {
  const r = await pedir(rota);
  if (!r.ok) throw new Error(await detalhe(r));
  return r.json();
}

export async function enviar(rota: string, corpo?: unknown, metodo = "POST") {
  return pedir(rota, {
    method: metodo,
    ...(corpo === undefined ? {} : { headers: { "Content-Type": "application/json" }, body: JSON.stringify(corpo) }),
  });
}

/** A API devolve texto em erros próprios e uma lista nos de validação: os dois viram uma frase. */
export async function detalhe(r: Response, padrao = "Não foi possível concluir. Tente de novo.") {
  const corpo = await r.json().catch(() => ({}));
  if (typeof corpo.detail === "string") return corpo.detail;
  if (Array.isArray(corpo.detail) && corpo.detail.length) {
    return corpo.detail.map((e: { msg?: string }) => (e.msg ?? "").replace(/^Value error, /, "")).filter(Boolean).join(" ") || padrao;
  }
  return padrao;
}

export function useDados<T>(rota: string) {
  const [dados, setDados] = useState<T | null>(null);
  const [erro, setErro] = useState<string | null>(null);
  const recarregar = useCallback(() => {
    setErro(null);
    ler<T>(rota).then(setDados, (e: Error) => setErro(e.message));
  }, [rota]);
  useEffect(recarregar, [recarregar]);
  return { dados, erro, recarregar };
}

const FORMATO = new Intl.DateTimeFormat("pt-BR", { dateStyle: "short", timeStyle: "short" });
export const data = (iso: string) => FORMATO.format(new Date(iso.endsWith("Z") || iso.includes("+") ? iso : `${iso}Z`));
