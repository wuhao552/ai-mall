#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(dirname "$SCRIPT_DIR")"
cd "$SCRIPT_DIR"

if (($# > 0)); then
  if [[ $# -eq 1 && ("$1" == "-h" || "$1" == "--help") ]]; then
    echo "用法：./start.sh"
    echo "启动真实前端（同时启动消费者端和商家端，不启动后端服务）。"
    exit 0
  fi
  echo "错误：该脚本只启动真实前端，不接受其他参数。" >&2
  exit 2
fi

if ! command -v node >/dev/null 2>&1; then
  echo "错误：未找到 node，请先安装 Node.js 22.12 或更高版本。" >&2
  exit 1
fi

node -e '
const [major, minor] = process.versions.node.split(".").map(Number);
if (major < 22 || (major === 22 && minor < 12)) {
  console.error(`错误：需要 Node.js 22.12 或更高版本，当前版本为 ${process.versions.node}。`);
  process.exit(1);
}
'

if ! command -v pnpm >/dev/null 2>&1; then
  echo "错误：未找到 pnpm，请先执行 npm install -g pnpm@12.30.1（或启用 corepack）。" >&2
  exit 1
fi

if [[ ! -d node_modules ]]; then
  echo "未检测到 node_modules，正在按锁文件安装依赖..."
  pnpm install --frozen-lockfile
fi

if [[ ! -f "$ROOT_DIR/.env" ]]; then
  echo "提示：未找到 $ROOT_DIR/.env，将使用默认代理地址（API: http://localhost:8080，Agent: http://localhost:8000）。"
fi

echo "正在启动真实前端（/api 代理到 Spring Boot，/agent 代理到 AI 服务）："
echo "消费者端：http://localhost:5173/"
echo "商家端：http://localhost:5174/merchant/"

# exec 让 pnpm 直接接管当前进程，Ctrl+C / SIGTERM 能传递给 Vite 子进程。
exec pnpm dev
