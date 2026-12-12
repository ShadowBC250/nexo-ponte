# SPDX-License-Identifier: GPL-3.0-or-later
"""Testes da ponte com um nexo-cli falso. Rodar: python -m unittest discover -s tests"""

import json
import os
import sys
import tempfile
import textwrap
import time
import unittest

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(AQUI))
import main as ponte_mod  # noqa: E402

FALSO = textwrap.dedent('''
    import json, os, signal, sys, time
    cfg = json.load(open(os.environ["FAKE_CFG"]))
    a = sys.argv[1:]
    def out(o): print(json.dumps(o), flush=True)
    if a[:1] == ["contrato"]:
        if cfg.get("antigo"):
            sys.exit(2)
        o = {"versao_contrato": 1, "nexo": "1.7.0"}
        if not cfg.get("sem_versoes"): o["recursos"] = ["atualizar", "versoes"] + ([] if cfg.get("sem_emuladores") else ["emuladores"])
        out(o)
    elif a[:1] == ["versoes-instaladas"]:
        out({"id": a[1], "atual": "v2", "versoes": [{"tag": "v2", "em_uso": True, "apagavel": False, "motivo": "em_uso"},
             {"tag": "v1", "em_uso": False, "apagavel": True, "motivo": None}]})
    elif a[:1] == ["usar-versao"]:
        out({"ok": True, "de": "v2", "para": a[2]})
    elif a[:1] == ["apagar-versoes"]:
        out({"ok": True, "apagadas": [t for t in a[2:-1] if t != "v2"], "bytes": 10,
             "recusadas": [{"tag": "v2", "motivo": "em_uso"}] if "v2" in a else []})
    elif a == ["emulados", "--json"]:
        try: escolha = open(cfg["escolha"]).read()
        except OSError: escolha = "emu-kytyps5"
        out({"versao_contrato": 1, "jogos": {"ps5-gta-vi": {"nome": "GTA VI", "sistema": "ps5", "emulador": escolha, "existe": True}},
             "emuladores": {"ps5": [{"id": i, "nome": i, "atual": "v1", "nova": None} for i in ("emu-kytyps5", "kytyps5-native---bc-250-helixsr-")]},
             "mapa": {"2310262928": "ps5-gta-vi"}})
    elif a[:1] == ["usar-emulador"]:
        if cfg.get("recusa"):
            out({"ok": False, "motivo": cfg["recusa"], "msg": "Recusado"})
            sys.exit(3 if cfg["recusa"] == "ocupado" else 1)
        open(cfg["escolha"], "w").write(a[2])
        out({"ok": True, "de": "emu-kytyps5", "para": a[2]})
    elif a[:2] == ["steam", "mapa"]:
        with open(cfg["contador"], "a") as f: f.write("x")
        out({"versao_contrato": 1, "mapa": {"3123456789": "tlg-pc", "2987654321": "longshot"}})
    elif a[:1] == ["estado"]:
        out({"versao_contrato": 1, "checado_em": cfg.get("checado_em", 1), "jogos": {"tlg-pc": {"nome": "T", "atual": "v1", "nova": "v2"}}})
    elif a[:1] == ["verificar"]:
        time.sleep(0.5)
        out({"versao_contrato": 1, "jogos": {}})
    elif a[:1] == ["atualizar"]:
        with open(cfg["contador_at"], "a") as f: f.write("x")
        i = a[1]
        def term(*_):
            out({"id": i, "fim": True, "ok": False, "motivo": "cancelado", "msg": "Cancelado"})
            sys.exit(4)
        if hasattr(signal, "SIGTERM"): signal.signal(signal.SIGTERM, term)
        if cfg.get("recusa"):
            out({"id": i, "fim": True, "ok": False, "motivo": cfg["recusa"], "msg": "Recusado"})
            sys.exit(1)
        out({"id": i, "etapa": "baixando", "pct": 42, "texto": "Baixando"})
        time.sleep(cfg.get("duracao", 1.0))
        out({"id": i, "fim": True, "ok": True, "de": "v1", "para": "v2", "msg": "Jogo atualizado"})
''')


def esperar(cond, limite=10.0):
    t = time.time()
    while time.time() - t < limite:
        if cond():
            return True
        time.sleep(0.05)
    return False


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.tmp.cleanup)
        self.home = os.path.join(self.tmp.name, "home")
        os.makedirs(self.home)
        self.script = os.path.join(self.tmp.name, "nexo_falso.py")
        with open(self.script, "w", encoding="utf-8") as f:
            f.write(FALSO)
        self.cfg = os.path.join(self.tmp.name, "cfg.json")
        self.contador = os.path.join(self.tmp.name, "mapa.cnt")
        self.contador_at = os.path.join(self.tmp.name, "atualizar.cnt")
        self.set_cfg()
        os.environ["FAKE_CFG"] = self.cfg
        self.addCleanup(os.environ.pop, "FAKE_CFG", None)

    def set_cfg(self, **kw):
        cfg = {"contador": self.contador, "contador_at": self.contador_at,
               "escolha": os.path.join(self.tmp.name, "escolha.txt")}
        cfg.update(kw)
        with open(self.cfg, "w") as f:
            json.dump(cfg, f)

    def ponte(self):
        p = ponte_mod.Ponte(home=self.home, cli=[sys.executable, self.script])
        p.marca_cli = b"nexo_falso"  # o falso se chama nexo_falso.py
        return p

    def contagem(self, arq):
        try:
            with open(arq) as f:
                return len(f.read())
        except OSError:
            return 0

    def esperar_fim(self, p, limite=10.0):
        esperar(lambda: p.progresso().get("fim"), limite)
        return p.progresso()


class TestDisponivel(Base):
    def test_ausente(self):
        vazio = os.path.join(self.tmp.name, "vazio")
        os.makedirs(vazio)
        p = ponte_mod.Ponte(home=self.home, path=vazio)
        self.assertEqual(p.disponivel(), {"disponivel": False, "motivo": "nexo_ausente"})

    def test_antigo(self):
        self.set_cfg(antigo=True)
        self.assertEqual(self.ponte().disponivel(), {"disponivel": False, "motivo": "nexo_antigo"})

    def test_ok(self):
        r = self.ponte().disponivel()
        self.assertTrue(r["disponivel"])
        self.assertEqual((r["versao_contrato"], r["nexo"]), (1, "1.7.0"))

    def test_atualizar_sem_nexo(self):
        self.set_cfg(antigo=True)
        self.assertEqual(self.ponte().atualizar("tlg-pc"), {"ok": False, "motivo": "nexo_antigo"})


class TestLeitura(Base):
    def test_mapa_appid_string_e_cache(self):
        p = self.ponte()
        m = p.mapa()
        self.assertEqual(m["3123456789"], "tlg-pc")
        self.assertTrue(int("3123456789") > 2 ** 31)
        self.assertTrue(all(isinstance(k, str) for k in m))
        p.mapa()
        self.assertEqual(self.contagem(self.contador), 1)  # segunda veio do cache
        p._mapa_cache = (time.time() - 61, p._mapa_cache[1])
        p.mapa()
        self.assertEqual(self.contagem(self.contador), 2)

    def test_estado(self):
        self.assertEqual(self.ponte().estado()["jogos"]["tlg-pc"]["nova"], "v2")

    def test_verificar_em_segundo_plano(self):
        p = self.ponte()
        self.assertEqual(p.verificar(), {"ok": True})
        self.assertEqual(p.verificar(), {"ok": True, "motivo": "em_andamento"})
        self.assertTrue(esperar(lambda: not p.verificando()["rodando"]))


class TestAtualizar(Base):
    def test_id_invalido(self):
        p = self.ponte()
        for ruim in ["", "A", "-x", "a b", "a;rm -rf /", "../x", "a" * 82, None, 5, "x\n"]:
            self.assertEqual(p.atualizar(ruim), {"ok": False, "motivo": "id_invalido"}, repr(ruim))
            self.assertEqual(p.cancelar(ruim), {"ok": False, "motivo": "id_invalido"}, repr(ruim))
        self.assertEqual(self.contagem(self.contador_at), 0)

    def test_idempotente_e_ocupado(self):
        self.set_cfg(duracao=1.5)
        p = self.ponte()
        r = p.atualizar("tlg-pc")
        self.assertTrue(r["ok"]) ; self.assertIn("tarefa", r)
        self.assertEqual(p.atualizar("tlg-pc"), {"ok": True, "motivo": "em_andamento"})
        self.assertEqual(p.atualizar("longshot"), {"ok": False, "motivo": "ocupado"})
        fim = self.esperar_fim(p)
        self.assertTrue(fim["ok"])
        self.assertEqual((fim["de"], fim["para"]), ("v1", "v2"))
        self.assertEqual(self.contagem(self.contador_at), 1)  # so um processo

    def test_recusa_imediata_e_tarefa_nova(self):
        self.set_cfg(recusa="jogo_aberto")
        p = self.ponte()
        r1 = p.atualizar("tlg-pc")
        self.assertEqual((r1["ok"], r1["motivo"]), (False, "jogo_aberto"))
        fim1 = self.esperar_fim(p)
        r2 = p.atualizar("tlg-pc")
        self.assertEqual(r2["motivo"], "jogo_aberto")
        fim2 = self.esperar_fim(p)
        # mesma falha, mas o evento muda a cada tarefa
        self.assertNotEqual(fim1["tarefa"], fim2["tarefa"])
        self.assertEqual(fim2["tarefa"], r2["tarefa"])

    def test_versoes(self):
        p = self.ponte()
        self.assertEqual(p.disponivel()["recursos"], ["atualizar", "versoes", "emuladores"])
        self.assertEqual(p.versoes("tlg-pc")["atual"], "v2")
        self.assertEqual(p.usar_versao("tlg-pc", "v1"), {"ok": True, "de": "v2", "para": "v1"})
        r = p.apagar_versoes("tlg-pc", ["v1", "v2"])
        self.assertEqual(r["apagadas"], ["v1"]); self.assertEqual(r["recusadas"][0]["motivo"], "em_uso")
        self.assertEqual(p.versoes("x;y")["motivo"], "id_invalido")
        self.assertEqual(p.usar_versao("tlg-pc", "v1; rm")["motivo"], "tag_invalida")
        self.assertEqual(p.apagar_versoes("tlg-pc", [])["motivo"], "tag_invalida")
        self.assertEqual(p.apagar_versoes("tlg-pc", "v1")["motivo"], "tag_invalida")

    def test_versoes_nexo_sem_recurso(self):
        self.set_cfg(sem_versoes=True)
        p = self.ponte()
        self.assertEqual(p.disponivel()["recursos"], ["atualizar"])
        self.assertEqual(p.versoes("tlg-pc"), {"ok": False, "motivo": "nexo_antigo"})

    def test_emulados_traz_a_escolha_nova_na_hora(self):
        p = self.ponte()
        antes = p.emulados()
        self.assertEqual(antes["jogos"]["ps5-gta-vi"]["emulador"], "emu-kytyps5")
        self.assertEqual(antes["mapa"], {"2310262928": "ps5-gta-vi"})
        novo = "kytyps5-native---bc-250-helixsr-"
        self.assertEqual(p.usar_emulador("ps5-gta-vi", novo), {"ok": True, "de": "emu-kytyps5", "para": novo})
        depois = p.emulados()
        self.assertEqual(depois["jogos"]["ps5-gta-vi"]["emulador"], novo)
        self.assertIn(novo, [e["id"] for e in depois["emuladores"]["ps5"]])

    def test_usar_emulador_valida_e_repassa_recusa(self):
        p = self.ponte()
        for ruim in ["", "A", "-x", "a b", "x;y", "../x", "a" * 82, None, 5, ["a"], "x\n"]:
            self.assertEqual(p.usar_emulador(ruim, "emu-kytyps5"), {"ok": False, "motivo": "id_invalido"}, repr(ruim))
            self.assertEqual(p.usar_emulador("ps5-gta-vi", ruim), {"ok": False, "motivo": "id_invalido"}, repr(ruim))
        for motivo in ("ocupado", "jogo_aberto", "nao_instalado", "desconhecido"):
            self.set_cfg(recusa=motivo)
            self.assertEqual(p.usar_emulador("ps5-gta-vi", "emu-kytyps5"), {"ok": False, "motivo": motivo, "msg": "Recusado"})

    def test_emulados_nexo_sem_recurso(self):
        self.set_cfg(sem_emuladores=True)
        p = self.ponte()
        self.assertEqual(p.emulados(), {"ok": False, "motivo": "nexo_antigo"})
        self.assertEqual(p.usar_emulador("ps5-gta-vi", "emu-kytyps5"), {"ok": False, "motivo": "nexo_antigo"})
        self.assertEqual(p.versoes("tlg-pc")["atual"], "v2")  # o recurso de antes segue valendo

    def test_progresso_vazio_e_do_arquivo(self):
        p = self.ponte()
        self.assertEqual(p.progresso(), {})
        # outro backend (recem-iniciado) le o que ficou no arquivo
        os.makedirs(p.dir_cache)
        with open(p.arq_progresso, "w", encoding="utf-8") as f:
            json.dump({"id": "tlg-pc", "fim": True, "ok": True, "msg": "ok", "_pid": 1}, f)
        p2 = self.ponte()
        self.assertEqual(p2.progresso(), {"id": "tlg-pc", "fim": True, "ok": True, "msg": "ok"})

    def test_acompanha_etapa(self):
        self.set_cfg(duracao=1.5)
        p = self.ponte()
        p.atualizar("tlg-pc")
        self.assertTrue(esperar(lambda: p.progresso().get("etapa") == "baixando"))
        self.assertEqual(p.progresso()["pct"], 42)
        self.esperar_fim(p)

    def test_retoma_apos_reinicio(self):
        self.set_cfg(duracao=1.5)
        p = self.ponte()
        p.atualizar("tlg-pc")
        self.assertTrue(esperar(lambda: p.progresso().get("etapa") == "baixando"))
        p2 = self.ponte()  # backend "reiniciado": sem memoria, so arquivo + pid
        self.assertEqual(p2.atualizar("tlg-pc"), {"ok": True, "motivo": "em_andamento"})
        self.assertTrue(self.esperar_fim(p2)["ok"])
        self.assertEqual(self.contagem(self.contador_at), 1)

    def test_processo_morto_sem_fim(self):
        p = self.ponte()
        os.makedirs(p.dir_cache)
        with open(p.arq_progresso, "w", encoding="utf-8") as f:
            json.dump({"id": "tlg-pc", "etapa": "baixando", "pct": 5, "_pid": 2 ** 22 + 12345}, f)
        fim = self.esperar_fim(p)
        self.assertTrue(fim["fim"])
        self.assertFalse(fim["ok"])

    @unittest.skipUnless(os.name == "posix", "cmdline via /proc so existe em POSIX")
    def test_pid_reaproveitado(self):
        p = self.ponte()
        meu = os.getpid()  # vivo, mas e o python dos testes, nao um nexo-cli atualizar
        p._cmdline = lambda pid: b"/usr/bin/outra-coisa\0--x\0"
        self.assertFalse(p._pid_e_nosso(meu))
        p._cmdline = lambda pid: b"python\0nexo_falso.py\0atualizar\0tlg-pc\0--json\0"
        self.assertTrue(p._pid_e_nosso(meu))
        p._cmdline = lambda pid: b"python\0nexo_falso.py\0estado\0"
        self.assertFalse(p._pid_e_nosso(meu))

    def test_pid_reaproveitado_resume_como_morto(self):
        # logica de _em_andamento com pid vivo que nao e o nosso (simulado)
        p = self.ponte()
        p._pid_e_nosso = lambda pid: False
        self.assertFalse(p._em_andamento({"id": "x", "_pid": os.getpid()}))
        p._pid_e_nosso = lambda pid: True
        self.assertTrue(p._em_andamento({"id": "x", "_pid": os.getpid()}))

    def test_cancelar(self):
        self.set_cfg(duracao=30)
        p = self.ponte()
        self.assertEqual(p.cancelar("tlg-pc"), {"ok": False, "motivo": "nao_esta_rodando"})
        p.atualizar("tlg-pc")
        self.assertTrue(esperar(lambda: p.progresso().get("etapa") == "baixando"))
        self.assertEqual(p.cancelar("longshot"), {"ok": False, "motivo": "nao_esta_rodando"})
        self.assertEqual(p.cancelar("tlg-pc"), {"ok": True})
        fim = self.esperar_fim(p)
        self.assertTrue(fim["fim"])
        self.assertFalse(fim["ok"])
        if os.name == "posix":  # no Windows nao existe SIGTERM "educado"
            self.assertEqual(fim.get("motivo"), "cancelado")


class TestChecagemAuto(Base):
    def verificar_chamado(self, p):
        chamadas = []
        p.verificar = lambda: chamadas.append(1) or {"ok": True}
        return chamadas

    def test_cache_velho_dispara_uma_vez(self):
        self.set_cfg(checado_em=0)
        p = self.ponte()
        chamadas = self.verificar_chamado(p)
        self.assertTrue(p.checar_auto())
        self.assertEqual(len(chamadas), 1)

    def test_cache_velho_mais_de_6h(self):
        self.set_cfg(checado_em=time.time() - 7 * 3600)
        p = self.ponte()
        chamadas = self.verificar_chamado(p)
        self.assertTrue(p.checar_auto())
        self.assertEqual(len(chamadas), 1)

    def test_cache_novo_nao_dispara(self):
        self.set_cfg(checado_em=time.time() - 3600)
        p = self.ponte()
        chamadas = self.verificar_chamado(p)
        self.assertFalse(p.checar_auto())
        self.assertEqual(chamadas, [])

    def test_ja_verificando_nao_duplica(self):
        self.set_cfg(checado_em=0)
        p = self.ponte()
        self.assertTrue(p.checar_auto())
        self.assertFalse(p.checar_auto())  # segunda: em_andamento
        self.assertTrue(esperar(lambda: not p.verificando()["rodando"]))


if __name__ == "__main__":
    unittest.main()
