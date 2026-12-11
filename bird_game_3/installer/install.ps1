# BIRD GAME 3 — установщик для Windows (PowerShell 5.1+, окно на WinForms).
# Запуск: двойной щелчок по INSTALL.bat в папке игры.
#
# Что делает:
#   1. Находит Python 3.10–3.13 (64-бит) или скачивает отдельный Python 3.12 в папку игры
#      (тихая установка «только для меня», PATH и системные настройки не трогаются).
#   2. Создаёт виртуальное окружение и ставит библиотеки из requirements.txt (Ursina, NumPy, Pillow…).
#   3. Копирует игру в выбранную папку (сохранение и звук при переустановке не трогаются).
#   4. Записывает настройки первого запуска (графика, режим окна, громкость), рисует иконку,
#      по желанию заранее синтезирует музыку и звуки.
#   5. Ярлыки на рабочем столе и в «Пуске», запись в «Приложения и возможности», деинсталлятор.

param([switch]$Silent, [string]$Dir = "", [string]$Quality = "medium", [string]$Window = "windowed")

$ErrorActionPreference = "Stop"
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing
[System.Windows.Forms.Application]::EnableVisualStyles()
try { [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12 } catch {}

$GameName   = "BIRD GAME 3"
$GameVer    = "3.10"
$PyVersion  = "3.12.10"
$PyUrl      = "https://www.python.org/ftp/python/$PyVersion/python-$PyVersion-amd64.exe"
$SrcDir     = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
$DefaultDir = Join-Path $env:LOCALAPPDATA "Programs\BirdGame3"
$GameFiles  = @("main.py", "data.py", "save.py", "audio.py", "models.py", "world.py", "entities.py",
                "abilities.py", "ai.py", "battle.py", "ui.py", "display.py", "requirements.txt")

$script:Cancel  = $false
$script:Busy    = $false
$script:LogFile = $null
$script:Proc    = $null

# ── цвета окна ──────────────────────────────────────────────────────────────
$cBg    = [System.Drawing.Color]::FromArgb(7, 9, 18)
$cPanel = [System.Drawing.Color]::FromArgb(17, 24, 44)
$cText  = [System.Drawing.Color]::FromArgb(226, 232, 240)
$cDim   = [System.Drawing.Color]::FromArgb(148, 163, 184)
$cCyan  = [System.Drawing.Color]::FromArgb(34, 211, 238)
$cGreen = [System.Drawing.Color]::FromArgb(74, 222, 128)
$cRed   = [System.Drawing.Color]::FromArgb(248, 113, 113)

# ── поиск Python ────────────────────────────────────────────────────────────
function Test-Python([string]$exe, [string[]]$pre = @()) {
    try {
        $pyArgs = $pre + @("-c", "import sys,struct;print(sys.executable);print('%d.%d'%sys.version_info[:2]);print(struct.calcsize('P')*8)")
        $out = & $exe @pyArgs 2>$null
        if ($LASTEXITCODE -ne 0 -or -not $out -or $out.Count -lt 3) { return $null }
        $path = "$($out[0])".Trim(); $ver = "$($out[1])".Trim(); $bits = "$($out[2])".Trim()
        if ($path -like "*\WindowsApps\*") { return $null }
        $v = [version]$ver
        if ($bits -ne "64" -or $v -lt [version]"3.10" -or $v -gt [version]"3.13") { return $null }
        return [pscustomobject]@{ Path = $path; Version = $ver }
    } catch { return $null }
}

function Find-Python {
    if (Get-Command py -ErrorAction SilentlyContinue) {
        foreach ($v in @("3.12", "3.13", "3.11", "3.10")) {
            $r = Test-Python "py" @("-$v")
            if ($r) { return $r }
        }
    }
    foreach ($name in @("python", "python3")) {
        $cmd = Get-Command $name -ErrorAction SilentlyContinue
        if ($cmd) {
            $r = Test-Python $cmd.Source
            if ($r) { return $r }
        }
    }
    foreach ($root in @("$env:LOCALAPPDATA\Programs\Python", "$env:ProgramFiles", "$env:ProgramFiles\Python")) {
        if (-not (Test-Path $root)) { continue }
        foreach ($d in Get-ChildItem $root -Directory -Filter "Python3*" -ErrorAction SilentlyContinue | Sort-Object Name -Descending) {
            $exe = Join-Path $d.FullName "python.exe"
            if (Test-Path $exe) { $r = Test-Python $exe; if ($r) { return $r } }
        }
    }
    return $null
}

# ── журнал ──────────────────────────────────────────────────────────────────
function Log([string]$msg, [string]$kind = "") {
    $line = $msg.TrimEnd()
    if ($script:LogFile) { try { Add-Content -Path $script:LogFile -Value $line -Encoding UTF8 } catch {} }
    if ($Silent) { Write-Host $line; return }
    $box = $script:LogBox
    $box.SelectionStart = $box.TextLength
    $box.SelectionLength = 0
    $box.SelectionColor = $(if ($kind -eq "ok") { $cGreen } elseif ($kind -eq "err") { $cRed } elseif ($kind -eq "head") { $cCyan } else { $cDim })
    $box.AppendText($line + "`r`n")
    $box.ScrollToCaret()
    [System.Windows.Forms.Application]::DoEvents()
}

function Set-Progress([int]$v, [string]$status) {
    if ($Silent) { return }
    $script:Bar.Value = [Math]::Max(0, [Math]::Min(100, $v))
    if ($status) { $script:StatusLbl.Text = $status }
    [System.Windows.Forms.Application]::DoEvents()
}

function Pump { if (-not $Silent) { [System.Windows.Forms.Application]::DoEvents() } }

# ── запуск процесса с выводом в журнал ──────────────────────────────────────
function Invoke-Logged([string]$exe, [string]$arguments) {
    $psi = New-Object System.Diagnostics.ProcessStartInfo
    $psi.FileName = $env:ComSpec
    $psi.Arguments = "/d /s /c `"`"$exe`" $arguments 2>&1`""
    $psi.UseShellExecute = $false
    $psi.RedirectStandardOutput = $true
    $psi.CreateNoWindow = $true
    $psi.StandardOutputEncoding = [System.Text.Encoding]::UTF8
    $psi.EnvironmentVariables["PYTHONIOENCODING"] = "utf-8"
    $psi.EnvironmentVariables["PYTHONUTF8"] = "1"
    $psi.EnvironmentVariables["PIP_DISABLE_PIP_VERSION_CHECK"] = "1"
    $p = [System.Diagnostics.Process]::Start($psi)
    $script:Proc = $p
    $task = $p.StandardOutput.ReadLineAsync()
    while ($true) {
        if ($script:Cancel) { try { $p.Kill() } catch {}; throw "Установка отменена" }
        if ($task.IsCompleted) {
            $line = $task.Result
            if ($null -eq $line) { break }
            if ($line.Trim()) { Log ("  " + $line) }
            $task = $p.StandardOutput.ReadLineAsync()
        } else {
            Pump
            Start-Sleep -Milliseconds 25
        }
    }
    $p.WaitForExit()
    $script:Proc = $null
    return $p.ExitCode
}

function Download([string]$url, [string]$dest, [int]$p0, [int]$p1) {
    $req = [System.Net.HttpWebRequest]::Create($url)
    $req.UserAgent = "BirdGame3-Installer"
    $resp = $req.GetResponse()
    $total = $resp.ContentLength
    $in = $resp.GetResponseStream()
    $out = [System.IO.File]::Create($dest)
    try {
        $buf = New-Object byte[] 262144
        $done = 0
        $tick = [Environment]::TickCount
        while (($n = $in.Read($buf, 0, $buf.Length)) -gt 0) {
            if ($script:Cancel) { throw "Установка отменена" }
            $out.Write($buf, 0, $n)
            $done += $n
            if ([Environment]::TickCount - $tick -gt 120) {
                $tick = [Environment]::TickCount
                $k = $(if ($total -gt 0) { $done / $total } else { 0 })
                Set-Progress ($p0 + ($p1 - $p0) * $k) ("Скачивание Python: {0:N1} из {1:N1} МБ" -f ($done / 1MB), ($total / 1MB))
            }
        }
    } finally { $out.Close(); $in.Close(); $resp.Close() }
}

function New-Shortcut([string]$path, [string]$target, [string]$arguments, [string]$workdir, [string]$icon, [string]$desc) {
    $ws = New-Object -ComObject WScript.Shell
    $lnk = $ws.CreateShortcut($path)
    $lnk.TargetPath = $target
    $lnk.Arguments = $arguments
    $lnk.WorkingDirectory = $workdir
    if ($icon -and (Test-Path $icon)) { $lnk.IconLocation = "$icon,0" }
    $lnk.Description = $desc
    $lnk.Save()
}

# ── установка ───────────────────────────────────────────────────────────────
function Install-Game($opt) {
    $dir = $opt.Dir
    $gameDir = Join-Path $dir "game"
    $venv = Join-Path $dir "venv"
    New-Item -ItemType Directory -Force -Path $gameDir | Out-Null
    $script:LogFile = Join-Path $dir "install.log"
    Set-Content -Path $script:LogFile -Value "$GameName $GameVer — журнал установки $(Get-Date)" -Encoding UTF8
    $info = @{ version = $GameVer; dir = $dir; private_python = $false; python_version = ""; shortcuts = @() }

    # 1. Python
    Log "1/6  Python" "head"
    $base = $null
    if ($opt.UseSystem -and $opt.Found) {
        $base = $opt.Found.Path
        Log "  используем установленный Python $($opt.Found.Version): $base" "ok"
    } else {
        $pyDir = Join-Path $dir "python"
        $pyExe = Join-Path $pyDir "python.exe"
        if ((Test-Path $pyExe) -and (Test-Python $pyExe)) {
            Log "  отдельный Python уже установлен: $pyExe" "ok"
        } else {
            $tmp = Join-Path $env:TEMP "python-$PyVersion-amd64.exe"
            Log "  скачиваем Python $PyVersion с python.org…"
            Download $PyUrl $tmp 2 22
            Log "  тихая установка в $pyDir (только для текущего пользователя, PATH не меняется)…"
            Set-Progress 23 "Установка Python $PyVersion…"
            $a = "/quiet InstallAllUsers=0 TargetDir=`"$pyDir`" Include_launcher=0 InstallLauncherAllUsers=0 " +
                 "Include_test=0 Include_doc=0 Include_tcltk=0 Include_pip=1 PrependPath=0 Shortcuts=0 AssociateFiles=0"
            $p = Start-Process -FilePath $tmp -ArgumentList $a -PassThru
            while (-not $p.HasExited) {
                if ($script:Cancel) { try { $p.Kill() } catch {}; throw "Установка отменена" }
                Pump; Start-Sleep -Milliseconds 100
            }
            Remove-Item $tmp -Force -ErrorAction SilentlyContinue
            if (-not (Test-Path $pyExe)) { throw "Python не установился (код $($p.ExitCode)). Подробности: $script:LogFile" }
            $info.private_python = $true
            $info.python_version = $PyVersion
            Log "  Python $PyVersion установлен" "ok"
        }
        $base = $pyExe
    }
    Set-Progress 30 "Виртуальное окружение…"

    # 2. venv + библиотеки
    Log "2/6  Виртуальное окружение и библиотеки" "head"
    $vpy = Join-Path $venv "Scripts\python.exe"
    if (-not (Test-Path $vpy)) {
        $code = Invoke-Logged $base "-m venv `"$venv`""
        if ($code -ne 0 -or -not (Test-Path $vpy)) { throw "Не удалось создать окружение (код $code)" }
    }
    Set-Progress 34 "Обновление pip…"
    Invoke-Logged $vpy "-m pip install --upgrade pip --progress-bar off" | Out-Null
    Set-Progress 40 "Установка Ursina, Panda3D, NumPy, Pillow… (несколько минут)"
    $req = Join-Path $SrcDir "requirements.txt"
    $code = Invoke-Logged $vpy "-m pip install --progress-bar off -r `"$req`""
    if ($code -ne 0) { throw "pip не смог установить библиотеки (код $code). Проверьте интернет и журнал: $script:LogFile" }
    Log "  библиотеки установлены" "ok"
    Set-Progress 70 "Копирование игры…"

    # 3. файлы игры
    Log "3/6  Файлы игры → $gameDir" "head"
    foreach ($f in $GameFiles) {
        $s = Join-Path $SrcDir $f
        if (-not (Test-Path $s)) { throw "Не найден файл игры: $s" }
        Copy-Item $s (Join-Path $gameDir $f) -Force
    }
    New-Item -ItemType Directory -Force -Path (Join-Path $gameDir "installer") | Out-Null
    Copy-Item (Join-Path $SrcDir "installer\postinstall.py") (Join-Path $gameDir "installer\postinstall.py") -Force
    Get-ChildItem (Join-Path $gameDir "__pycache__") -ErrorAction SilentlyContinue | Remove-Item -Force -ErrorAction SilentlyContinue
    if (Test-Path (Join-Path $gameDir "save.json")) { Log "  найдено сохранение — оставлено как есть" "ok" }
    Log "  скопировано файлов: $($GameFiles.Count)" "ok"

    # 4. настройки, иконка, проверка, звук
    Log "4/6  Проверка и настройки первого запуска" "head"
    Set-Progress 74 "Проверка библиотек…"
    $pi = Join-Path $gameDir "installer\postinstall.py"
    $a = "`"$pi`" --check --icon --quality $($opt.Quality) --window $($opt.Window) --volume $($opt.Volume)"
    if ($opt.Audio) { $a += " --audio"; Set-Progress 76 "Синтез музыки и звуков (15–60 секунд)…" }
    $code = Invoke-Logged $vpy $a
    if ($code -eq 2) { throw "Библиотеки не импортируются — см. журнал: $script:LogFile" }
    Set-Progress 90 "Ярлыки…"

    # 5. ярлыки, запуск, деинсталлятор
    Log "5/6  Ярлыки и деинсталлятор" "head"
    $pyw = Join-Path $venv "Scripts\pythonw.exe"
    $main = Join-Path $gameDir "main.py"
    $ico = Join-Path $gameDir "icon.ico"
    $play = Join-Path $dir "Играть.bat"
    Set-Content -Path $play -Encoding ASCII -Value "@echo off`r`nstart `"`" `"%~dp0venv\Scripts\pythonw.exe`" `"%~dp0game\main.py`""
    $dbg = Join-Path $dir "Играть (с консолью).bat"
    Set-Content -Path $dbg -Encoding ASCII -Value "@echo off`r`n`"%~dp0venv\Scripts\python.exe`" `"%~dp0game\main.py`"`r`npause"
    if ($opt.Desktop) {
        $l = Join-Path ([Environment]::GetFolderPath("Desktop")) "$GameName.lnk"
        New-Shortcut $l $pyw "`"$main`"" $gameDir $ico $GameName
        $info.shortcuts += $l
        Log "  ярлык на рабочем столе" "ok"
    }
    if ($opt.StartMenu) {
        $sm = Join-Path ([Environment]::GetFolderPath("Programs")) $GameName
        New-Item -ItemType Directory -Force -Path $sm | Out-Null
        New-Shortcut (Join-Path $sm "$GameName.lnk") $pyw "`"$main`"" $gameDir $ico $GameName
        New-Shortcut (Join-Path $sm "Удалить $GameName.lnk") "powershell.exe" `
            "-NoProfile -ExecutionPolicy Bypass -File `"$dir\uninstall.ps1`"" $dir $ico "Удалить $GameName"
        $info.shortcuts += $sm
        Log "  ярлыки в меню «Пуск»" "ok"
    }
    Copy-Item (Join-Path $SrcDir "installer\uninstall.ps1") (Join-Path $dir "uninstall.ps1") -Force
    $info | ConvertTo-Json | Set-Content -Path (Join-Path $dir "install_info.json") -Encoding UTF8
    try {
        $key = "HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\BirdGame3"
        New-Item -Path $key -Force | Out-Null
        $size = [int]((Get-ChildItem $dir -Recurse -File -ErrorAction SilentlyContinue | Measure-Object Length -Sum).Sum / 1KB)
        $props = @{ DisplayName = $GameName; DisplayVersion = $GameVer; Publisher = "$GameName"; InstallLocation = $dir;
                    DisplayIcon = $ico; NoModify = 1; NoRepair = 1; EstimatedSize = $size;
                    UninstallString = "powershell.exe -NoProfile -ExecutionPolicy Bypass -File `"$dir\uninstall.ps1`"" }
        foreach ($k in $props.Keys) { Set-ItemProperty -Path $key -Name $k -Value $props[$k] }
        Log "  запись в «Приложения и возможности»" "ok"
    } catch { Log "  не удалось записать в реестр: $_" "err" }

    Log "6/6  Готово!" "head"
    Log "  Папка игры: $dir" "ok"
    Log "  Запуск: ярлык «$GameName» или «Играть.bat» в папке игры." "ok"
    Set-Progress 100 "Установка завершена"
    if ($opt.Launch) { Start-Process -FilePath $pyw -ArgumentList "`"$main`"" -WorkingDirectory $gameDir }
}

# ── тихий режим (без окна) ──────────────────────────────────────────────────
if ($Silent) {
    $found = Find-Python
    $opt = [pscustomobject]@{ Dir = $(if ($Dir) { $Dir } else { $DefaultDir }); UseSystem = [bool]$found; Found = $found;
                              Quality = $Quality; Window = $Window; Volume = 80; Audio = $true; Desktop = $true;
                              StartMenu = $true; Launch = $false }
    Install-Game $opt
    exit 0
}

# ── окно ────────────────────────────────────────────────────────────────────
$form = New-Object System.Windows.Forms.Form
$form.Text = "$GameName v$GameVer — установка"
$form.ClientSize = New-Object System.Drawing.Size(700, 640)
$form.StartPosition = "CenterScreen"
$form.FormBorderStyle = "FixedDialog"
$form.MaximizeBox = $false
$form.BackColor = $cBg
$form.ForeColor = $cText
$form.Font = New-Object System.Drawing.Font("Segoe UI", 9.5)
$icoPath = Join-Path $SrcDir "icon.ico"
if (Test-Path $icoPath) { try { $form.Icon = New-Object System.Drawing.Icon($icoPath) } catch {} }

function Add-Label($text, $x, $y, $w, $h, $size = 9.5, $bold = $false, $color = $null) {
    $l = New-Object System.Windows.Forms.Label
    $l.Text = $text; $l.Location = New-Object System.Drawing.Point($x, $y); $l.Size = New-Object System.Drawing.Size($w, $h)
    $style = $(if ($bold) { [System.Drawing.FontStyle]::Bold } else { [System.Drawing.FontStyle]::Regular })
    $l.Font = New-Object System.Drawing.Font("Segoe UI", $size, $style)
    $l.ForeColor = $(if ($color) { $color } else { $cText })
    $l.BackColor = [System.Drawing.Color]::Transparent
    $form.Controls.Add($l); return $l
}

function Add-Check($text, $x, $y, $w, $checked) {
    $c = New-Object System.Windows.Forms.CheckBox
    $c.Text = $text; $c.Location = New-Object System.Drawing.Point($x, $y); $c.Size = New-Object System.Drawing.Size($w, 24)
    $c.Checked = $checked; $c.ForeColor = $cText; $c.BackColor = $cBg
    $form.Controls.Add($c); return $c
}

function Add-Combo($items, $x, $y, $w, $sel) {
    $c = New-Object System.Windows.Forms.ComboBox
    $c.DropDownStyle = "DropDownList"; $c.Location = New-Object System.Drawing.Point($x, $y); $c.Size = New-Object System.Drawing.Size($w, 26)
    $c.BackColor = $cPanel; $c.ForeColor = $cText; $c.FlatStyle = "Flat"
    foreach ($i in $items) { [void]$c.Items.Add($i) }
    $c.SelectedIndex = $sel
    $form.Controls.Add($c); return $c
}

Add-Label "BIRD GAME 3" 22 14 400 40 22 $true $cCyan | Out-Null
Add-Label "Пернатые войны Магистральска · v$GameVer · установщик" 24 56 600 22 9.5 $false $cDim | Out-Null

Add-Label "Папка установки" 22 92 300 22 10 $true | Out-Null
$dirBox = New-Object System.Windows.Forms.TextBox
$dirBox.Location = New-Object System.Drawing.Point(24, 116); $dirBox.Size = New-Object System.Drawing.Size(540, 26)
$dirBox.Text = $DefaultDir; $dirBox.BackColor = $cPanel; $dirBox.ForeColor = $cText; $dirBox.BorderStyle = "FixedSingle"
$form.Controls.Add($dirBox)
$browse = New-Object System.Windows.Forms.Button
$browse.Text = "Обзор…"; $browse.Location = New-Object System.Drawing.Point(574, 114); $browse.Size = New-Object System.Drawing.Size(100, 28)
$browse.FlatStyle = "Flat"; $browse.BackColor = $cPanel; $browse.ForeColor = $cText
$browse.Add_Click({
    $fb = New-Object System.Windows.Forms.FolderBrowserDialog
    $fb.Description = "Куда установить $GameName? (будет создана папка BirdGame3)"
    if ($fb.ShowDialog() -eq "OK") { $dirBox.Text = Join-Path $fb.SelectedPath "BirdGame3" }
})
$form.Controls.Add($browse)
$spaceLbl = Add-Label "" 24 146 650 20 8.5 $false $cDim

Add-Label "Python" 22 176 300 22 10 $true | Out-Null
$found = Find-Python
$rbOwn = New-Object System.Windows.Forms.RadioButton
$rbOwn.Text = "Скачать отдельный Python $PyVersion в папку игры (~25 МБ, рекомендуется)"
$rbOwn.Location = New-Object System.Drawing.Point(24, 200); $rbOwn.Size = New-Object System.Drawing.Size(650, 24); $rbOwn.ForeColor = $cText
$rbSys = New-Object System.Windows.Forms.RadioButton
$rbSys.Location = New-Object System.Drawing.Point(24, 224); $rbSys.Size = New-Object System.Drawing.Size(650, 24); $rbSys.ForeColor = $cText
if ($found) {
    $rbSys.Text = "Использовать установленный Python $($found.Version)  ($($found.Path))"
    $rbSys.Checked = $true
} else {
    $rbSys.Text = "Подходящий Python 3.10–3.13 (64-бит) не найден"
    $rbSys.Enabled = $false
    $rbOwn.Checked = $true
}
$form.Controls.Add($rbOwn); $form.Controls.Add($rbSys)

Add-Label "Настройки" 22 258 300 22 10 $true | Out-Null
Add-Label "Графика" 24 286 90 22 | Out-Null
$cbQ = Add-Combo @("Низкие — слабый ПК/ноутбук", "Средние", "Высокие — мощный ПК") 118 283 230 1
Add-Label "Режим окна" 368 286 90 22 | Out-Null
$cbW = Add-Combo @("Оконный", "Без рамки (рекомендуется)", "Полный экран") 462 283 212 1
Add-Label "Громкость" 24 320 90 22 | Out-Null
$vol = New-Object System.Windows.Forms.TrackBar
$vol.Location = New-Object System.Drawing.Point(112, 314); $vol.Size = New-Object System.Drawing.Size(200, 30)
$vol.Minimum = 0; $vol.Maximum = 100; $vol.TickFrequency = 10; $vol.Value = 80; $vol.BackColor = $cBg
$form.Controls.Add($vol)
$volLbl = Add-Label "80%" 316 320 50 22 9.5 $false $cCyan
$vol.Add_ValueChanged({ $volLbl.Text = "$($vol.Value)%" })

$chDesk  = Add-Check "Ярлык на рабочем столе" 24 352 320 $true
$chStart = Add-Check "Ярлыки в меню «Пуск»" 368 352 320 $true
$chAudio = Add-Check "Подготовить музыку и звуки сейчас (первый запуск быстрее)" 24 378 650 $true
$chRun   = Add-Check "Запустить игру после установки" 24 404 650 $true

$script:Bar = New-Object System.Windows.Forms.ProgressBar
$script:Bar.Location = New-Object System.Drawing.Point(24, 440); $script:Bar.Size = New-Object System.Drawing.Size(650, 14)
$script:Bar.Style = "Continuous"
$form.Controls.Add($script:Bar)
$script:StatusLbl = Add-Label "Готов к установке" 24 458 650 20 9 $false $cDim

$script:LogBox = New-Object System.Windows.Forms.RichTextBox
$script:LogBox.Location = New-Object System.Drawing.Point(24, 482); $script:LogBox.Size = New-Object System.Drawing.Size(650, 100)
$script:LogBox.ReadOnly = $true; $script:LogBox.BackColor = $cPanel; $script:LogBox.ForeColor = $cDim
$script:LogBox.BorderStyle = "None"; $script:LogBox.Font = New-Object System.Drawing.Font("Consolas", 8.5)
$form.Controls.Add($script:LogBox)

$btnGo = New-Object System.Windows.Forms.Button
$btnGo.Text = "УСТАНОВИТЬ"; $btnGo.Location = New-Object System.Drawing.Point(454, 594); $btnGo.Size = New-Object System.Drawing.Size(220, 36)
$btnGo.FlatStyle = "Flat"; $btnGo.BackColor = [System.Drawing.Color]::FromArgb(20, 83, 45); $btnGo.ForeColor = $cText
$btnGo.Font = New-Object System.Drawing.Font("Segoe UI", 11, [System.Drawing.FontStyle]::Bold)
$btnGo.FlatAppearance.BorderColor = $cGreen
$form.Controls.Add($btnGo)
$btnCancel = New-Object System.Windows.Forms.Button
$btnCancel.Text = "Отмена"; $btnCancel.Location = New-Object System.Drawing.Point(334, 594); $btnCancel.Size = New-Object System.Drawing.Size(110, 36)
$btnCancel.FlatStyle = "Flat"; $btnCancel.BackColor = $cPanel; $btnCancel.ForeColor = $cText
$form.Controls.Add($btnCancel)

function Update-Space {
    try {
        $root = [System.IO.Path]::GetPathRoot($dirBox.Text)
        $d = New-Object System.IO.DriveInfo($root)
        $spaceLbl.Text = "Нужно ~700 МБ · свободно на диске {0}: {1:N1} ГБ" -f $root.TrimEnd('\'), ($d.AvailableFreeSpace / 1GB)
    } catch { $spaceLbl.Text = "Нужно ~700 МБ свободного места" }
}
$dirBox.Add_TextChanged({ Update-Space })
Update-Space

$controls = @($dirBox, $browse, $rbOwn, $rbSys, $cbQ, $cbW, $vol, $chDesk, $chStart, $chAudio, $chRun)

$btnCancel.Add_Click({
    if ($script:Busy) {
        $r = [System.Windows.Forms.MessageBox]::Show("Прервать установку?", $GameName, "YesNo", "Question")
        if ($r -eq "Yes") { $script:Cancel = $true }
    } else { $form.Close() }
})

$form.Add_FormClosing({
    param($s, $e)
    if ($script:Busy) {
        $r = [System.Windows.Forms.MessageBox]::Show("Идёт установка. Прервать и закрыть?", $GameName, "YesNo", "Question")
        if ($r -eq "Yes") { $script:Cancel = $true } else { $e.Cancel = $true }
    }
})

$btnGo.Add_Click({
    if ($btnGo.Text -eq "ЗАКРЫТЬ") { $form.Close(); return }
    $dir = $dirBox.Text.Trim().TrimEnd('\')
    if (-not $dir -or -not [System.IO.Path]::IsPathRooted($dir)) {
        [System.Windows.Forms.MessageBox]::Show("Укажите полный путь к папке установки.", $GameName) | Out-Null; return
    }
    if ($dir.StartsWith($SrcDir, [System.StringComparison]::OrdinalIgnoreCase)) {
        [System.Windows.Forms.MessageBox]::Show("Выберите папку вне распакованного архива.", $GameName) | Out-Null; return
    }
    if (-not [Environment]::Is64BitOperatingSystem) {
        [System.Windows.Forms.MessageBox]::Show("Игре нужна 64-битная Windows.", $GameName) | Out-Null; return
    }
    $opt = [pscustomobject]@{
        Dir = $dir; UseSystem = $rbSys.Checked; Found = $found
        Quality = @("low", "medium", "high")[$cbQ.SelectedIndex]
        Window = @("windowed", "borderless", "fullscreen")[$cbW.SelectedIndex]
        Volume = $vol.Value; Audio = $chAudio.Checked; Desktop = $chDesk.Checked; StartMenu = $chStart.Checked
        Launch = $chRun.Checked
    }
    foreach ($c in $controls) { $c.Enabled = $false }
    $btnGo.Enabled = $false
    $script:Busy = $true; $script:Cancel = $false
    $script:LogBox.Clear()
    try {
        Install-Game $opt
        $script:Busy = $false
        $btnGo.Text = "ЗАКРЫТЬ"; $btnGo.Enabled = $true; $btnCancel.Enabled = $false
        if (-not $opt.Launch) {
            [System.Windows.Forms.MessageBox]::Show("$GameName установлена в`n$dir", $GameName, "OK", "Information") | Out-Null
        } else { $form.Close() }
    } catch {
        $script:Busy = $false
        Log ("ОШИБКА: " + $_.Exception.Message) "err"
        $script:StatusLbl.Text = "Установка не завершена"
        [System.Windows.Forms.MessageBox]::Show("Установка не завершена:`n$($_.Exception.Message)", $GameName, "OK", "Error") | Out-Null
        foreach ($c in $controls) { $c.Enabled = $true }
        if (-not $found) { $rbSys.Enabled = $false }
        $btnGo.Enabled = $true
    }
})

[void]$form.ShowDialog()
