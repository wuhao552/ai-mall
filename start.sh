#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT_DIR"

if (($# > 0)); then
  if [[ $# -eq 1 && ("$1" == "-h" || "$1" == "--help") ]]; then
    cat <<'EOF'
用法：./start.sh

一键启动本地真实环境：
  1. Spring Boot 后端（先打包，启动时由 Flyway 应用 commerce 迁移）
  2. FastAPI AI 服务（先执行 Alembic upgrade head）
  3. React 双前端（消费者端 5173、商家端 5174/merchant/）

前置条件：
  - 根目录已配置 .env（参考 .env.example）
  - PostgreSQL 已启动，commerce 和 agent 数据库已创建
  - 本机具备 JDK 21+、Python 3.12、Node.js 22.12+、pnpm

可选环境变量：
  STARTUP_TIMEOUT_SECONDS  服务健康检查超时秒数，默认 180

日志写入 logs/backend.log、logs/ai-agent.log、logs/frontend.log。
按 Ctrl+C 会停止本脚本启动的全部服务，不会停止外部 PostgreSQL。
EOF
    exit 0
  fi
  echo "错误：不支持参数 $*，直接运行 ./start.sh 即可。" >&2
  exit 2
fi

if [[ ! -f "$ROOT_DIR/.env" ]]; then
  echo "错误：未找到 $ROOT_DIR/.env，请先执行 cp .env.example .env 并填写配置。" >&2
  exit 1
fi

# 与项目 README 的约定一致：导出根目录 .env 供 Spring Boot、AI 服务和前端共同读取。
set -a
. "$ROOT_DIR/.env"
set +a

export SPRING_PROFILES_ACTIVE="${SPRING_PROFILES_ACTIVE:-local}"
export AGENT_ENV="${AGENT_ENV:-local}"
export BACKEND_PORT="${BACKEND_PORT:-8080}"
export AI_SERVICE_PORT="${AI_SERVICE_PORT:-8000}"

required_vars=(
  SPRING_DATASOURCE_URL
  SPRING_DATASOURCE_USERNAME
  SPRING_DATASOURCE_PASSWORD
  AGENT_DATABASE_URL
  INTERNAL_BACKEND_TOKEN
  INTERNAL_AGENT_TOKEN
  LLM_MODEL
  LLM_BASE_URL
  LLM_API_KEY
)
missing_vars=()
for var in "${required_vars[@]}"; do
  if [[ -z "${!var:-}" ]]; then
    missing_vars+=("$var")
  fi
done
if ((${#missing_vars[@]} > 0)); then
  printf '错误：.env 缺少必填配置：%s\n' "${missing_vars[*]}" >&2
  exit 1
fi
if [[ "$INTERNAL_BACKEND_TOKEN" == "$INTERNAL_AGENT_TOKEN" ]]; then
  echo "错误：INTERNAL_BACKEND_TOKEN 与 INTERNAL_AGENT_TOKEN 不能相同。" >&2
  exit 1
fi

for cmd in java curl node pnpm python3.12 setsid ps; do
  if ! command -v "$cmd" >/dev/null 2>&1; then
    echo "错误：未找到命令 $cmd，请先按 README 安装对应运行时。" >&2
    exit 1
  fi
done

# 先检查端口，绝不自动杀掉占用端口的其他进程。
if ! python3.12 - "$BACKEND_PORT" "$AI_SERVICE_PORT" <<'PY'
import socket
import sys

try:
    service_ports = [int(sys.argv[1]), int(sys.argv[2])]
except ValueError:
    print("错误：BACKEND_PORT 和 AI_SERVICE_PORT 必须是整数。", file=sys.stderr)
    sys.exit(1)

ports = service_ports + [5173, 5174]
if any(p < 1 or p > 65535 for p in ports) or len(set(ports)) != len(ports):
    print("错误：服务端口必须在 1-65535 之间且互不重复（含前端 5173/5174）。", file=sys.stderr)
    sys.exit(1)

busy = []
for port in sorted(set(ports)):
    addresses = [(socket.AF_INET, ("127.0.0.1", port))]
    if socket.has_ipv6:
        addresses.append((socket.AF_INET6, ("::1", port, 0, 0)))
    for family, address in addresses:
        sock = socket.socket(family, socket.SOCK_STREAM)
        sock.settimeout(0.3)
        try:
            if sock.connect_ex(address) == 0:
                busy.append(port)
                break
        finally:
            sock.close()

if busy:
    print(f"错误：以下端口已被占用：{', '.join(map(str, busy))}。请先停止旧进程后重试。", file=sys.stderr)
    sys.exit(1)
PY
then
  exit 1
fi

AI_DIR="$ROOT_DIR/ai-agent"
VENV_PY="$AI_DIR/.venv/bin/python"

if [[ ! -x "$VENV_PY" ]]; then
  echo "[1/5] 创建 AI 服务 Python 虚拟环境..."
  if ! (cd "$AI_DIR" && python3.12 -m venv .venv); then
    echo "错误：创建 .venv 失败，请参考 ai-agent/README.md 的 venv 安装说明。" >&2
    exit 1
  fi
fi

if ! (cd "$AI_DIR" && "$VENV_PY" -c "import commerce_agent, uvicorn" >/dev/null 2>&1); then
  echo "[1/5] 安装 AI 服务依赖..."
  if ! (cd "$AI_DIR" && "$VENV_PY" -m pip install -r requirements.lock && "$VENV_PY" -m pip install --no-deps -e .); then
    echo "错误：AI 服务依赖安装失败。" >&2
    exit 1
  fi
else
  echo "[1/5] AI 服务虚拟环境与依赖已就绪"
fi

if [[ ! -d "$ROOT_DIR/frontend/node_modules" ]]; then
  echo "[2/5] 安装前端依赖..."
  if ! (cd "$ROOT_DIR/frontend" && pnpm install --frozen-lockfile); then
    echo "错误：前端依赖安装失败。" >&2
    exit 1
  fi
else
  echo "[2/5] 前端依赖已就绪"
fi

echo "[3/5] 检查 PostgreSQL 连接并执行数据库迁移..."
if ! (cd "$AI_DIR" && "$VENV_PY" - <<'PY'
import os
import re

import psycopg
from sqlalchemy.engine import make_url

errors = []

agent_url = make_url(os.environ["AGENT_DATABASE_URL"])
try:
    with psycopg.connect(
        host=agent_url.host,
        port=agent_url.port or 5432,
        user=agent_url.username,
        password=agent_url.password,
        dbname=agent_url.database,
        connect_timeout=3,
    ) as conn:
        conn.execute("SELECT 1")
except Exception as exc:  # noqa: BLE001 - 不把含连接细节的原始异常直接写入日志
    errors.append(f"agent 库（{type(exc).__name__}）")

jdbc_match = re.match(r"jdbc:postgresql://([^:/]+)(?::(\d+))?/([^?]+)", os.environ["SPRING_DATASOURCE_URL"])
if not jdbc_match:
    errors.append("SPRING_DATASOURCE_URL 格式不是 jdbc:postgresql://...")
else:
    try:
        with psycopg.connect(
            host=jdbc_match.group(1),
            port=int(jdbc_match.group(2) or 5432),
            user=os.environ["SPRING_DATASOURCE_USERNAME"],
            password=os.environ["SPRING_DATASOURCE_PASSWORD"],
            dbname=jdbc_match.group(3),
            connect_timeout=3,
        ) as conn:
            conn.execute("SELECT 1")
    except Exception as exc:  # noqa: BLE001
        errors.append(f"commerce 库（{type(exc).__name__}）")

if errors:
    print("错误：数据库预检失败：" + "、".join(errors), file=sys.stderr)
    raise SystemExit(1)
print("commerce 与 agent 数据库连接正常")
PY
); then
  echo "请确认 PostgreSQL 已启动、commerce 和 agent 数据库已创建，且 .env 中的连接信息正确（详见 database/README.md）。" >&2
  exit 1
fi

if ! (cd "$AI_DIR" && "$VENV_PY" -m alembic upgrade head); then
  echo "错误：agent 数据库 Alembic 迁移失败。" >&2
  exit 1
fi

echo "[4/5] 打包 Spring Boot 后端（跳过测试，仅用于本地启动）..."
if ! (cd "$ROOT_DIR/backend" && ./mvnw -q -DskipTests package); then
  echo "错误：Spring Boot 后端打包失败，请检查 JDK 21+ 与 Maven 输出。" >&2
  exit 1
fi

JAR_FILE="$ROOT_DIR/backend/target/commerce-backend-0.1.0-SNAPSHOT.jar"
if [[ ! -f "$JAR_FILE" ]]; then
  echo "错误：未找到后端构建产物 $JAR_FILE" >&2
  exit 1
fi

LOG_DIR="$ROOT_DIR/logs"
mkdir -p "$LOG_DIR"
: >"$LOG_DIR/backend.log"
: >"$LOG_DIR/ai-agent.log"
: >"$LOG_DIR/frontend.log"

SERVICE_PIDS=()
SERVICE_NAMES=()
SERVICE_LOGS=()
CLEANING_UP=0

pid_running() {
  local state
  state="$(ps -o state= -p "$1" 2>/dev/null || true)"
  state="${state//[[:space:]]/}"
  [[ -n "$state" && "$state" != Z* ]]
}

cleanup() {
  local status=$?
  if [[ "$CLEANING_UP" -eq 1 ]]; then
    return
  fi
  CLEANING_UP=1
  trap - EXIT INT TERM

  if ((${#SERVICE_PIDS[@]} > 0)); then
    echo ""
    echo "正在停止本次启动的服务（外部 PostgreSQL 不受影响）..."
    local pid
    for pid in "${SERVICE_PIDS[@]}"; do
      kill -TERM -- "-$pid" 2>/dev/null || kill -TERM "$pid" 2>/dev/null || true
    done
    sleep 3
    for pid in "${SERVICE_PIDS[@]}"; do
      kill -KILL -- "-$pid" 2>/dev/null || true
      wait "$pid" 2>/dev/null || true
    done
    echo "已停止。"
  fi
  return "$status"
}

trap 'exit 130' INT
trap 'exit 143' TERM
trap cleanup EXIT

start_service() {
  local name="$1" workdir="$2" log_file="$3"
  shift 3
  # setsid 让每个服务拥有独立进程组，停止时能连同 Maven/Vite/Python 子进程一起清理。
  setsid bash -c 'cd "$1" && shift && exec "$@"' _ "$workdir" "$@" >>"$log_file" 2>&1 &
  local pid=$!
  SERVICE_PIDS+=("$pid")
  SERVICE_NAMES+=("$name")
  SERVICE_LOGS+=("$log_file")
}

dump_service_logs() {
  local log_file
  for log_file in "${SERVICE_LOGS[@]}"; do
    echo "----- $log_file（末尾 30 行）-----" >&2
    tail -n 30 "$log_file" >&2 || true
  done
}

echo "[5/5] 启动后端、AI 服务与前端..."
start_service "Spring Boot 后端" "$ROOT_DIR/backend" "$LOG_DIR/backend.log" java -jar "$JAR_FILE"
start_service "AI 服务" "$AI_DIR" "$LOG_DIR/ai-agent.log" \
  "$AI_DIR/.venv/bin/uvicorn" commerce_agent.main:create_app --factory \
  --host 127.0.0.1 --port "$AI_SERVICE_PORT" --no-access-log
start_service "前端双应用" "$ROOT_DIR/frontend" "$LOG_DIR/frontend.log" "$ROOT_DIR/frontend/start.sh"

STARTUP_TIMEOUT_SECONDS="${STARTUP_TIMEOUT_SECONDS:-180}"
if [[ ! "$STARTUP_TIMEOUT_SECONDS" =~ ^[0-9]+$ ]] || ((STARTUP_TIMEOUT_SECONDS <= 0)); then
  echo "错误：STARTUP_TIMEOUT_SECONDS 必须是正整数。" >&2
  exit 2
fi

backend_ready=0
ai_ready=0
storefront_ready=0
merchant_ready=0
deadline=$((SECONDS + STARTUP_TIMEOUT_SECONDS))

http_ok() {
  curl --noproxy '*' -fsS --max-time 2 -o /dev/null "$1" 2>/dev/null
}

echo "等待服务就绪（超时 ${STARTUP_TIMEOUT_SECONDS}s）..."
while ((backend_ready == 0 || ai_ready == 0 || storefront_ready == 0 || merchant_ready == 0)); do
  for i in "${!SERVICE_PIDS[@]}"; do
    if ! pid_running "${SERVICE_PIDS[$i]}"; then
      echo "错误：${SERVICE_NAMES[$i]} 提前退出。" >&2
      dump_service_logs
      exit 1
    fi
  done

  if ((backend_ready == 0)) && http_ok "http://localhost:${BACKEND_PORT}/readyz"; then
    backend_ready=1
    echo "  [就绪] Spring Boot 后端与 commerce 数据库"
  fi
  if ((ai_ready == 0)) && http_ok "http://localhost:${AI_SERVICE_PORT}/readyz"; then
    ai_ready=1
    echo "  [就绪] AI 服务与 agent 数据库"
  fi
  if ((storefront_ready == 0)) && http_ok "http://localhost:5173/"; then
    storefront_ready=1
    echo "  [就绪] 消费者端"
  fi
  if ((merchant_ready == 0)) && http_ok "http://localhost:5174/merchant/"; then
    merchant_ready=1
    echo "  [就绪] 商家端"
  fi

  if ((SECONDS >= deadline)); then
    echo "错误：等待服务就绪超时。" >&2
    dump_service_logs
    exit 1
  fi
  sleep 1
done

cat <<EOF

全部服务已启动（真实模式）：
  消费者端：http://localhost:5173/
  商家端：  http://localhost:5174/merchant/
  后端 API：http://localhost:${BACKEND_PORT}/readyz（文档：http://localhost:${BACKEND_PORT}/v3/api-docs）
  AI 服务： http://localhost:${AI_SERVICE_PORT}/healthz

日志文件（每次启动会重新清空）：
  tail -f logs/backend.log logs/ai-agent.log logs/frontend.log

按 Ctrl+C 停止本脚本启动的全部服务。
EOF

while true; do
  for i in "${!SERVICE_PIDS[@]}"; do
    if ! pid_running "${SERVICE_PIDS[$i]}"; then
      echo "错误：${SERVICE_NAMES[$i]} 在运行期间意外退出。" >&2
      dump_service_logs
      exit 1
    fi
  done
  sleep 2
done
