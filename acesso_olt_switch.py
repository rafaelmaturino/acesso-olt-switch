#!/usr/bin/env python3
"""
Acesso OLT/Switch — menu de terminal para acesso SSH automatizado a
OLTs GPON e switches, com provisionamento de ONUs.

Todos os equipamentos e credenciais sao lidos do arquivo .env local
(veja .env.example). Nenhum nome, IP, usuario ou senha fica no codigo.
Use apenas em equipamentos que voce esta autorizado a administrar.
"""

import os
import re
import sys
import time
import logging
import subprocess
import paramiko
from dataclasses import dataclass
from dotenv import load_dotenv

# Pasta base: onde fica o executavel (PyInstaller) ou o .py.
# Assim .env e log sao achados independente da pasta atual.
if getattr(sys, "frozen", False):
    BASE_DIR = os.path.dirname(os.path.abspath(sys.executable))
else:
    BASE_DIR = os.path.dirname(os.path.abspath(__file__))

# .env pode estar na pasta base ou na pasta pai (dist/ -> script/)
for _candidato in (os.path.join(BASE_DIR, ".env"),
                   os.path.join(os.path.dirname(BASE_DIR), ".env")):
    if os.path.exists(_candidato):
        load_dotenv(_candidato)
        break
else:
    load_dotenv()

_handlers = [logging.StreamHandler(sys.stdout)]
try:
    _handlers.insert(0, logging.FileHandler(
        os.path.join(BASE_DIR, "acesso_olt_switch.log"), encoding="utf-8"))
except OSError:
    pass  # sem permissao no log: segue so com console

logging.basicConfig(
    level=logging.INFO,
    format="[%(asctime)s] %(levelname)s: %(message)s",
    datefmt="%d/%m/%Y %H:%M:%S",
    handlers=_handlers,
)
logger = logging.getLogger(__name__)


# ==============================
# MODELOS DE DADOS
# ==============================

@dataclass
class Dispositivo:
    """Representa um equipamento de rede acessível via SSH interativo."""
    nome: str
    user: str
    ip: str
    senha: str


@dataclass
class OLT(Dispositivo):
    """OLT — subclasse de Dispositivo com suporte a provisionamento GPON."""
    pass


# ==============================
# CARREGAMENTO DO .env
# ==============================

def _carregar_dispositivo(prefixo: str, indice: int) -> Dispositivo | None:
    """
    Tenta carregar um dispositivo a partir das variáveis de ambiente.
    Retorna None se o nome não estiver definido.
    Loga aviso se algum campo obrigatório estiver faltando.
    """
    nome = os.getenv(f"{prefixo}{indice}_NOME")
    if not nome:
        return None

    user  = os.getenv(f"{prefixo}{indice}_USER")
    ip    = os.getenv(f"{prefixo}{indice}_IP")
    senha = os.getenv(f"{prefixo}{indice}_PASS")

    faltando = [k for k, v in {"USER": user, "IP": ip, "PASS": senha}.items() if not v]
    if faltando:
        logger.warning(
            "Dispositivo '%s' ignorado — campos ausentes no .env: %s",
            nome,
            ", ".join(f"{prefixo}{indice}_{c}" for c in faltando),
        )
        return None

    cls = OLT if prefixo == "OLT" else Dispositivo
    return cls(nome=nome, user=user, ip=ip, senha=senha)


def carregar_dispositivos() -> tuple[list[OLT], list[Dispositivo]]:
    """
    Lê até 20 OLTs e 20 Switches do arquivo .env.
    Retorna duas listas: (olts, switches).
    """
    olts: list[OLT] = []
    switches: list[Dispositivo] = []

    for i in range(1, 21):
        olt = _carregar_dispositivo("OLT", i)
        if olt:
            olts.append(olt)

        sw = _carregar_dispositivo("SW", i)
        if sw:
            switches.append(sw)

    return olts, switches


# ==============================
# UTILITÁRIOS
# ==============================

def limpar_tela() -> None:
    """Limpa o terminal de forma compatível com Windows e Unix."""
    os.system("cls" if os.name == "nt" else "clear")


def pedir_inteiro(prompt: str, minimo: int = 0, maximo: int = 9999) -> int:
    """Pede um inteiro ao usuário com validação de range."""
    while True:
        entrada = input(prompt).strip()
        if entrada.isdigit() and minimo <= int(entrada) <= maximo:
            return int(entrada)
        print(f"Digite um número entre {minimo} e {maximo}.")


def pedir_vlan(serial: str, intf: str) -> int:
    """Solicita uma VLAN válida (1–4094) para a ONU informada."""
    while True:
        vlan_input = input(f"Informe a VLAN para ONU {serial} ({intf}): ").strip()
        if vlan_input.isdigit() and 1 <= int(vlan_input) <= 4094:
            return int(vlan_input)
        print("Digite uma VLAN válida (1–4094).")


def escolher_com_lista(lista: list[str], prompt: str) -> str:
    """Exibe uma lista numerada e retorna o item escolhido."""
    for i, item in enumerate(lista):
        print(f"{i} → {item}")
    while True:
        escolha = input(prompt).strip()
        if escolha.isdigit() and int(escolha) < len(lista):
            return lista[int(escolha)]
        print("Escolha inválida.")


# ==============================
# TERMINAL INTERATIVO (SSH NATIVO)
# ==============================

def terminal_interativo(dispositivo: Dispositivo) -> None:
    """
    Abre uma sessão SSH interativa para o dispositivo informado.
    No Linux/macOS usa sshpass com variável de ambiente (senha nunca exposta via ps aux).
    No Windows abre SSH nativo pedindo a senha manualmente.
    """
    limpar_tela()
    print(f"🚀 Conectando em tempo real: {dispositivo.nome} ({dispositivo.ip})...")
    logger.info("ACESSO: %s (%s)", dispositivo.nome, dispositivo.ip)

    try:
        if os.name != "nt":  # Linux / macOS
            env = os.environ.copy()
            env["SSHPASS"] = dispositivo.senha

            comando = [
                "sshpass", "-e",
                "ssh",
                "-o", "StrictHostKeyChecking=no",
                "-o", "UserKnownHostsFile=/dev/null",
                f"{dispositivo.user}@{dispositivo.ip}",
            ]
            subprocess.run(comando, env=env)

        else:  # Windows
            print("[!] Nota: No Windows, insira a senha manualmente se solicitado.")
            comando = [
                "ssh",
                "-o", "StrictHostKeyChecking=no",
                f"{dispositivo.user}@{dispositivo.ip}",
            ]
            subprocess.run(comando)

    except FileNotFoundError:
        logger.error("'sshpass' não encontrado. Instale com: sudo apt install sshpass")
        time.sleep(3)
    except Exception as e:
        logger.error("Erro na execução: %s", e)
        time.sleep(2)


# ==============================
# CLASSE GPON PROVISIONER
# ==============================

class GPONSafeProvisioner:
    """Gerencia o provisionamento de ONUs em OLTs via SSH usando paramiko."""

    PROMPT_PATTERN = re.compile(r"[#>]\s*$")
    MORE_PATTERN   = re.compile(r"--More--|--more--|\(END\)")

    def __init__(self, shell: paramiko.Channel) -> None:
        self.shell = shell
        self._preparar_terminal()

    def enviar(self, cmd: str, timeout: int = 30) -> str:
        """
        Envia um comando via SSH e aguarda a resposta.
        Avança paginação automaticamente ao detectar --More-- ou (END).
        Encerra ao detectar o prompt da OLT (# ou >) sem paginador pendente.
        """
        self.shell.send(cmd + "\n")

        output = ""
        start_time = time.time()

        while True:
            if self.shell.recv_ready():
                data = self.shell.recv(65535).decode(errors="ignore")
                output += data

            if self.MORE_PATTERN.search(output):
                self.shell.send(" ")
                output = self.MORE_PATTERN.sub("", output)
                time.sleep(0.15)
                continue

            if self.PROMPT_PATTERN.search(output.rstrip()):
                break

            if time.time() - start_time > timeout:
                logger.warning("Timeout atingido para o comando: %s", cmd)
                break

            time.sleep(0.05)

        return output

    def _preparar_terminal(self) -> None:
        """Tenta desativar paginação e eventos da CLI da OLT."""
        self.enviar("terminal length 0")
        self.enviar("terminal datadump")
        self.enviar("no events")

    def descobrir_onus(self) -> list[tuple[str, str]]:
        """Retorna lista de ONUs aguardando provisionamento como (interface, serial)."""
        output = self.enviar("show interface gpon discovered-onus")
        return re.findall(r"(\d+\/\d+\/\d+)\s+([A-Z0-9]{8,})", output)

    def proximo_onu_id(self, interface: str) -> tuple[int, list[int]]:
        """Retorna o menor ONU ID livre na interface e a lista de IDs em uso."""
        logger.info("Buscando ONU IDs na interface %s...", interface)

        output = self.enviar(f"show running-config interface gpon {interface}", timeout=30)
        ids = sorted(int(x) for x in re.findall(r"\bonu\s+(\d+)", output))

        if not ids:
            logger.warning("Nenhum ONU ID encontrado na interface %s.", interface)

        proximo = 0
        for i in ids:
            if i != proximo:
                break
            proximo += 1

        logger.info("IDs em uso: %s | ONU ID sugerido: %d", ids, proximo)
        return proximo, ids

    def proximo_service_port(self) -> tuple[int, list[int]]:
        """Retorna o menor service-port livre e a lista dos em uso."""
        output = self.enviar("show running-config service-port gpon")
        usados = [int(x) for x in re.findall(r"service-port (\d+)", output)]

        i = 1
        while i in usados:
            i += 1

        logger.info("Service-Port sugerido: %d", i)
        return i, usados

    def listar_line_profiles(self) -> list[str]:
        """Retorna os line-profiles GPON disponíveis na OLT."""
        output = self.enviar("show running-config profile gpon line-profile")

        profiles = []
        for linha in output.splitlines():
            partes = linha.strip().split()
            if len(partes) >= 4 and partes[:3] == ["profile", "gpon", "line-profile"]:
                profiles.append(partes[3])

        if not profiles:
            raise ValueError("Nenhum line-profile encontrado na OLT.")

        return profiles

    def provisionar_onu(self, interface: str, serial: str, nome: str, vlan: int, line_profile: str) -> None:
        """
        Provisiona uma ONU na interface informada.
        Detecta automaticamente o modo router ou bridge pelo nome do profile.
        """
        onu_sugerido, ids_existentes = self.proximo_onu_id(interface)
        sp_sugerido, sp_existentes   = self.proximo_service_port()

        while True:
            entrada = input(f"ONU ID (sugerido {onu_sugerido}, Enter para confirmar): ").strip()
            onu_id = int(entrada) if entrada.isdigit() else onu_sugerido
            if onu_id in ids_existentes:
                print("ONU ID já existe. Escolha outro.")
            else:
                break

        while True:
            entrada = input(f"Service-Port (sugerido {sp_sugerido}, Enter para confirmar): ").strip()
            service_port = int(entrada) if entrada.isdigit() else sp_sugerido
            if service_port in sp_existentes:
                print("Service-port já existe. Escolha outro.")
            else:
                break

        profile_lower = line_profile.lower()
        if "router" in profile_lower:
            profile_router = True
            logger.info("Profile identificado como ROUTER")
        elif "bridge" in profile_lower:
            profile_router = False
            logger.info("Profile identificado como BRIDGE")
        else:
            profile_router = False
            logger.warning("Profile '%s' desconhecido — aplicando modo BRIDGE", line_profile)

        cmds = [
            "config terminal",
            f"interface gpon {interface}",
            f"onu {onu_id}",
            f"name {nome}",
            f"serial-number {serial}",
            f"line-profile {line_profile}",
        ]

        if profile_router:
            snmp_profile = os.getenv("GPON_SNMP_PROFILE", "").strip()
            if snmp_profile:
                cmds.append(f"snmp profile {snmp_profile}")
            cmds += [f"ipv4 vlan vlan-id {vlan}", "ipv4 dhcp", "veip 1"]
        else:
            cmds += ["ethernet 1", "negotiation", "no shutdown", f"native vlan vlan-id {vlan}"]

        cmds += ["exit", "exit", "exit"]

        if profile_router:
            # Service-port adicional opcional no GEM 1 (ex.: gerencia),
            # somente se GPON_GEM1_VLAN estiver definido no .env.
            gem1_vlan = os.getenv("GPON_GEM1_VLAN", "").strip()
            if gem1_vlan.isdigit():
                sp2 = service_port + 1
                while sp2 in sp_existentes:
                    sp2 += 1
                cmds += [
                    f"service-port {service_port}",
                    f"gpon {interface} onu {onu_id} gem 1 match vlan vlan-id {gem1_vlan} action vlan replace vlan-id {gem1_vlan}",
                    f"service-port {sp2}",
                ]
            else:
                cmds.append(f"service-port {service_port}")
            cmds.append(
                f"gpon {interface} onu {onu_id} gem 2 match vlan vlan-id {vlan} action vlan replace vlan-id {vlan}"
            )
        else:
            cmds += [
                f"service-port {service_port}",
                f"gpon {interface} onu {onu_id} gem 2 match vlan vlan-id {vlan} action vlan replace vlan-id {vlan}",
            ]

        cmds += ["commit", "end"]

        print("\nComandos que serão executados:")
        for c in cmds:
            print(f"  {c}")

        if input("\nConfirmar provisionamento? (SIM/NAO): ").strip().upper() != "SIM":
            print("Cancelado.")
            return

        for cmd in cmds:
            resposta = self.enviar(cmd)
            if resposta.strip():
                print(resposta.strip())

        logger.info(
            "ONU PROVISIONADA — serial=%s nome=%s interface=%s onu_id=%d vlan=%d profile=%s",
            serial, nome, interface, onu_id, vlan, line_profile,
        )
        print("✅ ONU provisionada com sucesso.")


# ==============================
# SUBMENU GPON (para OLTs)
# ==============================

def submenu_gpon(olt: OLT) -> None:
    """
    Abre conexão paramiko com a OLT e exibe submenu de provisionamento GPON.
    Chamado a partir do menu principal quando o usuário escolhe provisionar.
    """
    try:
        logger.info("Conectando via paramiko em %s (%s)...", olt.nome, olt.ip)
        ssh = paramiko.SSHClient()
        ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())
        ssh.connect(olt.ip, username=olt.user, password=olt.senha,
                    timeout=15, look_for_keys=False, allow_agent=False)
        shell = ssh.invoke_shell()
        time.sleep(2)
        shell.recv(999999)
    except Exception as e:
        logger.error("Erro ao conectar em %s: %s", olt.nome, e)
        input("Pressione Enter para voltar...")
        return

    provisioner = GPONSafeProvisioner(shell)

    while True:
        limpar_tela()
        print("=" * 55)
        print(f"{'PROVISIONAMENTO GPON — ' + olt.nome:^55}")
        print("=" * 55)
        print("\n [1] Verificar ONUs aguardando")
        print(" [2] Provisionar ONU")
        print(" [0] Voltar ao menu principal")
        print("\n" + "=" * 55)

        op = input("\nEscolha: ").strip()

        if op == "0":
            ssh.close()
            break

        elif op == "1":
            try:
                onus = provisioner.descobrir_onus()
                if onus:
                    print(f"\n  {'Interface':<15} {'Serial'}")
                    print("  " + "-" * 33)
                    for intf, serial in onus:
                        print(f"  {intf:<15} {serial}")
                else:
                    print("\n  Nenhuma ONU aguardando.")
            except Exception as e:
                logger.error("Erro ao buscar ONUs: %s", e)
            input("\nPressione Enter para continuar...")

        elif op == "2":
            try:
                onus = provisioner.descobrir_onus()
                if not onus:
                    print("\nNenhuma ONU aguardando.")
                    input("Pressione Enter para continuar...")
                    continue

                print()
                for i, (intf, serial) in enumerate(onus):
                    print(f"  {i} → {intf} | {serial}")

                idx    = pedir_inteiro("\nEscolha ONU: ", 0, len(onus) - 1)
                intf, serial = onus[idx]

                nome    = input("Nome da ONU (Enter para gerar automático): ").strip() or f"ONU-{serial[-4:]}"
                vlan    = pedir_vlan(serial, intf)
                profiles = provisioner.listar_line_profiles()
                profile  = escolher_com_lista(profiles, "Escolha line-profile: ")

                provisioner.provisionar_onu(intf, serial, nome, vlan, profile)

            except ValueError as e:
                logger.error("Erro de configuração: %s", e)
            except Exception as e:
                logger.error("Erro inesperado: %s", e)
            input("\nPressione Enter para continuar...")



# ==============================
# BUSCA GLOBAL DE ONUs
# ==============================

def _conectar_provisioner(olt):
    """Tenta conectar via paramiko e retorna (ssh, provisioner) ou (None, None) em caso de falha."""
    try:
        ssh = paramiko.SSHClient()
        ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())
        ssh.connect(olt.ip, username=olt.user, password=olt.senha,
                    timeout=10, look_for_keys=False, allow_agent=False)
        shell = ssh.invoke_shell()
        time.sleep(2)
        shell.recv(999999)
        return ssh, GPONSafeProvisioner(shell)
    except Exception as e:
        logger.error("Falha ao conectar em %s: %s", olt.nome, e)
        return None, None


def buscar_onus_todas_olts(olts):
    """
    Conecta em todas as OLTs sequencialmente e lista ONUs aguardando provisionamento.
    Ao final, pergunta se o usuário deseja provisionar alguma das encontradas.
    """
    limpar_tela()
    print("=" * 65)
    titulo = "BUSCA GLOBAL DE ONUs AGUARDANDO"
    print(f"{titulo:^65}")
    print("=" * 65)
    print("\n  Conectando nas OLTs, aguarde...\n")

    encontradas = []  # lista de (olt, intf, serial)

    for olt in olts:
        print(f"  Verificando {olt.nome} ({olt.ip})...")
        ssh, provisioner = _conectar_provisioner(olt)
        if provisioner is None:
            print(f"     Falha na conexão — pulando.\n")
            continue

        try:
            onus = provisioner.descobrir_onus()
            if onus:
                for intf, serial in onus:
                    encontradas.append((olt, intf, serial))
                    print(f"     ENCONTRADA: {intf} | {serial}")
            else:
                print(f"     Nenhuma ONU aguardando.")
        except Exception as e:
            logger.error("Erro ao buscar ONUs em %s: %s", olt.nome, e)
        finally:
            ssh.close()

        print()

    print("-" * 65)

    if not encontradas:
        print("\n  Nenhuma ONU aguardando em nenhuma OLT.")
        input("\nPressione Enter para voltar...")
        return

    print(f"\n  #    OLT                    Interface      Serial")
    print("  " + "-" * 57)
    for idx, (olt, intf, serial) in enumerate(encontradas):
        print(f"  [{idx}] {olt.nome:<22} {intf:<14} {serial}")

    print("\n  [V] Voltar sem provisionar")
    print("=" * 65)

    opcao = input("\nEscolha o número da ONU para provisionar ou V para voltar: ").strip()

    if opcao.upper() == "V" or opcao == "":
        return

    if not opcao.isdigit() or int(opcao) >= len(encontradas):
        print("Opção inválida.")
        time.sleep(1)
        return

    olt, intf, serial = encontradas[int(opcao)]

    print(f"\n  Reconectando em {olt.nome} para provisionar...")
    ssh, provisioner = _conectar_provisioner(olt)
    if provisioner is None:
        input("Pressione Enter para voltar...")
        return

    try:
        nome     = input("Nome da ONU (Enter para gerar automático): ").strip() or f"ONU-{serial[-4:]}"
        vlan     = pedir_vlan(serial, intf)
        profiles = provisioner.listar_line_profiles()
        profile  = escolher_com_lista(profiles, "Escolha line-profile: ")
        provisioner.provisionar_onu(intf, serial, nome, vlan, profile)
    except ValueError as e:
        logger.error("Erro de configuração: %s", e)
    except Exception as e:
        logger.error("Erro inesperado: %s", e)
    finally:
        ssh.close()

    input("\nPressione Enter para voltar ao menu...")

# ==============================
# MENU PRINCIPAL
# ==============================

def menu() -> None:
    """Loop principal do menu interativo de acesso aos equipamentos."""
    olts, switches = carregar_dispositivos()

    while True:
        limpar_tela()
        mapa_geral: dict[str, Dispositivo] = {}
        contador = 1

        print("=" * 65)
        print(f"{'ACESSO OLT / SWITCH (SSH)':^65}")
        print("=" * 65)

        if olts:
            print(f"\n {'--- OLTS ---':^63}")
            for d in olts:
                print(f" [{contador:2}] {d.nome:<25} | {d.ip}")
                mapa_geral[str(contador)] = d
                contador += 1

        if switches:
            print(f"\n {'--- SWITCHES ---':^63}")
            for d in switches:
                print(f" [{contador:2}] {d.nome:<25} | {d.ip}")
                mapa_geral[str(contador)] = d
                contador += 1

        if not olts and not switches:
            print("\n  ⚠️  Nenhum dispositivo encontrado no .env.")

        print("\n" + "-" * 65)
        print("  Digite o número para acessar via SSH")
        print("  Digite número + P para provisionar ONU  (ex: 1P, 2P)")
        print(" [ B] BUSCAR ONUs em todas as OLTs")
        print(" [ 0] SAIR")
        print("=" * 65)

        opcao = input("\nEscolha: ").strip()

        if opcao == "0":
            print("Encerrando script...")
            break

        if opcao.upper() == "B":
            buscar_onus_todas_olts(olts)
            continue

        # Provisionamento: "1P", "2p", etc.
        if len(opcao) >= 2 and opcao[-1].upper() == "P" and opcao[:-1].isdigit():
            chave = opcao[:-1]
            dispositivo = mapa_geral.get(chave)
            if isinstance(dispositivo, OLT):
                submenu_gpon(dispositivo)
            else:
                print("⚠️  Provisionamento disponível apenas para OLTs.")
                time.sleep(1)
            continue

        # Acesso SSH direto por número
        if opcao in mapa_geral:
            terminal_interativo(mapa_geral[opcao])
            continue

        # Busca por nome
        if opcao:
            encontrado = next(
                (d for d in olts + switches if opcao.lower() in d.nome.lower()),
                None,
            )
            if encontrado:
                terminal_interativo(encontrado)
            else:
                print("⚠️  Equipamento não encontrado.")
                time.sleep(1)


if __name__ == "__main__":
    try:
        menu()
    except KeyboardInterrupt:
        print("\nEncerrando script...")