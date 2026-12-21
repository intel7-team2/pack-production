# panel_build — 현장 패널 · 서버용 exe 만들기

현장 PC(Win7 32비트 패널 포함)에는 파이썬이 없어서 `panel`을 PyInstaller로 묶는다.

## 만들기 (32비트, Win7에서도 돎)

1. 파이썬 3.8 **32비트**(Win7을 지원하는 마지막 판)에 `pyinstaller`를 깐다.
2. 화면 파일을 먼저 만든다: `py -3 panel/web/make_static.py` → `panel/static/index.html`
3. 이 폴더에서 `pyinstaller panel.spec` (저장소 맨 위를 `PYTHONPATH`에). 임시 폴더(`TEMP`)는 공간이 넉넉한 드라이브로.
4. `dist/panel/`에 아래를 같이 넣는다.
   - `panel.toml`, `bridge/config/pack_line.toml`
   - Win7용 UCRT DLL (`api-ms-win-*.dll`, `ucrtbase.dll`). Win10 PC의 DLL은 Win7에서 안 맞을 수 있다 → Win7에서 도는 프로그램(예: Java 8 `bin`)에 들어 있는 것을 쓴다.
   - bat 파일 (`1_PC서버_시작.bat` 등, 현장 배포 폴더 참고)

## 시험

- 만든 exe를 `panel.exe --fake`로 켜서 화면이 뜨는지 본다 (PLC에 안 붙음).
- 실물은 PLC 열기 설정 5030을 다른 클라이언트가 쓰고 있지 않은지 먼저 본다.

빌드 결과(`dist` · `work*` · `win7_*` 등)는 올리지 않는다 (`.gitignore`).
