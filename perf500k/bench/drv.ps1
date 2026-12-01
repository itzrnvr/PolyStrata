$ProgressPreference='SilentlyContinue'
'--- nvidia-smi ---'
nvidia-smi | Select-Object -First 12
'--- deploy BUILD.json ---'
Get-Content D:\PolyStrata-deploy\engine\BUILD.json -Raw -ErrorAction SilentlyContinue
'--- CUDA installs ---'
Get-ChildItem 'C:\Program Files\NVIDIA GPU Computing Toolkit\CUDA' -Directory -ErrorAction SilentlyContinue | Select-Object -ExpandProperty Name
'--- nvcuda.dll in System32 ---'
(Get-Item C:\Windows\System32\nvcuda.dll -ErrorAction SilentlyContinue) | Select-Object Name,Length,@{n='ver';e={$_.VersionInfo.FileVersion}}
'--- deploy exe modules: cudart? ---'
