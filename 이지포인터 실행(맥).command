#!/bin/bash
# 이지포인터 맥용 실행 파일: 처음 한 번은 전용 파이썬 환경을 만들고 PySide6를 설치한다(1~2분).
cd "$(dirname "$0")" || exit 1
V="$HOME/.easypointer-venv"
if ! command -v python3 >/dev/null 2>&1; then
  echo "python3가 없습니다. 터미널에서 'xcode-select --install'을 먼저 실행해 주세요."
  read -r -p "엔터를 누르면 닫힙니다."
  exit 1
fi
[ -x "$V/bin/python" ] || python3 -m venv "$V" || { echo "파이썬 환경을 만들지 못했습니다."; read -r; exit 1; }
if ! "$V/bin/python" -c "import PySide6" >/dev/null 2>&1; then
  echo "처음 실행이라 필요한 도구(PySide6)를 설치합니다. 1~2분 걸려요..."
  "$V/bin/python" -m pip install --quiet PySide6-Essentials || { echo "설치에 실패했습니다. 인터넷 연결을 확인해 주세요."; read -r; exit 1; }
fi
nohup "$V/bin/python" easypointer.pyw "$@" >/tmp/easypointer.log 2>&1 &
echo "이지포인터를 켰습니다. 이 창은 닫아도 됩니다."
