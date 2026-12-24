# After placing the 1.7B GGUF at results\autosre-sre-1b.gguf: registers it in Ollama and runs the eval (2 runs/incident).
# Usage (from D:\AutoSRE):  powershell -File scripts\run_1b_eval.ps1
$ErrorActionPreference = "Stop"
Set-Location D:\AutoSRE
if (-not (Test-Path results\autosre-sre-1b.gguf)) { throw "results\autosre-sre-1b.gguf missing" }
$ollama = "$env:LOCALAPPDATA\Programs\Ollama\ollama.exe"
try { Invoke-RestMethod http://localhost:11434/api/tags | Out-Null } catch { Start-Process $ollama -ArgumentList serve -WindowStyle Hidden; Start-Sleep 8 }
& $ollama create autosre-sre-1b -f results\Modelfile-1b
$env:KUBECONFIG = (k3d kubeconfig write autosre)
$env:AUTOSRE_MODEL = "autosre-sre-1b"; $env:AUTOSRE_SETTLE = "15"; $env:AUTOSRE_CLEAR = "90"
Start-Process -FilePath .\.venv\Scripts\python.exe -ArgumentList "harness/run.py","--fixer","agent","--repeat","2" -WindowStyle Hidden -RedirectStandardOutput results\ft1b-eval.log -RedirectStandardError results\ft1b-eval.err
"eval started; rows append to results\runs.jsonl"
