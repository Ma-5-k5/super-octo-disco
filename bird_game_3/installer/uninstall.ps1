# BIRD GAME 3 — удаление (кладётся установщиком в папку игры).
$ErrorActionPreference = "Continue"
Add-Type -AssemblyName System.Windows.Forms
$GameName = "BIRD GAME 3"
$dir = Split-Path -Parent $MyInvocation.MyCommand.Path
$info = $null
try { $info = Get-Content (Join-Path $dir "install_info.json") -Raw -Encoding UTF8 | ConvertFrom-Json } catch {}

$save = Join-Path $dir "game\save.json"
$msg = "Удалить $GameName из`n$dir ?"
$buttons = "OKCancel"
if (Test-Path $save) {
    $msg += "`n`nСохранить копию прогресса (save.json) в папке «Документы»?`nДа — удалить игру и сохранить копию`nНет — удалить всё"
    $buttons = "YesNoCancel"
}
$r = [System.Windows.Forms.MessageBox]::Show($msg, "Удаление $GameName", $buttons, "Question")
if ($r -eq "Cancel") { exit 0 }

Get-Process -ErrorAction SilentlyContinue | Where-Object { $_.Path -and $_.Path.StartsWith($dir, [StringComparison]::OrdinalIgnoreCase) } |
    ForEach-Object { try { $_.Kill(); $_.WaitForExit(3000) } catch {} }

if ($r -eq "Yes" -and (Test-Path $save)) {
    $docs = Join-Path ([Environment]::GetFolderPath("MyDocuments")) "BIRD GAME 3"
    New-Item -ItemType Directory -Force -Path $docs | Out-Null
    $stamp = Get-Date -Format "yyyy-MM-dd_HH-mm"
    Copy-Item $save (Join-Path $docs "save_$stamp.json") -Force
}

# ярлыки
$desk = Join-Path ([Environment]::GetFolderPath("Desktop")) "$GameName.lnk"
$menu = Join-Path ([Environment]::GetFolderPath("Programs")) $GameName
foreach ($p in @($desk, $menu)) { if (Test-Path $p) { Remove-Item $p -Recurse -Force } }
if ($info -and $info.shortcuts) { foreach ($p in $info.shortcuts) { if ($p -and (Test-Path $p)) { Remove-Item $p -Recurse -Force } } }

# отдельный Python, который ставил установщик
if ($info -and $info.private_python -and $info.python_version) {
    $keys = Get-ChildItem "HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall" -ErrorAction SilentlyContinue
    foreach ($k in $keys) {
        $p = Get-ItemProperty $k.PSPath -ErrorAction SilentlyContinue
        if ($p.DisplayName -like "Python $($info.python_version) (64-bit)" -and $p.QuietUninstallString) {
            $cmd = $p.QuietUninstallString
            try { Start-Process -FilePath $env:ComSpec -ArgumentList "/d /c `"$cmd`"" -Wait -WindowStyle Hidden } catch {}
            break
        }
    }
}

Remove-Item "HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\BirdGame3" -Recurse -Force -ErrorAction SilentlyContinue

Set-Location $env:TEMP
Remove-Item $dir -Recurse -Force -ErrorAction SilentlyContinue
if (Test-Path $dir) {
    # файл скрипта мог быть занят — доудалить после выхода
    Start-Process -FilePath $env:ComSpec -ArgumentList "/d /c ping 127.0.0.1 -n 3 >nul & rmdir /s /q `"$dir`"" -WindowStyle Hidden
}
[System.Windows.Forms.MessageBox]::Show("$GameName удалена.", "Удаление $GameName", "OK", "Information") | Out-Null
