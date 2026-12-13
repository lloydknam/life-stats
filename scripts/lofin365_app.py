"""지방재정365 자동 갱신 프로그램 (Windows용 .exe로 빌드됨).

- 창에서 인증키와 GitHub 토큰을 한 번 입력 → 저장됨
- [지금 갱신] 버튼: lofin365 호출 → data/lofin365.json 생성 → GitHub 레포에 업로드
- 설정 파일은 PC의 %APPDATA%\\life-stats-lofin365\\config.json 에만 저장 (레포에 올라가지 않음)
"""
import base64
import json
import os
import sys
import threading
import time
import tkinter as tk
import urllib.error
import urllib.parse
import urllib.request
from tkinter import scrolledtext

REPO = "lloydknam/life-stats"
BRANCH = "main"
TARGET = "data/lofin365.json"
HUB = "https://www.lofin365.go.kr/lf/hub/"
PAGE_SIZE = 100
TIMEOUT = 60
RETRIES = 3

CFG_DIR = os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~"), "life-stats-lofin365")
CFG_PATH = os.path.join(CFG_DIR, "config.json")


def resource(name):
    """PyInstaller로 묶였을 때와 일반 실행 모두에서 파일 경로를 찾는다."""
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, name)


def load_config():
    try:
        with open(CFG_PATH, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def save_config(cfg):
    os.makedirs(CFG_DIR, exist_ok=True)
    with open(CFG_PATH, "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)


# ---------- lofin365 수집 ----------

def call_hub(code, key, params):
    q = {"Key": key, "Type": "json", "pIndex": 1, "pSize": PAGE_SIZE, **params}
    url = HUB + code + "?" + urllib.parse.urlencode(q)
    req = urllib.request.Request(url, headers={"User-Agent": "life-stats-lofin365/1.0"})
    last = None
    for attempt in range(RETRIES):
        try:
            with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
                return json.loads(r.read().decode("utf-8"))
        except OSError as e:  # 타임아웃·연결 오류는 재시도
            last = e
            time.sleep(3 * (attempt + 1))
    raise last


def extract_rows(payload, code):
    body = payload.get(code) or next((v for v in payload.values() if isinstance(v, list)), [])
    total, rows, result = None, [], None
    for part in body:
        if not isinstance(part, dict):
            continue
        for h in part.get("head", []) or []:
            if "list_total_count" in h:
                total = h["list_total_count"]
            if "RESULT" in h:
                result = h["RESULT"].get("CODE")
        if "row" in part:
            rows = part["row"]
    return total, rows, result


def fetch_all(key, log):
    with open(resource("lofin365.json"), encoding="utf-8") as f:
        cfg = json.load(f)
    result = {"updated": time.strftime("%Y-%m-%d"), "datasets": {}}
    failed = []
    for ds in cfg["datasets"]:
        rows_all = []
        try:
            for fyr in ds.get("years", cfg["years"]):
                page = 1
                while True:
                    params = {**ds.get("params", {}), "fyr": fyr, "pIndex": page}
                    payload = call_hub(ds["code"], key, params)
                    total, rows, res = extract_rows(payload, ds["code"])
                    if res and res != "INFO-000":
                        raise RuntimeError(f"{fyr}년: {res}")
                    rows_all.extend(rows)
                    if not rows or total is None or page * PAGE_SIZE >= int(total):
                        break
                    page += 1
            result["datasets"][ds["id"]] = {"code": ds["code"], "rows": rows_all}
            log(f"{ds['name']}: {len(rows_all)}행 수집")
        except Exception as e:
            failed.append(ds["name"])
            log(f"{ds['name']} 실패: {e}")
    if not result["datasets"]:
        raise RuntimeError("수집된 데이터가 없습니다. 인증키와 인터넷 연결을 확인하세요.")
    if failed:
        log("일부 실패: " + ", ".join(failed))
    return json.dumps(result, ensure_ascii=False).encode("utf-8")


# ---------- GitHub 업로드 ----------

def gh_request(method, url, token, body=None):
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(url, data=data, method=method, headers={
        "Authorization": "Bearer " + token,
        "Accept": "application/vnd.github+json",
        "User-Agent": "life-stats-lofin365/1.0",
    })
    if data is not None:
        req.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
            return r.status, json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        return e.code, {}


def upload(token, content):
    url = f"https://api.github.com/repos/{REPO}/contents/{TARGET}"
    st, info = gh_request("GET", url + "?ref=" + BRANCH, token)
    body = {
        "message": "data: lofin365 update " + time.strftime("%Y-%m-%d"),
        "content": base64.b64encode(content).decode("ascii"),
        "branch": BRANCH,
    }
    if st == 200 and info.get("sha"):
        body["sha"] = info["sha"]
    st, _ = gh_request("PUT", url, token, body)
    if st not in (200, 201):
        if st == 401:
            raise RuntimeError("GitHub 토큰이 잘못됐습니다(401). 토큰을 다시 입력하세요.")
        if st == 403:
            raise RuntimeError("GitHub 권한이 없습니다(403). 토큰에 Contents 쓰기 권한이 있는지 확인하세요.")
        raise RuntimeError(f"GitHub 업로드 실패 (코드 {st})")


# ---------- 화면 ----------

class App:
    def __init__(self, root):
        self.root = root
        root.title("지방재정365 자동 갱신")
        root.geometry("560x420")
        cfg = load_config()

        pad = {"padx": 12, "pady": 4, "sticky": "we"}
        tk.Label(root, text="lofin365 인증키").grid(row=0, column=0, sticky="w", padx=12, pady=(12, 0))
        self.key = tk.Entry(root, show="*", width=60)
        self.key.insert(0, cfg.get("key", ""))
        self.key.grid(row=1, column=0, **pad)

        tk.Label(root, text="GitHub 토큰 (Contents 쓰기 권한)").grid(row=2, column=0, sticky="w", padx=12)
        self.token = tk.Entry(root, show="*", width=60)
        self.token.insert(0, cfg.get("token", ""))
        self.token.grid(row=3, column=0, **pad)

        self.btn = tk.Button(root, text="지금 갱신", font=("맑은 고딕", 12, "bold"), height=2,
                             command=self.start)
        self.btn.grid(row=4, column=0, padx=12, pady=12, sticky="we")

        self.log = scrolledtext.ScrolledText(root, height=12, state="disabled")
        self.log.grid(row=5, column=0, padx=12, pady=(0, 12), sticky="nsew")
        root.columnconfigure(0, weight=1)
        root.rowconfigure(5, weight=1)

    def write(self, msg):
        def _do():
            self.log.configure(state="normal")
            self.log.insert("end", time.strftime("%H:%M:%S ") + msg + "\n")
            self.log.see("end")
            self.log.configure(state="disabled")
        self.root.after(0, _do)

    def start(self):
        key = self.key.get().strip()
        token = self.token.get().strip()
        if not key or not token:
            self.write("인증키와 GitHub 토큰을 모두 입력하세요.")
            return
        save_config({"key": key, "token": token})
        self.btn.configure(state="disabled", text="갱신 중...")
        threading.Thread(target=self.run, args=(key, token), daemon=True).start()

    def run(self, key, token):
        try:
            self.write("lofin365에서 데이터를 가져오는 중...")
            content = fetch_all(key, self.write)
            self.write("GitHub에 업로드하는 중...")
            upload(token, content)
            self.write("완료: GitHub 레포에 반영됐습니다.")
        except Exception as e:
            self.write("오류: " + str(e))
        finally:
            self.root.after(0, lambda: self.btn.configure(state="normal", text="지금 갱신"))


if __name__ == "__main__":
    root = tk.Tk()
    App(root)
    root.mainloop()
