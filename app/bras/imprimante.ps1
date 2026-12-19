# Projet 2027 - Imprimante de cet ordinateur (La Metairie : reception ou 1er etage), 19/12/2026.
# Ivo envoie un e-mail "IMPRIMANTE METAIRIE RECEPTION" ou "IMPRIMANTE METAIRIE ETAGE" avec des PDF : le Coeur les garde,
# ce programme vient les chercher toutes les 20 secondes et les imprime sur l'imprimante par defaut de cet ordinateur.
# Premiere fois : il cree sa cle secrete (data\imprimante-cle.txt, jamais dans le depot) et s'inscrit aupres du Coeur.
# Lance et surveille par le gardien (accueil-gardien.ps1) ; une seule copie a la fois. Journal : data\imprimante.log
$ErrorActionPreference = 'Stop'
$VERSION = '2026-12-19d'
$SERVEUR = 'https://200-234-73-222.sslip.io'
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$data = Join-Path $root 'data'
if (-not (Test-Path $data)) { New-Item -ItemType Directory -Path $data | Out-Null }
$logFile = Join-Path $data 'imprimante.log'
$dir = Join-Path $data 'impressions'
$pc = ([string]$env:COMPUTERNAME).ToUpper()
$utf8 = New-Object Text.UTF8Encoding($false)

function Log($m) {
  try {
    if ((Test-Path $logFile) -and (Get-Item $logFile).Length -gt 1MB) { Move-Item $logFile ($logFile + '.ancien') -Force }
    Add-Content -Path $logFile -Value ("{0:yyyy-MM-dd HH:mm:ss} {1}" -f (Get-Date), $m) -Encoding UTF8
  } catch {}
}

$mutex = New-Object System.Threading.Mutex($false, 'Local\Projet2027Imprimante')
if (-not $mutex.WaitOne(0)) { exit 0 }
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

# Cle secrete de cet ordinateur
$cleFich = Join-Path $data 'imprimante-cle.txt'
if (-not (Test-Path $cleFich)) {
  $o = New-Object byte[] 32; ([Security.Cryptography.RandomNumberGenerator]::Create()).GetBytes($o)
  $k = (($o | ForEach-Object { $_.ToString('x2') }) -join '')
  [IO.File]::WriteAllText($cleFich, $k, $utf8)
}
$cle = ([IO.File]::ReadAllText($cleFich)).Trim()

function Client() {
  $w = New-Object Net.WebClient
  $w.Encoding = [Text.Encoding]::UTF8
  $w.Headers.Add('X-Poste', $pc)
  $w.Headers.Add('X-Cle', $cle)
  $w.Headers.Add('Content-Type', 'application/json')
  return $w
}
function Signe($m) {
  try { $null = (New-Object Net.WebClient).DownloadString($SERVEUR + '/api/imprimante/signe?pc=' + [Uri]::EscapeDataString($pc) + '&m=' + [Uri]::EscapeDataString([string]$m)) } catch {}
}
function Sha([byte[]]$b) {
  $h = [Security.Cryptography.SHA256]::Create().ComputeHash($b)
  return (($h | ForEach-Object { $_.ToString('x2') }) -join '')
}
function Etat($id, $etat) {
  $null = (Client).UploadData($SERVEUR + '/api/imprimante/etat', 'POST', $utf8.GetBytes((@{ id = $id; etat = $etat } | ConvertTo-Json -Compress)))
}

# Imprimante : data\imprimante-nom.txt si present, sinon l'imprimante par defaut (pas les fausses : PDF, XPS, OneNote, fax)
function Imprimantes() {
  try { return @(Get-CimInstance Win32_Printer -ErrorAction Stop) } catch { return @() }
}
function Fausse($n) { return ([string]$n -match 'pdf|xps|onenote|fax|send to|envoyer|document writer|t.l.copie') }
function Choisir($liste) {
  $f = Join-Path $data 'imprimante-nom.txt'
  if (Test-Path $f) {
    $voulu = ([IO.File]::ReadAllText($f)).Trim()
    $p = @($liste | Where-Object { $_.Name -eq $voulu })
    if ($p.Count -gt 0) { return $p[0] }
  }
  $d = @($liste | Where-Object { $_.Default -and -not (Fausse $_.Name) })
  if ($d.Count -gt 0) { return $d[0] }
  $r = @($liste | Where-Object { -not (Fausse $_.Name) })
  if ($r.Count -gt 0) { return $r[0] }
  return $null
}
function LecteurPdf {
  foreach ($k in @('HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\Acrobat.exe', 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\AcroRd32.exe', 'HKLM:\SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\App Paths\AcroRd32.exe', 'HKLM:\SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\App Paths\Acrobat.exe')) {
    try { $v = (Get-ItemProperty -Path $k -ErrorAction Stop).'(default)'; if ($v -and (Test-Path $v)) { return $v } } catch {}
  }
  foreach ($p in @("$env:ProgramFiles\Adobe\Acrobat DC\Acrobat\Acrobat.exe", "${env:ProgramFiles(x86)}\Adobe\Acrobat Reader DC\Reader\AcroRd32.exe", "$env:ProgramFiles\Adobe\Acrobat Reader DC\Reader\AcroRd32.exe", "${env:ProgramFiles(x86)}\Adobe\Acrobat DC\Acrobat\Acrobat.exe")) { if ($p -and (Test-Path $p)) { return $p } }
  foreach ($p in @("$env:ProgramFiles\SumatraPDF\SumatraPDF.exe", "$env:LOCALAPPDATA\SumatraPDF\SumatraPDF.exe")) { if (Test-Path $p) { return $p } }
  return $null
}

# Impression sans aucun logiciel PDF : Windows lit le PDF (Windows.Data.Pdf) et l'imprime comme des images (19/12/2026)
$script:winrtPret = $false
function WinRT() {
  if ($script:winrtPret) { return }
  Add-Type -AssemblyName System.Runtime.WindowsRuntime
  Add-Type -AssemblyName System.Drawing
  $null = [Windows.Storage.StorageFile, Windows.Storage, ContentType = WindowsRuntime]
  $null = [Windows.Data.Pdf.PdfDocument, Windows.Data.Pdf, ContentType = WindowsRuntime]
  $null = [Windows.Storage.Streams.InMemoryRandomAccessStream, Windows.Storage.Streams, ContentType = WindowsRuntime]
  $ms = [System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object { $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 }
  $script:asTaskOp = @($ms | Where-Object { $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' })[0]
  $script:asTaskAct = @($ms | Where-Object { $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncAction' })[0]
  $script:winrtPret = $true
}
function AttendreOp($op, [Type]$t) { $task = $script:asTaskOp.MakeGenericMethod($t).Invoke($null, @($op)); $null = $task.Wait(-1); return $task.Result }
function AttendreAct($op) { $task = $script:asTaskAct.Invoke($null, @($op)); $null = $task.Wait(-1) }
function ImprimerWindows([string]$f, [string]$nomImp) {
  WinRT
  $fichier = AttendreOp ([Windows.Storage.StorageFile]::GetFileFromPathAsync($f)) ([Windows.Storage.StorageFile])
  $doc = AttendreOp ([Windows.Data.Pdf.PdfDocument]::LoadFromFileAsync($fichier)) ([Windows.Data.Pdf.PdfDocument])
  $script:pagesImg = New-Object System.Collections.ArrayList
  for ($i = 0; $i -lt [int]$doc.PageCount; $i++) {
    $page = $doc.GetPage([uint32]$i)
    $opt = New-Object Windows.Data.Pdf.PdfPageRenderOptions
    $opt.DestinationWidth = [uint32][Math]::Min(2480, [Math]::Max(800, [double]$page.Size.Width * 300 / 72))
    $flux = New-Object Windows.Storage.Streams.InMemoryRandomAccessStream
    AttendreAct ($page.RenderToStreamAsync($flux, $opt))
    $flux.Seek(0)
    $net = [System.IO.WindowsRuntimeStreamExtensions]::AsStreamForRead($flux)
    $mem = New-Object System.IO.MemoryStream
    $net.CopyTo($mem); $mem.Position = 0
    $null = $script:pagesImg.Add([System.Drawing.Image]::FromStream($mem))
    $page.Dispose()
  }
  if ($script:pagesImg.Count -eq 0) { throw 'PDF vide' }
  $script:pageNo = 0
  $pd = New-Object System.Drawing.Printing.PrintDocument
  $pd.PrinterSettings.PrinterName = $nomImp
  $pd.DocumentName = [IO.Path]::GetFileName($f)
  $pd.PrintController = New-Object System.Drawing.Printing.StandardPrintController
  $pd.add_PrintPage({
    param($s, $e)
    $img = $script:pagesImg[$script:pageNo]
    $zone = $e.PageBounds
    $ech = [Math]::Min([double]$zone.Width / [double]$img.Width, [double]$zone.Height / [double]$img.Height)
    $w = [int]([double]$img.Width * $ech); $h = [int]([double]$img.Height * $ech)
    $x = [int](([double]$zone.Width - $w) / 2); $y = [int](([double]$zone.Height - $h) / 2)
    $e.Graphics.DrawImage($img, (New-Object System.Drawing.Rectangle($x, $y, $w, $h)))
    $script:pageNo++
    $e.HasMorePages = ($script:pageNo -lt $script:pagesImg.Count)
  })
  try { $pd.Print() } finally { $pd.Dispose(); foreach ($im in $script:pagesImg) { $im.Dispose() } }
}

function Tour() {
  $liste = Imprimantes
  $imp = Choisir $liste
  $nomImp = ''; if ($imp) { $nomImp = [string]$imp.Name }
  $rd = LecteurPdf
  $noms = (@($liste | ForEach-Object { [string]$_.Name }) -join '|')
  $lect = 'aucun'; if ($rd) { $lect = [IO.Path]::GetFileNameWithoutExtension($rd) }
  $q = '?imprimante=' + [Uri]::EscapeDataString($nomImp) + '&imprimantes=' + [Uri]::EscapeDataString($noms) + '&version=' + [Uri]::EscapeDataString($VERSION + ' ' + $lect)
  $jobs = @(((Client).DownloadString($SERVEUR + '/api/imprimante/travaux' + $q) | ConvertFrom-Json) | ForEach-Object { $_ })
  if ($jobs.Count -eq 0) { return }
  if (-not $imp) { foreach ($j in $jobs) { if ($j) { Etat ([string]$j.id) 'ATTENTE : aucune imprimante installee sur cet ordinateur' } }; return }
  if ($imp.WorkOffline) { foreach ($j in $jobs) { if ($j) { Etat ([string]$j.id) ('ATTENTE : imprimante hors ligne (' + $nomImp + ')') } }; return }
  if (-not (Test-Path $dir)) { New-Item -ItemType Directory -Path $dir | Out-Null }
  foreach ($j in $jobs) {
    if ($null -eq $j) { continue }
    $id = [string]$j.id
    if ($id -notmatch '^[\w\-]+$') { continue }
    $fait = Join-Path $dir ($id + '.fait')
    if (Test-Path $fait) { Etat $id 'IMPRIME (deja fait avant)'; continue }
    try {
      $b = (Client).DownloadData($SERVEUR + '/api/imprimante/pdf?id=' + $id)
      if ((Sha $b) -ne [string]$j.sha) { Log ('ERREUR ' + $id + ' : PDF abime au telechargement, nouvel essai plus tard'); continue }
      $nom = ([string]$j.nom) -replace '[^\w\-. ()]', '_'
      if ($nom -notmatch '\.pdf$') { $nom = $nom + '.pdf' }
      $f = Join-Path $dir ($id + '_' + $nom)
      [IO.File]::WriteAllBytes($f, $b)
      $copies = [int]$j.copies; if ($copies -lt 1) { $copies = 1 }; if ($copies -gt 5) { $copies = 5 }
      for ($c = 1; $c -le $copies; $c++) {
        if ($rd -and $rd -like '*Sumatra*') { Start-Process -FilePath $rd -ArgumentList @('-silent', '-print-to', ('"' + $nomImp + '"'), ('"' + $f + '"')) -WindowStyle Hidden }
        elseif ($rd) { Start-Process -FilePath $rd -ArgumentList @('/n', '/t', ('"' + $f + '"'), ('"' + $nomImp + '"')) -WindowStyle Minimized }
        else { ImprimerWindows $f $nomImp }
        Start-Sleep -Seconds 8
      }
      Set-Content -Path $fait -Value (Get-Date).ToString('yyyy-MM-dd HH:mm:ss') -Encoding UTF8
      Log ('Imprime sur ' + $nomImp + ' : ' + $nom + ' (' + $copies + ' fois)')
      Etat $id ('IMPRIME sur ' + $nomImp)
    } catch {
      Log ('ERREUR ' + $id + ' : ' + $_.Exception.Message)
      try { Etat $id ('ERREUR : ' + $_.Exception.Message) } catch {}
    }
  }
  Get-ChildItem -Path $dir -File -ErrorAction SilentlyContinue | Where-Object { $_.LastWriteTime -lt (Get-Date).AddDays(-7) } | Remove-Item -Force -ErrorAction SilentlyContinue
}

# Inscription aupres du Coeur (une seule fois ; ensuite le Coeur reconnait la cle)
$inscrit = $false
Log ('Imprimante demarree (version ' + $VERSION + ', ordinateur ' + $pc + ')')
Signe ('demarre ' + $VERSION)
$moi = $MyInvocation.MyCommand.Path; $maDate = (Get-Item $moi).LastWriteTime
$erreurs = 0
while ($true) {
  try {
    if (-not $inscrit) {
      $rep = $utf8.GetString((Client).UploadData($SERVEUR + '/api/imprimante/inscription', 'POST', $utf8.GetBytes('{}'))) | ConvertFrom-Json
      if ($rep.ok) { $inscrit = $true; Log 'Inscrit aupres du Coeur' }
      else { Log 'Inscription refusee par le Coeur (ordinateur non prevu ou autre cle deja inscrite)'; Signe 'inscription refusee'; Start-Sleep -Seconds 600; continue }
    }
    Tour
    if ($erreurs -gt 0) { Log 'Coeur de nouveau joignable.' }
    $erreurs = 0
  } catch {
    $erreurs++
    if ($erreurs -eq 1 -or $erreurs % 90 -eq 0) { Log ('ERREUR : ' + $_.Exception.Message); Signe ('ERREUR ' + $_.Exception.Message) }
  }
  Start-Sleep -Seconds 20
  try { if ((Get-Item $moi).LastWriteTime -ne $maDate) { Log 'Nouvelle version : redemarrage'; $mutex.ReleaseMutex(); exit 0 } } catch {}
}
