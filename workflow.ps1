$ErrorActionPreference = "Stop"
$scriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$scriptPath = Join-Path $scriptDir "workflow.py"
if (Get-Command py -ErrorAction SilentlyContinue) {
  py $scriptPath @args
} elseif (Get-Command python -ErrorAction SilentlyContinue) {
  python $scriptPath @args
} else {
  throw "Python launcher not found. Install Python 3."
}
