#!/usr/bin/env bash
# =====================================================================
# Pousser ce projet sur GitHub
# =====================================================================
# Usage :
#   1) Crée un dépôt vide sur https://github.com/new (par ex.
#      "mt5-multi-agent-bot"). N'initialise PAS de README/license/gitignore
#      depuis l'interface GitHub (le repo doit être vraiment vide).
#   2) Lance ce script depuis la racine du projet :
#        ./push_to_github.sh git@github.com:TON_USER/mt5-multi-agent-bot.git
#      ou en HTTPS :
#        ./push_to_github.sh https://github.com/TON_USER/mt5-multi-agent-bot.git
#   3) Si tu utilises HTTPS, GitHub te demandera ton "personal access token"
#      (Settings → Developer settings → Personal access tokens) au lieu du
#      mot de passe.
# =====================================================================

set -euo pipefail

if [[ $# -ne 1 ]]; then
  echo "Usage : $0 <git_remote_url>"
  echo "Exemple : $0 git@github.com:ton-user/mt5-multi-agent-bot.git"
  exit 1
fi

REMOTE_URL="$1"

# Vérifs de base
command -v git >/dev/null 2>&1 || { echo "git n'est pas installé." >&2; exit 1; }

if [[ ! -f .gitignore || ! -f README.md ]]; then
  echo "Erreur : lance ce script depuis la racine du projet (mt5-multi-agent-bot)." >&2
  exit 1
fi

if [[ -f .env ]]; then
  echo ""
  echo "⚠️  .env détecté à la racine."
  echo "    Il contient potentiellement des secrets. .gitignore l'ignore déjà,"
  echo "    mais double-vérifie qu'aucun secret n'est dans un autre fichier."
  echo ""
  read -rp "Continuer quand même ? (y/N) " ok
  [[ "$ok" =~ ^[yY]$ ]] || { echo "Abandon."; exit 0; }
fi

# Init git si nécessaire
if [[ ! -d .git ]]; then
  git init -b main
  echo "✓ git init"
fi

# Configure user.name/email si absents (sinon git commit refuse)
if [[ -z "$(git config user.email || true)" ]]; then
  read -rp "Email Git (pour les commits) : " email
  git config user.email "$email"
fi
if [[ -z "$(git config user.name || true)" ]]; then
  read -rp "Nom Git (pour les commits) : " name
  git config user.name "$name"
fi

# Stage + commit
git add -A
if git diff --cached --quiet; then
  echo "Rien de nouveau à commiter."
else
  git commit -m "Initial commit: MT5 multi-agent trading bot (Phase 1+2+3)"
  echo "✓ commit"
fi

# Configure le remote
if git remote get-url origin >/dev/null 2>&1; then
  git remote set-url origin "$REMOTE_URL"
else
  git remote add origin "$REMOTE_URL"
fi
echo "✓ remote = $REMOTE_URL"

# Push
git branch -M main
git push -u origin main

echo ""
echo "✅ Projet publié sur $REMOTE_URL"
echo "   Va sur la page du dépôt pour vérifier."
