# Projet 2027 - Exploration de Lock Manager (ordinateur de La Rocade), 19/12/2026. LECTURE SEULE.
# Ne clique sur rien, ne modifie rien, ne cree aucun code. Cherche ou Lock Manager garde ses donnees
# (fichiers de base de donnees, reglages, services SQL) et la liste des menus de sa fenetre,
# puis envoie ce resume au Coeur (/bras/rapport, nom LMEXPLORE). Lance une seule fois par version par le gardien.
$ErrorActionPreference = 'Continue'
$VERSION = '2026-12-19a'
$root = 'C:\CommandeQR'
$data = Join-Path $root 'data'
$fait = Join-Path $data 'explorer-lm-fait.txt'
if ((Test-Path $fait) -and ((Get-Content $fait -Raw) -match [regex]::Escape($VERSION))) { exit 0 }
$r = [ordered]@{ ordinateur = 'LMEXPLORE'; version = $VERSION; quand = (Get-Date).ToString('yyyy-MM-dd HH:mm:ss'); pc = $env:COMPUTERNAME }

# 1. Dossiers de Lock Manager et de SAG
$dossiers = @('C:\Program Files (x86)\Schulte-Schlagbaum AG', 'C:\Program Files\Schulte-Schlagbaum AG', 'C:\ProgramData\Schulte-Schlagbaum AG', 'C:\ProgramData\SAG', 'C:\ProgramData\Lock Manager')
foreach ($u in @(Get-ChildItem 'C:\Users' -Directory -ErrorAction SilentlyContinue)) {
  foreach ($s in @('AppData\Roaming', 'AppData\Local', 'Documents')) {
    foreach ($n in @('Schulte-Schlagbaum AG', 'SAG', 'Lock Manager', 'LockManager')) { $dossiers += (Join-Path $u.FullName (Join-Path $s $n)) }
  }
}
$fichiers = @()
foreach ($d in $dossiers) {
  if (-not (Test-Path $d)) { continue }
  foreach ($f in @(Get-ChildItem $d -Recurse -File -ErrorAction SilentlyContinue | Select-Object -First 400)) {
    $fichiers += ('{0} | {1} octets | {2:yyyy-MM-dd HH:mm}' -f $f.FullName, $f.Length, $f.LastWriteTime)
  }
}
$r.fichiers = $fichiers

# 2. Fichiers de base de donnees recents n'importe ou dans ProgramData et les profils (hors Windows)
$ext = @('*.mdb', '*.accdb', '*.sdf', '*.db', '*.sqlite', '*.db3', '*.fdb', '*.gdb', '*.mdf', '*.dbf', '*.s3db')
$bases = @()
foreach ($d in @('C:\ProgramData', 'C:\Program Files (x86)\Schulte-Schlagbaum AG', 'C:\Program Files\Schulte-Schlagbaum AG') + @(Get-ChildItem 'C:\Users' -Directory -ErrorAction SilentlyContinue | ForEach-Object { Join-Path $_.FullName 'AppData' })) {
  if (-not (Test-Path $d)) { continue }
  foreach ($f in @(Get-ChildItem $d -Recurse -File -Include $ext -ErrorAction SilentlyContinue | Where-Object { $_.FullName -notmatch '\\Microsoft\\|\\Google\\|\\Mozilla\\|\\Packages\\|\\Windows\\' } | Select-Object -First 200)) {
    $bases += ('{0} | {1} octets | {2:yyyy-MM-dd HH:mm}' -f $f.FullName, $f.Length, $f.LastWriteTime)
  }
}
$r.bases = $bases

# 3. Petits fichiers de reglages de Lock Manager (pour trouver ou est la base)
$reglages = [ordered]@{}
foreach ($d in $dossiers) {
  if (-not (Test-Path $d)) { continue }
  foreach ($f in @(Get-ChildItem $d -Recurse -File -Include '*.ini', '*.config', '*.xml', '*.cfg', '*.udl', '*.json' -ErrorAction SilentlyContinue | Where-Object { $_.Length -lt 60000 } | Select-Object -First 15)) {
    try { $t = Get-Content $f.FullName -Raw -ErrorAction Stop; $reglages[$f.FullName] = $t.Substring(0, [Math]::Min(4000, $t.Length)) } catch {}
  }
}
$r.reglages = $reglages

# 4. Services et programmes de base de donnees, processus Lock Manager
$r.services = @(Get-Service -ErrorAction SilentlyContinue | Where-Object { $_.Name -match 'SQL|Firebird|Interbase|Schulte|SAG|Lock|Postgre|MySQL|Maria' -or $_.DisplayName -match 'SQL|Firebird|Schulte|Lock' } | ForEach-Object { $_.Name + ' | ' + $_.DisplayName + ' | ' + $_.Status })
$r.processus = @(Get-Process -ErrorAction SilentlyContinue | Where-Object { $_.ProcessName -match 'Lock|SAG|sql|fb|Schulte' } | ForEach-Object { $_.ProcessName + ' | ' + $(try { $_.Path } catch { '' }) })
try { $r.cles_registre = @(Get-ChildItem 'HKLM:\SOFTWARE\WOW6432Node\Schulte-Schlagbaum AG', 'HKLM:\SOFTWARE\Schulte-Schlagbaum AG', 'HKCU:\SOFTWARE\Schulte-Schlagbaum AG' -Recurse -ErrorAction SilentlyContinue | Select-Object -First 60 | ForEach-Object { $k = $_; $k.Name + ' = ' + (($k.Property | ForEach-Object { $_ + ':' + [string]$k.GetValue($_) }) -join ' ; ') }) } catch {}

# 5. Menus de la fenetre Lock Manager (lecture seule, aucun clic)
try {
  Add-Type -AssemblyName UIAutomationClient; Add-Type -AssemblyName UIAutomationTypes
  $A = [System.Windows.Automation.AutomationElement]
  $p = @(Get-Process -ErrorAction SilentlyContinue | Where-Object { $_.ProcessName -match 'LockManager' -and $_.MainWindowHandle -ne 0 })
  $menus = @()
  foreach ($x in $p) {
    $w = $A::FromHandle($x.MainWindowHandle)
    $menus += ('FENETRE : ' + $w.Current.Name)
    $c = New-Object System.Windows.Automation.PropertyCondition($A::ControlTypeProperty, [System.Windows.Automation.ControlType]::MenuItem)
    foreach ($m in @($w.FindAll([System.Windows.Automation.TreeScope]::Descendants, $c))) { $menus += ('menu : ' + $m.Current.Name) }
    $b = New-Object System.Windows.Automation.PropertyCondition($A::ControlTypeProperty, [System.Windows.Automation.ControlType]::Button)
    foreach ($m in @($w.FindAll([System.Windows.Automation.TreeScope]::Descendants, $b) | Select-Object -First 80)) { if ($m.Current.Name) { $menus += ('bouton : ' + $m.Current.Name) } }
    $t = New-Object System.Windows.Automation.PropertyCondition($A::ControlTypeProperty, [System.Windows.Automation.ControlType]::TabItem)
    foreach ($m in @($w.FindAll([System.Windows.Automation.TreeScope]::Descendants, $t))) { $menus += ('onglet : ' + $m.Current.Name) }
  }
  $r.menus = $menus
} catch { $r.menus = @('ERREUR menus : ' + $_.Exception.Message) }

# Envoi au Coeur
try {
  [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
  $corps = [Text.Encoding]::UTF8.GetBytes(($r | ConvertTo-Json -Depth 5 -Compress))
  $wc = New-Object Net.WebClient; $wc.Headers.Add('Content-Type', 'application/json; charset=utf-8')
  $null = $wc.UploadData('https://200-234-73-222.sslip.io/bras/rapport', 'POST', $corps)
  Set-Content -Path $fait -Value ($VERSION + ' ' + (Get-Date).ToString('yyyy-MM-dd HH:mm:ss')) -Encoding UTF8
} catch {
  try { Add-Content -Path (Join-Path $data 'explorer-lm.log') -Value ((Get-Date).ToString('s') + ' ERREUR envoi : ' + $_.Exception.Message) } catch {}
}
