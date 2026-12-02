#!/usr/bin/env bash
# =============================================================================
#  run.sh — atalho para publicar rascunhos do TikTok (iPhone) como PRIVADO.
#
#  Uso rápido:
#    ./run.sh setup          # 1ª vez: instala dependências e cria config.env
#    ./run.sh doctor         # confere tudo (config, Appium, iPhone no cabo)
#    ./run.sh dry-run        # vai até a tela final e confirma "Somente você", NÃO publica
#    ./run.sh run 5          # publica 5 rascunhos como privado
#    ./run.sh run            # publica TODOS os rascunhos (para sozinho em qualquer erro)
#    ./run.sh check          # prints das abas pública e Privado para conferência
#    ./run.sh inspect [s]    # dump da tela atual (opcional: espera s segundos antes)
#    ./run.sh log            # acompanha o log da última execução ao vivo
#
#  Configuração: config.env (copie de config.example.env).
# =============================================================================
set -uo pipefail

DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
OUT="$DIR/output"          # screenshots de erro, dumps, última tela de publicação
LOGS="$DIR/logs"
CONFIG="$DIR/config.env"
PY="${PYTHON:-python3}"
APPIUM_STARTED_PID=""

red()   { printf '\033[31m%s\033[0m\n' "$*"; }
green() { printf '\033[32m%s\033[0m\n' "$*"; }
yellow(){ printf '\033[33m%s\033[0m\n' "$*"; }
bold()  { printf '\033[1m%s\033[0m\n' "$*"; }

usage() { sed -n '3,15p' "$0" | sed 's/^# \{0,1\}//'; }

load_config() {
  if [[ ! -f "$CONFIG" ]]; then
    red "Falta o arquivo config.env. Rode: ./run.sh setup"
    exit 1
  fi
  set -a; source "$CONFIG"; set +a
  local missing=0
  for v in IPHONE_UDID APPLE_TEAM_ID WDA_BUNDLE_ID; do
    if [[ -z "${!v:-}" || "${!v}" == *COLOQUE* ]]; then
      red "config.env: preencha $v"; missing=1
    fi
  done
  [[ $missing == 0 ]] || exit 1
  export APPIUM_PORT="${APPIUM_PORT:-4723}"
  export APPIUM_URL="http://127.0.0.1:${APPIUM_PORT}"
}

appium_running() { lsof -iTCP:"$APPIUM_PORT" -sTCP:LISTEN >/dev/null 2>&1; }

start_appium() {
  if appium_running; then
    green "Appium já está rodando na porta $APPIUM_PORT."
    return
  fi
  command -v appium >/dev/null || { red "Appium não instalado. Rode: ./run.sh setup"; exit 1; }
  mkdir -p "$LOGS"
  local alog="$LOGS/appium_$(date +%Y%m%d_%H%M%S).log"
  yellow "Iniciando Appium (log: ${alog#$DIR/})..."
  appium --port "$APPIUM_PORT" --log "$alog" --log-level info:info >/dev/null 2>&1 &
  APPIUM_STARTED_PID=$!
  for _ in $(seq 1 40); do appium_running && break; sleep 1; done
  appium_running || { red "Appium não subiu. Veja $alog"; exit 1; }
  green "Appium rodando."
}

stop_appium() {
  if [[ -n "$APPIUM_STARTED_PID" ]]; then
    kill "$APPIUM_STARTED_PID" 2>/dev/null || true
  fi
}
trap stop_appium EXIT

# O Appium/WDA precisa do iPhone no CABO USB. Pela rede (localNetwork) ele cai no meio.
check_device() {
  local info transport
  info="$(xcrun devicectl device info details --device "$IPHONE_UDID" 2>/dev/null)"
  if [[ -z "$info" ]]; then
    red "iPhone $IPHONE_UDID não encontrado. Conecte pelo cabo, desbloqueie e confie no Mac."
    return 1
  fi
  transport="$(grep -i 'Transport Type' <<<"$info" | awk -F': ' '{print $2}' | head -1)"
  # Cabo de verdade: o iPhone aparece na árvore USB do macOS.
  if ioreg -p IOUSB -l 2>/dev/null | grep -q '"USB Product Name" = "iPhone"'; then
    transport="USB"
  fi
  if [[ "$transport" != "USB" && "$transport" != "wired" ]]; then
    red "iPhone conectado só pela REDE (Transport Type: ${transport:-?}), não pelo cabo."
    red "Conecte o CABO USB. Sem cabo o Appium perde o iPhone no meio do lote."
    [[ "${FORCE:-0}" == "1" ]] && { yellow "FORCE=1: seguindo mesmo assim."; return 0; }
    return 1
  fi
  green "iPhone conectado (${transport:-?})."
}

run_py() {
  # roda o Python dentro de output/ para os prints não poluírem o repositório
  mkdir -p "$OUT" "$LOGS"
  (cd "$OUT" && PYTHONPATH="$DIR" PYTHONWARNINGS=ignore "$PY" -u "$@")
}

cmd_setup() {
  bold "== Setup =="
  command -v xcrun >/dev/null || { red "Instale o Xcode (App Store) e abra uma vez."; exit 1; }
  command -v node  >/dev/null || { yellow "Instalando Node (brew)..."; brew install node; }
  command -v appium >/dev/null || { yellow "Instalando Appium..."; npm i -g appium; }
  if ! appium driver list --installed 2>&1 | grep -q xcuitest; then
    yellow "Instalando driver xcuitest..."; appium driver install xcuitest
  fi
  yellow "Instalando dependências Python..."
  "$PY" -m pip install --user -r "$DIR/requirements.txt"
  if [[ ! -f "$CONFIG" ]]; then
    cp "$DIR/config.example.env" "$CONFIG"
    yellow "Criei config.env. Preencha IPHONE_UDID, APPLE_TEAM_ID e WDA_BUNDLE_ID."
    echo "Dispositivos conectados:"; xcrun xctrace list devices 2>/dev/null | sed -n '/== Devices ==/,/== Simulators ==/p'
  fi
  chmod +x "$DIR/run.sh"
  green "Setup concluído. Próximo: ./run.sh doctor"
}

cmd_doctor() {
  bold "== Diagnóstico =="
  load_config; green "config.env ok (UDID ${IPHONE_UDID:0:8}…, Team $APPLE_TEAM_ID, WDA $WDA_BUNDLE_ID)"
  command -v appium >/dev/null && green "Appium $(appium --version 2>/dev/null)" || red "Appium não instalado"
  appium driver list --installed 2>&1 | grep -q xcuitest && green "Driver xcuitest instalado" || red "Driver xcuitest faltando"
  "$PY" -c "import appium, PIL" 2>/dev/null && green "Python: dependências ok" || red "Python: rode ./run.sh setup"
  appium_running && green "Appium rodando na porta $APPIUM_PORT" || yellow "Appium parado (o run.sh inicia sozinho)"
  check_device || true
  echo
  echo "Checklist no iPhone: desbloqueado, Bloqueio automático = Nunca, na tomada, TikTok aberto no Perfil."
}

with_runtime() {   # prepara tudo antes de falar com o iPhone
  load_config
  check_device || exit 1
  start_appium
}

cmd_dry_run() {
  with_runtime
  run_py "$DIR/tiktok_drafts_private.py" --dry-run --max 1 "$@"
}

cmd_run() {
  local n="${1:-100000}"; shift || true
  [[ "$n" =~ ^[0-9]+$ ]] || { red "Uso: ./run.sh run [N]"; exit 1; }
  with_runtime
  local log="$LOGS/run_$(date +%Y%m%d_%H%M%S).log"
  ln -sf "$(basename "$log")" "$LOGS/latest.log"
  bold "Publicando até $n rascunho(s) como PRIVADO. Log: ${log#$DIR/}"
  yellow "Não dê Ctrl+C durante um envio. Para parar com segurança, espere a linha 'publicado como privado'."
  # caffeinate: o Mac não dorme enquanto roda
  caffeinate -dims bash -c 'cd "$0" && PYTHONPATH="$1" PYTHONWARNINGS=ignore "$2" -u "$1/tiktok_drafts_private.py" --max "$3" 2>&1' \
    "$OUT" "$DIR" "$PY" "$n" | tee -a "$log"
  local rc=${PIPESTATUS[0]}
  echo
  if grep -q "\[PAROU\]" <(tail -20 "$log"); then
    red "Parou por segurança. Veja o print citado acima (em output/) e rode ./run.sh check."
  fi
  return "$rc"
}

cmd_check() {
  with_runtime
  run_py "$DIR/check_private.py"
  green "Prints salvos em output/ (check_publico_*.png e check_privado_*.png)."
}

cmd_inspect() {
  with_runtime
  run_py "$DIR/tiktok_drafts_private.py" --inspect --wait "${1:-0}"
}

cmd_log() {
  [[ -e "$LOGS/latest.log" ]] || { red "Nenhum log ainda."; exit 1; }
  tail -n 30 -f "$LOGS/latest.log"
}

case "${1:-}" in
  setup)    cmd_setup ;;
  doctor)   cmd_doctor ;;
  dry-run)  shift; cmd_dry_run "$@" ;;
  run)      shift; cmd_run "$@" ;;
  check)    cmd_check ;;
  inspect)  shift; cmd_inspect "$@" ;;
  log)      cmd_log ;;
  appium)   load_config; start_appium; APPIUM_STARTED_PID=""; echo "Appium fica rodando em segundo plano." ;;
  ""|-h|--help|help) usage ;;
  *) red "Comando desconhecido: $1"; usage; exit 1 ;;
esac
