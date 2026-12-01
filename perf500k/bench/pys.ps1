$ProgressPreference='SilentlyContinue'
foreach ($c in @('py -3','python','python3')) {
  try { $v = & cmd /c "$c --version 2>&1"; "$c => $v" } catch { "$c => FAILED" }
}
'--- where ---'
cmd /c "where python 2>&1"
cmd /c "where py 2>&1"
'--- launcher test ---'
cmd /c "py -3 -c \"import sys; print(sys.version); print(sys.executable)\" 2>&1"
'--- other pythons ---'
Get-ChildItem C:\ -Directory -Filter 'Python*' -ErrorAction SilentlyContinue | Select-Object -ExpandProperty FullName
Get-ChildItem 'C:\Users\babys\AppData\Local\Programs\Python' -Directory -ErrorAction SilentlyContinue | Select-Object -ExpandProperty FullName
