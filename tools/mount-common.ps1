# Portable mount entrypoint for agent-commons.
$ErrorActionPreference = 'Stop'

$config = Join-Path $PSScriptRoot '..\mount.config.json'
$engine = Join-Path $PSScriptRoot 'mount_common.py'
$argv = @($args)
$action = if ($argv.Count -gt 0) { [string] $argv[0] } else { 'check' }
[string[]] $rest = @()
if ($argv.Count -gt 1) { $rest = @($argv[1..($argv.Count - 1)]) }
& python $engine $action '--config' $config @rest
$code = $LASTEXITCODE
if ($null -eq $code) { $code = 2 }
exit $code
