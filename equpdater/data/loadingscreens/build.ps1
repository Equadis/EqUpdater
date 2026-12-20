# Builds EqLoadingScreens.dll (32-bit) with llvm-mingw. usage: .\build.ps1 -Toolchain <llvm-mingw\bin> [-Out <dir>]
param([Parameter(Mandatory)][string]$Toolchain, [string]$Out = "")
$cc = Join-Path $Toolchain 'i686-w64-mingw32-clang++.exe'
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
if (-not $Out) { $Out = "$here\bin" }
New-Item -ItemType Directory -Force $Out | Out-Null
& $cc -std=c++17 -O2 -shared -static -w -I"$here\source" -o "$Out\EqLoadingScreens.dll" "$here\source\EqLoadingScreens.cpp" "$here\source\EqLoadingScreensMVP.cpp"
if ($LASTEXITCODE -ne 0) { throw "build failed" }
Get-Item "$Out\EqLoadingScreens.dll" | Select-Object Name, Length
