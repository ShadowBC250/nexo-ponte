# SPDX-License-Identifier: GPL-3.0-or-later
"""nexo-ponte - backend do Decky Loader.

Repassa pedidos (do tema BCOS Temas ou do painel deste plugin) ao `nexo-cli`
do Nexo, seguindo o contrato versao 1 (docs/CONTRATO.md). So biblioteca padrao.

Regras:
- roda como o usuario do Decky; nunca usa sudo; nunca usa shell;
- `atualizar` e um processo separado (sessao propria). A saida dele vai para um
  arquivo, e uma thread le esse arquivo e grava o ultimo evento em
  ~/.cache/nexo-ponte/progresso.json. Se este backend reiniciar com o processo
  ainda vivo, a leitura continua pelo arquivo + pid salvo.
"""

import asyncio
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import threading
import time
import uuid

try:  # dentro do Decky
    import decky  # type: ignore
except ImportError:  # testes fora do Decky
    decky = None

VERSAO_CONTRATO = 1
ID_RE = re.compile(r"^[a-z0-9][a-z0-9._-]{0,80}$")
CACHE_MAPA_S = 60
TIMEOUT_CURTO = 15
TIMEOUT_CONTRATO = 10
TIMEOUT_LONGO = 600
TAG_RE = re.compile(r"^[A-Za-z0-9._+-]{1,120}$")
CAMPOS_PUBLICOS = ("id", "etapa", "pct", "texto", "fim", "ok", "msg", "de", "para", "motivo", "tarefa", "inicio")


def _agora() -> float:
    return time.time()


def _pid_vivo(pid) -> bool:
    if not isinstance(pid, int) or pid <= 0:
        return False
    if os.name == "nt":
        import ctypes
        k32 = ctypes.windll.kernel32  # type: ignore[attr-defined]
        h = k32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
        if not h:
            return False
        code = ctypes.c_ulong()
        ok = k32.GetExitCodeProcess(h, ctypes.byref(code))
        k32.CloseHandle(h)
        return bool(ok) and code.value == 259  # STILL_ACTIVE
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    # processo zumbi (filho nosso ja terminado) conta como morto
    try:
        with open(f"/proc/{pid}/stat", "rb") as f:
            return f.read().rsplit(b")", 1)[1].split()[0] != b"Z"
    except OSError:
        return True


def _ultimo_json(texto: str):
    """Ultima linha da saida que seja um objeto JSON."""
    for linha in reversed((texto or "").splitlines()):
        linha = linha.strip()
        if linha.startswith("{"):
            try:
                obj = json.loads(linha)
            except ValueError:
                continue
            if isinstance(obj, dict):
                return obj
    return None


class Ponte:
    """Logica da ponte, independente do Decky (facil de testar)."""

    def __init__(self, home=None, usuario=None, path=None, cli=None):
        self.home = home or os.path.expanduser("~")
        self.usuario = usuario
        self.path = path          # None = PATH do ambiente
        self.cli_fixo = cli       # lista de argumentos (so testes)
        self.dir_cache = os.path.join(self.home, ".cache", "nexo-ponte")
        self.arq_progresso = os.path.join(self.dir_cache, "progresso.json")
        self.arq_saida = os.path.join(self.dir_cache, "saida.jsonl")
        self._lock = threading.RLock()
        self._tail = None
        self._filho = None
        self._mapa_cache = (0.0, None)
        self._verificando = False
        self.marca_cli = b"nexo-cli"  # deve aparecer na cmdline do processo (so testes mudam)

    # ---- execucao como o usuario -------------------------------------------

    def _kwargs_usuario(self) -> dict:
        env = dict(os.environ)
        env["HOME"] = self.home
        kw = {"env": env}
        if os.name == "posix" and hasattr(os, "geteuid") and os.geteuid() == 0 and self.usuario:
            import pwd
            try:
                pw = pwd.getpwnam(self.usuario)
            except KeyError:
                return kw
            if pw.pw_uid != 0:
                run = f"/run/user/{pw.pw_uid}"
                env.update({"USER": self.usuario, "LOGNAME": self.usuario,
                            "XDG_RUNTIME_DIR": run,
                            "DBUS_SESSION_BUS_ADDRESS": f"unix:path={run}/bus"})
                kw.update({"user": pw.pw_uid, "group": pw.pw_gid})
        return kw

    def _dono(self, caminho: str) -> None:
        """Se rodando como root, devolve o arquivo ao usuario do Decky."""
        if os.name == "posix" and os.geteuid() == 0 and self.usuario:
            import pwd
            try:
                pw = pwd.getpwnam(self.usuario)
                os.chown(caminho, pw.pw_uid, pw.pw_gid)
            except (KeyError, OSError):
                pass

    def _garantir_cache(self) -> None:
        os.makedirs(self.dir_cache, exist_ok=True)
        self._dono(self.dir_cache)

    # ---- achar e rodar o nexo-cli ------------------------------------------

    def achar_cli(self):
        if self.cli_fixo:
            return list(self.cli_fixo)
        local = os.path.join(self.home, ".local", "bin", "nexo-cli")
        if os.path.isfile(local) and os.access(local, os.X_OK):
            return [local]
        achado = shutil.which("nexo-cli", path=self.path)
        return [achado] if achado else None

    def _rodar(self, args, timeout):
        """Roda o nexo-cli e devolve (codigo, stdout) ou (None, motivo)."""
        cli = self.achar_cli()
        if not cli:
            return None, "nexo_ausente"
        try:
            r = subprocess.run(cli + list(args), capture_output=True, timeout=timeout,
                               stdin=subprocess.DEVNULL, **self._kwargs_usuario())
        except subprocess.TimeoutExpired:
            return None, "tempo_esgotado"
        except OSError:
            return None, "nexo_ausente"
        return r.returncode, r.stdout.decode("utf-8", "replace")

    # ---- funcoes do contrato -----------------------------------------------

    def disponivel(self) -> dict:
        if not self.achar_cli():
            return {"disponivel": False, "motivo": "nexo_ausente"}
        cod, saida = self._rodar(["contrato"], TIMEOUT_CONTRATO)
        if cod is None and saida == "nexo_ausente":
            return {"disponivel": False, "motivo": "nexo_ausente"}
        obj = _ultimo_json(saida) if cod == 0 else None
        if not obj or not isinstance(obj.get("versao_contrato"), int) or obj["versao_contrato"] < VERSAO_CONTRATO:
            return {"disponivel": False, "motivo": "nexo_antigo"}
        if obj["versao_contrato"] > VERSAO_CONTRATO:
            return {"disponivel": False, "motivo": "ponte_antiga",
                    "versao_contrato": obj["versao_contrato"], "nexo": obj.get("nexo")}
        recursos = obj.get("recursos")
        if not isinstance(recursos, list):
            recursos = ["atualizar"]
        return {"disponivel": True, "versao_contrato": obj["versao_contrato"], "nexo": obj.get("nexo"),
                "recursos": [str(r) for r in recursos]}

    def mapa(self) -> dict:
        t, valor = self._mapa_cache
        if valor is not None and _agora() - t < CACHE_MAPA_S:
            return dict(valor)
        cod, saida = self._rodar(["steam", "mapa", "--json"], TIMEOUT_CURTO)
        obj = _ultimo_json(saida) if cod == 0 else None
        if not obj or not isinstance(obj.get("mapa"), dict):
            return {}
        valor = {str(k): str(v) for k, v in obj["mapa"].items()}
        self._mapa_cache = (_agora(), valor)
        return dict(valor)

    # ---- versões instaladas (contrato 1, recurso "versoes") ----------------

    def _cmd_versoes(self, args, timeout, recurso="versoes") -> dict:
        d = self.disponivel()
        if not d["disponivel"]:
            return {"ok": False, "motivo": d["motivo"]}
        if recurso not in d.get("recursos", []):
            return {"ok": False, "motivo": "nexo_antigo"}
        cod, saida = self._rodar(args, timeout)
        obj = _ultimo_json(saida) if cod is not None else None
        if not isinstance(obj, dict):
            return {"ok": False, "motivo": "erro", "msg": "Resposta inválida do Nexo."}
        return obj

    def versoes(self, id_) -> dict:
        if not isinstance(id_, str) or not ID_RE.fullmatch(id_):
            return {"ok": False, "motivo": "id_invalido"}
        return self._cmd_versoes(["versoes-instaladas", id_, "--json"], TIMEOUT_CURTO)

    def usar_versao(self, id_, tag) -> dict:
        if not isinstance(id_, str) or not ID_RE.fullmatch(id_):
            return {"ok": False, "motivo": "id_invalido"}
        if not isinstance(tag, str) or not TAG_RE.fullmatch(tag):
            return {"ok": False, "motivo": "tag_invalida"}
        r = self._cmd_versoes(["usar-versao", id_, tag, "--json"], TIMEOUT_LONGO)
        if r.get("ok"):
            # Voltou para uma versão antiga: procura de novo para o selo "Update" reaparecer.
            self._mapa_cache = (0, None)
            self.verificar()
        return r

    def apagar_versoes(self, id_, tags) -> dict:
        if not isinstance(id_, str) or not ID_RE.fullmatch(id_):
            return {"ok": False, "motivo": "id_invalido"}
        if (not isinstance(tags, list) or not tags or len(tags) > 50
                or not all(isinstance(t, str) and TAG_RE.fullmatch(t) for t in tags)):
            return {"ok": False, "motivo": "tag_invalida"}
        return self._cmd_versoes(["apagar-versoes", id_, *tags, "--json"], TIMEOUT_LONGO)

    # ---- jogos de emulador (contrato 1, recurso "emuladores") --------------

    def emulados(self) -> dict:
        # Sem cache de propósito: logo depois de usar_emulador() o tema precisa ver a escolha nova.
        return self._cmd_versoes(["emulados", "--json"], TIMEOUT_CURTO, "emuladores")

    def usar_emulador(self, jogo, emulador) -> dict:
        if not all(isinstance(i, str) and ID_RE.fullmatch(i) for i in (jogo, emulador)):
            return {"ok": False, "motivo": "id_invalido"}
        return self._cmd_versoes(["usar-emulador", jogo, emulador, "--json"], TIMEOUT_CURTO, "emuladores")

    def estado(self) -> dict:
        cod, saida = self._rodar(["estado", "--json"], TIMEOUT_CURTO)
        obj = _ultimo_json(saida) if cod == 0 else None
        if obj is None:
            return {"versao_contrato": VERSAO_CONTRATO, "jogos": {},
                    "erro": saida if cod is None else "estado_invalido"}
        return obj

    def verificar(self) -> dict:
        d = self.disponivel()
        if not d["disponivel"]:
            return {"ok": False, "motivo": d["motivo"]}
        with self._lock:
            if self._verificando:
                return {"ok": True, "motivo": "em_andamento"}
            self._verificando = True
        threading.Thread(target=self._verificar_thread, daemon=True).start()
        return {"ok": True}

    def verificando(self) -> dict:
        return {"rodando": self._verificando}

    def _verificar_thread(self) -> None:
        try:
            self._rodar(["verificar", "--json"], 300)
        finally:
            self._verificando = False

    # ---- progresso ---------------------------------------------------------

    def _ler_progresso(self) -> dict:
        try:
            with open(self.arq_progresso, "r", encoding="utf-8") as f:
                obj = json.load(f)
            return obj if isinstance(obj, dict) else {}
        except (OSError, ValueError):
            return {}

    def _gravar_progresso(self, obj: dict) -> None:
        self._garantir_cache()
        tmp = self.arq_progresso + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(obj, f, ensure_ascii=False)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, self.arq_progresso)
        self._dono(self.arq_progresso)

    def _cmdline(self, pid):
        """cmdline do processo (POSIX) ou None se nao der para ler."""
        try:
            with open(f"/proc/{pid}/cmdline", "rb") as f:
                return f.read()
        except OSError:
            return None

    def _pid_e_nosso(self, pid) -> bool:
        """Vivo E parece mesmo um `nexo-cli atualizar` (pid pode ter sido reaproveitado)."""
        if not _pid_vivo(pid):
            return False
        if os.name != "posix":
            return True
        cmd = self._cmdline(pid)
        if cmd is None:
            return os.path.isdir("/proc") is False  # sem /proc (nao Linux): nao da para checar
        return self.marca_cli in cmd and b"atualizar" in cmd

    def _em_andamento(self, prog: dict) -> bool:
        return bool(prog) and not prog.get("fim") and self._pid_e_nosso(prog.get("_pid"))

    # ---- checagem automatica -----------------------------------------------

    def checar_auto(self, idade_max_s: float = 6 * 3600) -> bool:
        """Dispara `verificar` em segundo plano se o cache estiver velho (>6 h ou 0)."""
        est = self.estado()
        if est.get("erro"):
            return False
        try:
            checado = float(est.get("checado_em") or 0)
        except (TypeError, ValueError):
            checado = 0
        if checado and _agora() - checado <= idade_max_s:
            return False
        r = self.verificar()
        return bool(r.get("ok")) and r.get("motivo") != "em_andamento"

    def progresso(self) -> dict:
        self._garantir_tail()
        prog = self._ler_progresso()
        return {k: prog[k] for k in CAMPOS_PUBLICOS if k in prog}

    def _garantir_tail(self) -> None:
        """Se ha tarefa sem fim e ninguem lendo a saida (backend reiniciou), retoma."""
        with self._lock:
            if self._tail is not None and self._tail.is_alive():
                return
            prog = self._ler_progresso()
            if prog and not prog.get("fim"):
                self._iniciar_tail(prog.get("id"), prog.get("_pid"))

    def _iniciar_tail(self, id_, pid) -> None:
        self._tail = threading.Thread(target=self._tail_loop, args=(id_, pid), daemon=True)
        self._tail.start()

    def _tail_loop(self, id_, pid) -> None:
        atual = self._ler_progresso()
        tarefa = atual.get("tarefa")
        inicio = atual.get("inicio")
        resto = b""
        pos = 0
        viu_fim = False
        morto_vezes = 0
        while True:
            try:
                with open(self.arq_saida, "rb") as f:
                    f.seek(pos)
                    dados = f.read()
                    pos += len(dados)
            except OSError:
                dados = b""
            if dados:
                resto += dados
                *linhas, resto = resto.split(b"\n")
                for bruta in linhas:
                    try:
                        ev = json.loads(bruta.decode("utf-8", "replace"))
                    except ValueError:
                        continue
                    if not isinstance(ev, dict):
                        continue
                    ev.setdefault("id", id_)
                    ev["_pid"] = pid
                    if tarefa:
                        ev["tarefa"], ev["inicio"] = tarefa, inicio
                    atual = ev
                    self._gravar_progresso(atual)
                    if ev.get("fim"):
                        viu_fim = True
                if viu_fim:
                    break
                continue
            filho = self._filho
            if filho is not None and filho.pid == pid:
                vivo = filho.poll() is None
            else:
                vivo = self._pid_e_nosso(pid)
            if not vivo:
                morto_vezes += 1
                if morto_vezes >= 2:  # uma volta extra para ler o que sobrou
                    break
            else:
                morto_vezes = 0
            time.sleep(0.2)
        filho = self._filho
        if filho is not None and filho.pid == pid:
            # Recolhe o processo que terminou (senão fica "defunct").
            try:
                filho.wait(timeout=30)
            except Exception:
                pass
        if not viu_fim:
            self._gravar_progresso({"id": id_, "fim": True, "ok": False,
                                    "msg": "O Nexo terminou sem avisar.", "_pid": pid,
                                    "tarefa": tarefa, "inicio": inicio})

    # ---- atualizar / cancelar ----------------------------------------------

    def atualizar(self, id_) -> dict:
        if not isinstance(id_, str) or not ID_RE.fullmatch(id_):
            return {"ok": False, "motivo": "id_invalido"}
        d = self.disponivel()
        if not d["disponivel"]:
            return {"ok": False, "motivo": d["motivo"]}
        with self._lock:
            prog = self._ler_progresso()
            if self._em_andamento(prog):
                self._garantir_tail()
                if prog.get("id") == id_:
                    return {"ok": True, "motivo": "em_andamento"}
                return {"ok": False, "motivo": "ocupado"}
            cli = self.achar_cli()
            self._garantir_cache()
            saida = open(self.arq_saida, "wb")
            try:
                kw = {}
                if os.name == "posix":
                    kw["start_new_session"] = True
                proc = subprocess.Popen(cli + ["atualizar", id_, "--json"], stdin=subprocess.DEVNULL,
                                        stdout=saida, stderr=subprocess.DEVNULL,
                                        **self._kwargs_usuario(), **kw)
            except OSError:
                return {"ok": False, "motivo": "nexo_ausente"}
            finally:
                saida.close()
            self._dono(self.arq_saida)
            self._filho = proc
            tarefa = uuid.uuid4().hex
            self._gravar_progresso({"id": id_, "etapa": "verificando", "pct": 0,
                                    "texto": "Iniciando", "_pid": proc.pid, "_inicio": _agora(),
                                    "tarefa": tarefa, "inicio": int(_agora())})
            self._iniciar_tail(id_, proc.pid)
        # Recusa imediata (ocupado, jogo aberto...): devolve já na resposta.
        limite = _agora() + 2.0
        while _agora() < limite:
            prog = self._ler_progresso()
            if prog.get("tarefa") == tarefa and prog.get("fim"):
                if not prog.get("ok"):
                    return {"ok": False, "motivo": prog.get("motivo") or "erro",
                            "msg": prog.get("msg"), "tarefa": tarefa}
                break
            if prog.get("tarefa") == tarefa and prog.get("etapa") not in (None, "verificando"):
                break
            time.sleep(0.1)
        return {"ok": True, "tarefa": tarefa}

    def cancelar(self, id_) -> dict:
        if not isinstance(id_, str) or not ID_RE.fullmatch(id_):
            return {"ok": False, "motivo": "id_invalido"}
        prog = self._ler_progresso()
        if not self._em_andamento(prog) or prog.get("id") != id_:
            return {"ok": False, "motivo": "nao_esta_rodando"}
        pid = prog["_pid"]
        try:
            if os.name == "posix":
                os.kill(pid, signal.SIGTERM)
            elif self._filho is not None and self._filho.pid == pid:
                self._filho.terminate()  # Windows: so para testes
            else:
                return {"ok": False, "motivo": "falhou"}
        except OSError:
            return {"ok": False, "motivo": "falhou"}
        return {"ok": True}


# ---- Decky -------------------------------------------------------------------

_ponte = None


def _get() -> Ponte:
    global _ponte
    if _ponte is None:
        home = getattr(decky, "DECKY_USER_HOME", None) if decky else None
        user = getattr(decky, "DECKY_USER", None) if decky else None
        _ponte = Ponte(home=home, usuario=user)
    return _ponte


def _log(e):
    if decky:
        decky.logger.error(f"nexo-ponte: {e}")


async def _fora(fn, *a):
    return await asyncio.get_running_loop().run_in_executor(None, fn, *a)


class Plugin:
    async def _main(self):
        try:
            await _fora(_get().progresso)  # retoma tarefa que sobrou de antes
        except Exception as e:  # nunca derrubar o Decky
            _log(e)
        self._auto = asyncio.get_running_loop().create_task(self._auto_loop())

    async def _auto_loop(self):
        while True:
            try:
                await _fora(_get().checar_auto)
            except Exception as e:
                _log(e)
            await asyncio.sleep(3600)

    async def _unload(self):
        t = getattr(self, "_auto", None)
        if t:
            t.cancel()

    async def disponivel(self):
        return await _fora(_get().disponivel)

    async def mapa(self):
        return await _fora(_get().mapa)

    async def estado(self):
        return await _fora(_get().estado)

    async def verificar(self):
        return await _fora(_get().verificar)

    async def verificando(self):
        return await _fora(_get().verificando)

    async def atualizar(self, id):
        return await _fora(_get().atualizar, id)

    async def versoes(self, id):
        return await _fora(_get().versoes, id)

    async def usar_versao(self, id, tag):
        return await _fora(_get().usar_versao, id, tag)

    async def apagar_versoes(self, id, tags):
        return await _fora(_get().apagar_versoes, id, tags)

    async def emulados(self):
        return await _fora(_get().emulados)

    async def usar_emulador(self, jogo, emulador):
        return await _fora(_get().usar_emulador, jogo, emulador)

    async def progresso(self):
        return await _fora(_get().progresso)

    async def cancelar(self, id):
        return await _fora(_get().cancelar, id)
