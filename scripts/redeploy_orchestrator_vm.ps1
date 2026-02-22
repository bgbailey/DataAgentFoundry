param(
    [string]$ResourceGroup = "rg-dataagentfoundry-demo",
    [string]$VmName = "dagentfndry-vm",
    [string]$RepoRoot = "c:/dev/DataAgentFoundry"
)

$ErrorActionPreference = "Stop"

$mainPath = Join-Path $RepoRoot "orchestrator/main.py"
$toolsPath = Join-Path $RepoRoot "orchestrator/tools.py"

if (!(Test-Path $mainPath) -or !(Test-Path $toolsPath)) {
    throw "Could not find orchestrator files under $RepoRoot"
}

$main = Get-Content -Raw $mainPath
$tools = Get-Content -Raw $toolsPath

$remoteScript = @"
set -e

cat > /home/azureuser/DataAgentFoundry/orchestrator/main.py <<'PYMAIN'
$main
PYMAIN

cat > /home/azureuser/DataAgentFoundry/orchestrator/tools.py <<'PYTOOLS'
$tools
PYTOOLS

cd /home/azureuser/DataAgentFoundry
pkill -f 'python.*main.py' || true
sleep 2
. .venv/bin/activate
cd orchestrator
nohup python main.py > /tmp/server.log 2>&1 &
sleep 4
curl -s http://localhost:8000/health
"@

$tmpScript = Join-Path $RepoRoot "temp_vm_redeploy.sh"
Set-Content -Path $tmpScript -Value $remoteScript -NoNewline

try {
    az vm run-command invoke `
        -g $ResourceGroup `
        -n $VmName `
        --command-id RunShellScript `
        --scripts "@$tmpScript" `
        --query "value[0].message" `
        -o tsv

    Write-Host ""
    Write-Host "Demo URL: http://172.182.228.151:8000"
    Write-Host "Health:   http://172.182.228.151:8000/health"
}
finally {
    if (Test-Path $tmpScript) {
        Remove-Item $tmpScript -Force
    }
}
