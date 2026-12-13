@echo off
rem 지방재정365(lofin365) 수집 → data\lofin365.json 갱신 → GitHub 푸시
rem 사전 준비: 1) 레포를 이 PC에 clone  2) setx LOFIN365_KEY "인증키"  (한 번만, 창을 새로 열어야 적용)
rem 실행: 더블클릭 또는 작업 스케줄러에 주 1회 등록

cd /d "%~dp0.."

if "%LOFIN365_KEY%"=="" (
  echo [오류] LOFIN365_KEY 환경변수가 없습니다. setx LOFIN365_KEY "키" 로 등록하세요.
  exit /b 1
)

python scripts\fetch_lofin365.py
if errorlevel 1 (
  echo [오류] 수집 실패. 기존 파일은 유지됩니다.
  exit /b 1
)

git add data\lofin365.json
git diff --staged --quiet
if errorlevel 1 (
  git commit -m "data: lofin365 update %date%"
  git pull --rebase -q origin main
  git push -q origin HEAD:main
  echo [완료] lofin365 데이터 갱신 및 푸시 완료
) else (
  echo [완료] 변경 사항 없음
)
