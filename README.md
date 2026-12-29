# Acesso OLT/Switch — SSH automatizado com provisionamento GPON

Menu de terminal em Python para acessar **OLTs GPON e switches via SSH** sem
digitar IP, usuário e senha toda vez, com **provisionamento de ONUs** e
**busca de ONUs aguardando em todas as OLTs** de uma só vez.

Todos os equipamentos e credenciais ficam num arquivo `.env` **local** —
nenhum nome, IP, usuário ou senha está no código. Você cadastra os seus
equipamentos no `.env` e o menu monta a lista sozinho.

## Funcionalidades

- **Menu de equipamentos**: lista as OLTs e os switches cadastrados no `.env`
  (até 20 de cada) e abre a sessão SSH interativa com um número — ou
  digitando parte do nome do equipamento.
- **SSH automatizado**: no Linux/macOS usa `sshpass` com a senha passada por
  variável de ambiente (não aparece na lista de processos); no Windows abre o
  SSH nativo e pede a senha manualmente.
- **Provisionamento de ONU** (número + `P`, ex.: `1P`): conecta na OLT via
  Paramiko e abre um submenu para:
  - listar as ONUs aguardando provisionamento (`discovered-onus`);
  - provisionar uma ONU escolhendo nome, VLAN e line-profile, com sugestão
    automática do próximo ONU ID e service-port livres (com checagem de
    duplicidade);
  - detectar o modo **router** ou **bridge** pelo nome do line-profile e
    montar os comandos correspondentes (VEIP/DHCP ou ethernet com VLAN
    nativa, service-ports com match/replace de VLAN);
  - **mostrar todos os comandos antes** e só executar após confirmação
    explícita (`SIM`), finalizando com `commit`.
- **Busca global** (tecla `B`): conecta em todas as OLTs cadastradas, lista
  as ONUs aguardando provisionamento em cada uma e permite provisionar a
  escolhida direto da lista.
- **Logs**: registra acessos e provisionamentos em `acesso_olt_switch.log`
  (ao lado do script) e no console.
- **Paginação automática**: avança `--More--`/`(END)` nas respostas da CLI
  durante o provisionamento.

## Equipamentos suportados

- **OLTs GPON com CLI estilo DmOS** (ex.: linha Datacom), para acesso SSH e
  provisionamento de ONUs pelos comandos `show interface gpon
  discovered-onus`, `show running-config ...` e configuração com `commit`.
- **Switches (e qualquer equipamento com SSH)**, para acesso interativo pelo
  menu.

Os comandos de provisionamento seguem a sintaxe acima; em OLTs de outros
fabricantes, o acesso SSH funciona, mas o provisionamento pode precisar de
adaptação dos comandos.

## Instalação

Requer Python 3.10+ e, no Linux/macOS, o `sshpass` para o acesso interativo.

```bash
git clone <url-do-repositorio>
cd acesso-olt-switch
python3 -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
sudo apt install sshpass         # Linux (Debian/Ubuntu); macOS: brew install sshpass
```

## Configuração

Copie o exemplo e preencha com os dados reais da **sua** rede:

```bash
cp .env.example .env
```

O padrão de variáveis é `OLT<n>_NOME/USER/IP/PASS` e `SW<n>_NOME/USER/IP/PASS`,
com `n` de 1 a 20. Exemplo (fictício):

```ini
OLT1_NOME=OLT-01
OLT1_USER=usuario-exemplo
OLT1_IP=192.0.2.10
OLT1_PASS=troque-esta-senha

SW1_NOME=SWITCH-01
SW1_USER=usuario-exemplo
SW1_IP=192.0.2.20
SW1_PASS=troque-esta-senha
```

Equipamentos sem `NOME` são ignorados; se faltar `USER`, `IP` ou `PASS`, o
script avisa no log e ignora aquele equipamento.

Opções de provisionamento (opcionais, no mesmo `.env`):

```ini
# Perfil SNMP aplicado a ONUs em modo router (vazio = não aplicar)
GPON_SNMP_PROFILE=perfil-snmp-exemplo
# VLAN de service-port adicional no GEM 1 em modo router (vazio = não criar)
GPON_GEM1_VLAN=
```

O `.env` pode ficar na mesma pasta do script (ou do executável, se você
empacotar com PyInstaller) ou na pasta pai.

## Uso

```bash
python acesso_olt_switch.py
```

No menu principal:

| Entrada | Ação |
|---|---|
| `1`, `2`, ... | Abre SSH interativo no equipamento numerado |
| `1P`, `2P`, ... | Abre o submenu de provisionamento GPON da OLT numerada |
| parte do nome | Abre SSH no primeiro equipamento cujo nome contém o texto |
| `B` | Busca ONUs aguardando em todas as OLTs |
| `0` | Sai |

No submenu de provisionamento: `1` lista as ONUs aguardando, `2` provisiona
(ONU → nome → VLAN → line-profile → revisão dos comandos → confirmação) e
`0` volta ao menu principal.

## Segurança

- **Credenciais só no `.env` local.** O arquivo já está no `.gitignore`;
  nunca o commite, compartilhe ou publique. Restrinja as permissões dele
  (ex.: `chmod 600 .env`).
- O log `acesso_olt_switch.log` registra nomes/IPs acessados e ONUs
  provisionadas — trate-o como dado operacional e não o publique (também
  está no `.gitignore`).
- Por praticidade em rede de gerência, as conexões SSH não verificam a
  chave do host (`StrictHostKeyChecking=no` / aceitação automática no
  Paramiko). Use somente numa rede de gerência confiável e isolada; se o
  seu ambiente exige verificação de host, adapte essas opções antes de usar.
- **Use apenas em equipamentos que você está autorizado a administrar.**
  O provisionamento altera a configuração da OLT (com revisão e confirmação
  dos comandos antes do `commit`); confira interface, serial, VLAN e
  line-profile antes de confirmar.

## Estrutura

```
acesso-olt-switch/
├── acesso_olt_switch.py   # script principal (menu, SSH, provisionamento)
├── .env.example           # modelo de configuração (sem dados reais)
├── requirements.txt       # paramiko + python-dotenv
├── .gitignore             # protege .env e logs
├── LICENSE                # MIT
└── README.md
```

## Licença

MIT — veja [LICENSE](LICENSE).
