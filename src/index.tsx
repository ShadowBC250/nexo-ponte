/*
 * nexo-ponte - painel minimo do Decky (GPL-3.0-or-later).
 * Mostra se o Nexo foi encontrado, deixa procurar atualizacoes e atualizar jogos.
 * Toda a logica fica em main.py; aqui so ha chamadas a ele.
 */
import {
  ButtonItem, PanelSection, PanelSectionRow, ProgressBarWithInfo, staticClasses,
} from "@decky/ui";
import { call, definePlugin } from "@decky/api";
import { useEffect, useState } from "react";

type Disp = { disponivel: boolean; versao_contrato?: number; nexo?: string; motivo?: string };
type Jogo = { nome?: string; atual?: string; nova?: string | null; falta_arquivo?: string | null; min_estimados?: number };
type Estado = { jogos?: Record<string, Jogo>; erro?: string };
type Prog = { id?: string; etapa?: string; pct?: number; texto?: string; fim?: boolean; ok?: boolean; msg?: string };

const MOTIVOS: Record<string, string> = {
  nexo_ausente: "Nexo não encontrado",
  nexo_antigo: "Nexo antigo: atualize o Nexo",
  ponte_antiga: "Este plugin é antigo: atualize o nexo-ponte",
  ocupado: "Já existe outra atualização em andamento",
  jogo_aberto: "Feche o jogo antes de atualizar",
};

const ponte = <T,>(fn: string, ...args: unknown[]) => call<unknown[], T>(fn, ...args);

function Painel() {
  const [disp, setDisp] = useState<Disp | null>(null);
  const [estado, setEstado] = useState<Estado>({});
  const [prog, setProg] = useState<Prog>({});
  const [verificando, setVerificando] = useState(false);
  const [aviso, setAviso] = useState("");

  const carregar = async () => {
    const d = await ponte<Disp>("disponivel");
    setDisp(d);
    if (d.disponivel) setEstado(await ponte<Estado>("estado"));
  };

  useEffect(() => { carregar().catch(() => setDisp({ disponivel: false, motivo: "nexo_ausente" })); }, []);

  // consulta o progresso a cada 1 s enquanto o painel esta aberto
  useEffect(() => {
    const t = setInterval(async () => {
      try {
        const p = await ponte<Prog>("progresso");
        setProg((antes) => {
          if (antes.id && !antes.fim && p.fim) carregar().catch(() => {});
          return p;
        });
        const v = await ponte<{ rodando: boolean }>("verificando");
        setVerificando((antes) => {
          if (antes && !v.rodando) carregar().catch(() => {});
          return v.rodando;
        });
      } catch { /* backend reiniciando */ }
    }, 1000);
    return () => clearInterval(t);
  }, []);

  const motivo = (m?: string) => (m && MOTIVOS[m]) || m || "falhou";
  const rodando = !!prog.id && !prog.fim;

  const verificar = async () => {
    const r = await ponte<{ ok: boolean; motivo?: string }>("verificar");
    setAviso(r.ok ? "" : motivo(r.motivo));
    setVerificando(r.ok);
  };
  const atualizar = async (id: string) => {
    const r = await ponte<{ ok: boolean; motivo?: string }>("atualizar", id);
    setAviso(r.ok ? "" : motivo(r.motivo));
  };

  const jogos = Object.entries(estado.jogos ?? {}).filter(([, j]) => j.nova);

  return (
    <>
      <PanelSection title="Nexo">
        <PanelSectionRow>
          <div>{disp === null ? "Procurando..." : disp.disponivel
            ? `Nexo encontrado, contrato v${disp.versao_contrato}${disp.nexo ? ` (Nexo ${disp.nexo})` : ""}`
            : `Nexo não encontrado${disp.motivo && disp.motivo !== "nexo_ausente" ? `: ${motivo(disp.motivo)}` : ""}`}</div>
        </PanelSectionRow>
        {disp?.disponivel && (
          <PanelSectionRow>
            <ButtonItem layout="below" disabled={verificando || rodando} onClick={verificar}>
              {verificando ? "Procurando..." : "Procurar atualizações"}
            </ButtonItem>
          </PanelSectionRow>
        )}
        {aviso && <PanelSectionRow><div>{aviso}</div></PanelSectionRow>}
      </PanelSection>

      {disp?.disponivel && (
        <PanelSection title="Jogos com atualização">
          {rodando && (
            <PanelSectionRow>
              <ProgressBarWithInfo label={prog.id} description={prog.texto ?? prog.etapa ?? ""}
                nProgress={prog.pct ?? 0} sOperationText={`${Math.floor(prog.pct ?? 0)}%`} />
              <ButtonItem layout="below" onClick={() => ponte("cancelar", prog.id)}>Cancelar</ButtonItem>
            </PanelSectionRow>
          )}
          {prog.fim && prog.id && (
            <PanelSectionRow><div>{prog.ok ? "Concluído" : "Não concluído"}: {prog.msg ?? ""}</div></PanelSectionRow>
          )}
          {jogos.length === 0 && <PanelSectionRow><div>Nenhum jogo com atualização.</div></PanelSectionRow>}
          {jogos.map(([id, j]) => (
            <PanelSectionRow key={id}>
              <ButtonItem layout="below" disabled={rodando || !!j.falta_arquivo}
                description={j.falta_arquivo ? `Falta: ${j.falta_arquivo} (escolha no Nexo)` : `${j.atual ?? "?"} → ${j.nova}`}
                onClick={() => atualizar(id)}>
                Atualizar {j.nome ?? id}
              </ButtonItem>
            </PanelSectionRow>
          ))}
        </PanelSection>
      )}
    </>
  );
}

export default definePlugin(() => ({
  name: "nexo-ponte",
  titleView: <div className={staticClasses.Title}>Nexo Ponte</div>,
  content: <Painel />,
  icon: (
    <svg viewBox="0 0 24 24" width="1em" height="1em" fill="currentColor">
      <path d="M3 17v-2h2v-3a7 7 0 0 1 14 0v3h2v2h-4v-5a5 5 0 0 0-10 0v5H3z" />
    </svg>
  ),
  onDismount() {},
}));
