# Projet 2027 - Coeur en fond (24/12/2026, demande d'Ivo) : les 3 ordinateurs (Pamiers, La Metairie etage et reception).
# Tache Windows "Projet 2027 - Coeur en fond" (installee par installer-fond.ps1), lancee au demarrage de l'ordinateur,
# MEME SI PERSONNE N'OUVRE WINDOWS. Droits normaux du compte de l'hotel (pas administrateur).
#  - Session Windows de l'hotel ouverte : ne fait rien (le gardien s'occupe de tout).
#  - Session fermee : fait tourner derriere la page Accueil, le lien entre ordinateurs et (Pamiers) le pont : GMX, fichiers, envois du Coeur, menu.
#  - Des que la session s'ouvre : arrete ses copies en quelques secondes, le gardien reprend la main.
# Ne peut PAS marcher sans session : Chrome (Amenitiz, VosFactures), Lock Manager (il faut un ecran), impression des PDF par Adobe.
$ErrorActionPreference = 'Continue'
$VERSION = '2026-12-24a'
$root = 'C:\CommandeQR'
$data = Join-Path $root 'data'
$logFile = Join-Path $data 'coeur-fond.log'
$moi = $MyInvocation.MyCommand.Path
$maDate = (Get-Item $moi).LastWriteTime
$monSid = [Security.Principal.WindowsIdentity]::GetCurrent().User.Value
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

function Log($m) {
  try {
    if ((Test-Path $logFile) -and (Get-Item $logFile).Length -gt 1MB) { Move-Item $logFile ($logFile + '.ancien') -Force }
    Add-Content -Path $logFile -Value ('{0:yyyy-MM-dd HH:mm:ss} {1}' -f (Get-Date), $m) -Encoding UTF8
  } catch {}
}
# Lance a la main dans une session ouverte : rien a faire ici
if ((Get-Process -Id $PID).SessionId -ne 0) { exit 0 }
$mutex = New-Object System.Threading.Mutex($false, 'Local\Projet2027Fond')
try { if (-not $mutex.WaitOne(0)) { exit 0 } } catch [System.Threading.AbandonedMutexException] {}

# La session de l'hotel (ce compte) est-elle ouverte ? $null = impossible a savoir
function Session-Ouverte {
  try {
    foreach ($e in @(Get-CimInstance Win32_Process -Filter "Name='explorer.exe'" -ErrorAction Stop)) {
      if ([int]$e.SessionId -eq 0) { continue }
      $sid = ''; try { $sid = [string](Invoke-CimMethod -InputObject $e -MethodName GetOwnerSid -ErrorAction Stop).Sid } catch {}
      if ($sid -eq $monSid) { return $true }
    }
    return $false
  } catch { return $null }
}
# Nos copies = powershell en session 0 qui font tourner ce programme-la
function Copies([string]$fichier) {
  return @(Get-CimInstance Win32_Process -Filter "Name='powershell.exe' AND SessionId=0" -ErrorAction SilentlyContinue |
    Where-Object { ([string]$_.CommandLine) -like ('*\' + $fichier + '*') })
}
function Arreter {
  foreach ($f in @('pont-serveur.ps1', 'lien-coeur.ps1', 'accueil.ps1')) {
    foreach ($p in (Copies $f)) { try { Stop-Process -Id $p.ProcessId -Force -ErrorAction Stop; Log ('Arrete : ' + $f) } catch { Log ('ERREUR arret ' + $f + ' : ' + $_.Exception.Message) } }
  }
}
function Assurer([string]$fichier) {
  $ch = Join-Path $root $fichier
  if (-not (Test-Path $ch)) { return $false }
  if ((Copies $fichier).Count -gt 0) { return $true }
  Start-Process -FilePath 'powershell.exe' -WindowStyle Hidden -ArgumentList @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-WindowStyle', 'Hidden', '-File', ('"' + $ch + '"'))
  Log ('Lance derriere : ' + $fichier)
  return $true
}
function Nouvelles([string]$mode) {
  try {
    $r = [ordered]@{ ordinateur = (([string]$env:COMPUTERNAME).ToUpper() + '-FOND'); version = $VERSION; quand = (Get-Date).ToString('yyyy-MM-ddTHH:mm:ss'); mode = $mode
      pont = ((Copies 'pont-serveur.ps1').Count -gt 0); page = ((Copies 'accueil.ps1').Count -gt 0) }
    $w = New-Object Net.WebClient; $w.Headers.Add('Content-Type', 'application/json; charset=utf-8')
    $null = $w.UploadData('https://200-234-73-222.sslip.io/bras/rapport', 'POST', [Text.Encoding]::UTF8.GetBytes(($r | ConvertTo-Json -Compress)))
  } catch {}
}

$env:COEUR_FOND = '1'   # lu par accueil.ps1 et pont-serveur.ps1 : ne pas ouvrir Chrome, ne pas imprimer de PDF
Log ('Demarre (version ' + $VERSION + ')')
$mode = ''; $envoi = [datetime]::MinValue; $lance = [datetime]::MinValue
while ($true) {
  $s = Session-Ouverte
  if ($null -ne $s) {
    $m = $(if ($s) { 'session ouverte' } else { 'derriere' })
    if ($m -ne $mode) {
      Log ('Mode : ' + $m)
      if ($s) { Arreter }
      $mode = $m; $envoi = [datetime]::MinValue; $lance = [datetime]::MinValue
    }
    if (-not $s -and ((Get-Date) - $lance).TotalSeconds -ge 60) {
      $lance = Get-Date
      try { $null = Assurer 'accueil.ps1'; $null = Assurer 'lien-coeur.ps1'; if (Test-Path (Join-Path $root 'pont-cle.txt')) { $null = Assurer 'pont-serveur.ps1' } } catch { Log ('ERREUR lancement : ' + $_.Exception.Message) }
    }
    if (((Get-Date) - $envoi).TotalMinutes -ge 5) { $envoi = Get-Date; Nouvelles $mode }
  }
  # Nouvelle version recue du Coeur : on s'arrete, Windows relance la tache dans les 5 minutes
  try { if ((Get-Item $moi).LastWriteTime -ne $maDate) { Log 'Nouvelle version : arret'; Arreter; exit 0 } } catch {}
  Start-Sleep -Seconds 5
}
