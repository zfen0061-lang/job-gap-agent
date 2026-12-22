@echo off
setlocal
cd /d "%~dp0"
set "PY=python"
if exist ".venv\Scripts\python.exe" set "PY=.venv\Scripts\python.exe"
"%PY%" -B -c "from web_app import create_app; from werkzeug.serving import make_server; import webbrowser; server=make_server('127.0.0.1',8767,create_app(),threaded=True); print('Job Gap Agent: http://127.0.0.1:8767/   Ctrl+C to stop', flush=True); webbrowser.open('http://127.0.0.1:8767/'); server.serve_forever()"
if errorlevel 1 (
  echo Check that Python and requirements.txt are installed and port 8767 is free.
  pause
)
