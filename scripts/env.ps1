# Dot-source in PowerShell: . .\scripts\env.ps1
$E = "$env:USERPROFILE\miniforge3\envs\gisnav"; $T = "$env:USERPROFILE\gisnav-tools"
$env:PATH = "$E;$E\Library\bin;$E\Scripts;$T\pmtiles;$T;$T\spreet;$env:PATH"
$env:GDAL_DATA = "$E\Library\share\gdal"; $env:PROJ_DATA = "$E\Library\share\proj"
$env:JAVA_HOME = "$E\Library"; $env:PYTHONUTF8 = "1"
