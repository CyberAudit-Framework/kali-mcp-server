# kali-screenshot-mcp

Serveur [MCP](https://modelcontextprotocol.io) qui permet à un agent IA de **capturer le bureau d'une machine Kali** (XFCE, X11) pendant un audit de sécurité autorisé. L'horloge du panneau apparaît sur l'image, ce qui montre quand chaque étape a eu lieu.

Chaque capture est conservée comme preuve : un PNG en lecture seule, son empreinte SHA-256, et l'heure système enregistrée à part. Si la capture échoue, le serveur renvoie une erreur et n'enregistre aucune image.

## Outils exposés à l'agent

| Outil | Entrée | Résultat |
|---|---|---|
| `take_desktop_screenshot` | `description` (facultatif) | Image PNG, identifiant, chemin, heure, SHA-256 |
| `list_evidence` | aucune | Liste des captures |
| `get_evidence` | `evidence_id`, par exemple `001` | Image PNG |
| `get_system_information` | aucune | Nom de machine, heure, fuseau, état NTP |

Un modèle sans vision peut aussi s'en servir : il cite la capture par son chemin et son empreinte.

## 1. Installation sur Kali

```bash
sudo apt update
sudo apt install -y git python3-venv scrot x11-utils
sudo git clone https://github.com/CyberAudit-Framework/kali-screenshot-mcp.git /opt/kali-screenshot-mcp
sudo chown -R "$USER" /opt/kali-screenshot-mcp
cd /opt/kali-screenshot-mcp
python3 -m venv venv
venv/bin/pip install -r requirements.txt
chmod +x run-stdio.sh
```

Créer ensuite le dossier des captures, accessible seulement à l'utilisateur courant (et à root) :

```bash
sudo install -d -m 700 -o "$(id -un)" -g "$(id -gn)" /opt/kali-mcp-evidence
ls -ld /opt/kali-mcp-evidence      # doit commencer par drwx------
```

Le bureau doit être en X11 (Wayland n'est pas pris en charge). Dans un terminal ouvert **sur le bureau**, cette commande doit afficher `x11` :

```bash
echo $XDG_SESSION_TYPE
```

## 2. Préparer l'horloge

L'heure visible sur les captures n'a de valeur que si elle est complète et exacte. Lancer ces commandes dans un terminal **sur le bureau Kali**, pas par SSH.

### Changer le format de la date

But : afficher la date complète et les secondes, par exemple `2026-12-26 14:05:09`.

```bash
ID=$(xfconf-query -c xfce4-panel -lv | awk '$2=="clock"{print $1; exit}')
echo "$ID"      # doit afficher /plugins/plugin-N
xfconf-query -c xfce4-panel -p "$ID/mode" -n -t uint -s 2                # horloge numérique
xfconf-query -c xfce4-panel -p "$ID/digital-layout" -n -t uint -s 3      # une seule ligne
xfconf-query -c xfce4-panel -p "$ID/digital-time-format" -n -t string -s '%Y-%m-%d %H:%M:%S'
```

Ces commandes demandent XFCE 4.18 ou plus récent. Le même réglage existe à la souris : clic droit sur l'horloge, puis **Propriétés**.

### Activer NTP et synchroniser l'heure

NTP règle l'horloge sur des serveurs de temps. Kali doit avoir accès à Internet pendant cette étape.

```bash
sudo apt install -y systemd-timesyncd
sudo timedatectl set-timezone Africa/Algiers     # adapter au fuseau local
sudo timedatectl set-ntp true                    # active NTP
sudo systemctl restart systemd-timesyncd         # relance une synchronisation
```

Vérifier après quelques secondes :

```bash
timedatectl show -p NTP -p NTPSynchronized
```

Résultat attendu : `NTP=yes` et `NTPSynchronized=yes`. Le serveur inscrit cet état dans les métadonnées de chaque capture (`ntp_synchronized`).

## 3. Préparer le bureau

**Garder l'écran allumé et déverrouillé**, sinon la capture montre un écran noir ou verrouillé :

```bash
xfconf-query -c xfce4-screensaver -p /saver/enabled -n -t bool -s false
xfconf-query -c xfce4-screensaver -p /lock/enabled -n -t bool -s false
xfconf-query -c xfce4-power-manager -p /xfce4-power-manager/dpms-enabled -n -t bool -s false
xset s off; xset -dpms; xset s noblank
```

**Rendre les commandes visibles.** Un agent connecté par SSH n'affiche rien sur le bureau. Il faut ouvrir une session `tmux` dans un terminal du bureau, et l'agent y envoie ses commandes :

```bash
# Sur le bureau Kali : un panneau par agent
tmux new -s audit \; split-window -h

# Depuis la machine de l'agent (panneau 0.0 ; le second est 0.1)
ssh kali "tmux send-keys -t audit:0.0 -l 'nmap -sV ADRESSE_CIBLE'"
ssh kali "tmux send-keys -t audit:0.0 Enter"
```

L'agent attend la fin de la commande, puis appelle `take_desktop_screenshot`.

## 4. Lancer le serveur MCP

Il existe deux façons de le lancer. Une seule suffit.

### Option A : démarrer le serveur sur Kali (HTTP)

Un seul serveur tourne sur Kali et tous les agents s'y connectent avec un jeton. La connexion n'est pas chiffrée : la réserver à un réseau local ou à un VPN.

Créer la configuration, lisible seulement par son propriétaire, puis générer un jeton :

```bash
cd /opt/kali-screenshot-mcp
cp .env.example .env
chmod 600 .env
python3 -c 'import secrets; print(secrets.token_urlsafe(32))'
```

Dans `.env`, coller le jeton après `MCP_AUTH_TOKEN=` et vérifier `MCP_XAUTHORITY`. Puis lancer le serveur et laisser le terminal ouvert :

```bash
venv/bin/python server.py
```

Il est prêt quand `Uvicorn running on http://0.0.0.0:8976` s'affiche. `Ctrl-C` l'arrête. Sans jeton, il refuse de démarrer.

Déclarer ensuite le serveur sur la machine de chaque agent, par exemple avec Claude Code :

```bash
claude mcp add --transport http kali-screenshot --scope user http://ADRESSE_KALI:8976/mcp \
  --header "Authorization: Bearer LE_JETON"
```

### Option B : laisser l'agent le démarrer (stdio par SSH)

Il n'y a ni port ni jeton, et rien à démarrer sur Kali : l'agent lance le serveur par SSH à chaque session. `kali` est ici un alias SSH qui se connecte par clé, sans mot de passe.

```bash
# Claude Code
claude mcp add kali-screenshot --scope user -- ssh kali /opt/kali-screenshot-mcp/run-stdio.sh

# OpenCode
opencode mcp add kali-screenshot --global -- ssh kali /opt/kali-screenshot-mcp/run-stdio.sh
```

### Vérifier

Lancer `claude mcp list` ou `opencode mcp list`, puis demander à l'agent : « Prends une capture du bureau et donne-moi son `evidence_id`. »

## Configuration

| Variable | Rôle | Option A (`.env.example`) | Option B (`run-stdio.sh`) |
|---|---|---|---|
| `MCP_EVIDENCE_DIR` | Dossier des captures | `/opt/kali-mcp-evidence` | `~/audit/current/findings/caps` |
| `MCP_DISPLAY` | Écran à capturer | `:0` | `:0` |
| `MCP_XAUTHORITY` | Fichier d'accès à l'écran | `/home/kali/.Xauthority` | `~/.Xauthority` |
| `MCP_TRANSPORT` | Mode de connexion | `http` | `stdio` |
| `MCP_HOST`, `MCP_PORT` | Adresse et port | `0.0.0.0`, `8976` | sans objet |
| `MCP_AUTH_TOKEN` | Jeton d'accès | vide, à remplir | sans objet |

Pour changer une valeur, modifier `.env` (option A) ou `run-stdio.sh` (option B).

## Fichiers produits

```
kali-mcp-evidence/
├── screenshots/evidence_001.png    # capture en lecture seule
├── metadata/evidence_001.json      # heure, SHA-256, état NTP, description
└── manifest.json                   # liste des captures
```

Plusieurs agents peuvent capturer en même temps : un verrou intégré, sans rien à lancer, évite les numéros en double.

## Tests

```bash
# Sans écran
venv/bin/pip install pytest
venv/bin/pytest -q tests/test_evidence.py

# Dialogue MCP complet, sur un écran virtuel (sudo apt install -y xvfb)
xvfb-run -a sh -c 'MCP_XAUTHORITY=$XAUTHORITY venv/bin/python tests/test_stdio_mcp.py'

# Capture réelle, dans un terminal du bureau Kali
MCP_EVIDENCE_DIR=/tmp/caps-test venv/bin/python tests/test_capture_manual.py
```

Le dernier test écrit une image dans `/tmp/caps-test/screenshots/`. L'ouvrir pour vérifier que l'horloge est visible.

Le serveur a produit des captures sur une vraie machine Kali.

## Dépannage

| Symptôme | Solution |
|---|---|
| « Aucune session graphique joignable » | Ouvrir et déverrouiller la session XFCE, vérifier `MCP_DISPLAY` et `MCP_XAUTHORITY` |
| La capture ne montre pas les commandes | Les lancer dans la session `tmux` affichée sur le bureau |
| `ntp_synchronized` vaut `no` | Refaire l'étape NTP avec un accès Internet |
| `NTP not supported` | Installer `systemd-timesyncd` |
| Erreur `401 unauthorized` | Vérifier le jeton envoyé par le client |

## Ce que prouve une capture

- **Le contenu :** l'image montre ce qui était affiché sur le bureau.
- **L'heure :** elle se lit sur l'horloge visible, fiable si NTP est synchronisé.
- **L'intégrité :** si le SHA-256 du fichier est identique à celui enregistré, l'image n'a pas changé depuis la capture.

## Sécurité

Les captures peuvent montrer des mots de passe ou des données de la cible. Ne jamais les publier, ni le fichier `.env` : `.gitignore` les exclut du dépôt lorsqu'ils y sont créés.

Ce projet est destiné à des audits autorisés.
