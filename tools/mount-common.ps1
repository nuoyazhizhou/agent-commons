$config = Join-Path $PSScriptRoot "..\mount.config.json"
python C:\git_work\agent-commons\tools\mount_common.py $args[0] --config $config @($args[1..($args.Count-1)])
