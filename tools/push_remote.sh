#!/usr/bin/env bash
# 把 CubeBridge 完整推送到公开仓库（保留全部连续提交与 tag）。
# 用法：bash tools/push_remote.sh <仓库URL>
# 例：  bash tools/push_remote.sh https://gitee.com/<用户名>/cubebridge.git
#       bash tools/push_remote.sh https://github.com/<用户名>/cubebridge.git
#
# 推送属于公开发布，执行前请确认仓库 URL 正确、且本机已登录对应平台
# （Gitee/GitHub 凭据管理器或 gh auth login）。

set -euo pipefail

if [ $# -ne 1 ]; then
	echo "用法：bash tools/push_remote.sh <仓库URL>" >&2
	exit 2
fi

URL="$1"
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

echo "仓库：$URL"
echo "本地提交数：$(git rev-list --count HEAD)"
echo "tag：$(git tag -l | tr '\n' ' ')"
echo "工作区：$(git status --porcelain | wc -l) 个未提交文件"

if [ -n "$(git status --porcelain)" ]; then
	echo "工作区不干净，先提交再推送" >&2
	exit 1
fi

if ! git remote get-url origin >/dev/null 2>&1; then
	git remote add origin "$URL"
	echo "已添加 origin"
else
	OLD="$(git remote get-url origin)"
	if [ "$OLD" != "$URL" ]; then
		git remote set-url origin "$URL"
		echo "已更新 origin：$OLD -> $URL"
	fi
fi

echo "推送分支与 tag……"
# 若当前环境需要代理（如本机 7897 SOCKS5），可通过环境变量传入：
#   GIT_PROXY_URL=socks5://127.0.0.1:7897 bash tools/push_remote.sh <URL>
PROXY_ARGS=()
if [ -n "${GIT_PROXY_URL:-}" ]; then
	PROXY_ARGS=(-c "http.proxy=$GIT_PROXY_URL" -c "https.proxy=$GIT_PROXY_URL")
fi
git "${PROXY_ARGS[@]}" push -u origin main
git "${PROXY_ARGS[@]}" push origin v0.1.2

echo "完成。公开链接：$URL"
