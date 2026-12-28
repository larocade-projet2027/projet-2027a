# Projet 2027 - Acces a distance (Bureau a distance Chrome, gratuit, de Google) - 28/12/2026, demande d'Ivo
# Lance par l'icone 'Installer acces a distance' du Bureau : UN double-clic, puis Oui a Windows.
# Telecharge le programme officiel de Google, verifie sa signature, l'installe, puis ouvre la page de Google pour le nom et le code.
# Ne connait et n'enregistre jamais le code a 6 chiffres : c'est Ivo qui le tape sur la page de Google.
$ErrorActionPreference = 'Stop'
$page = 'https://remotedesktop.google.com/access?authuser=cordes81170@gmail.com'
function Dire($t) { Write-Host ''; Write-Host ('  ' + $t) -ForegroundColor Cyan }
function Installe { return [bool](Get-Service -Name 'chromoting' -ErrorAction SilentlyContinue) }
try {
  if (-not (Installe)) {
    Dire 'Telechargement du programme de Google... (1 minute)'
    [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
    $msi = Join-Path $env:TEMP 'chromeremotedesktophost.msi'
    (New-Object Net.WebClient).DownloadFile('https://dl.google.com/edgedl/chrome-remote-desktop/chromeremotedesktophost.msi', $msi)
    $s = Get-AuthenticodeSignature -FilePath $msi
    if ($s.Status -ne 'Valid' -or $s.SignerCertificate.Subject -notmatch 'O=Google LLC') { throw 'Le fichier recu n''est pas signe par Google : rien n''est installe.' }
    Dire 'Windows va demander une autorisation : cliquez sur OUI.'
    $p = Start-Process -FilePath 'msiexec.exe' -ArgumentList @('/i', ('"' + $msi + '"'), '/passive', '/norestart') -Verb RunAs -Wait -PassThru
    if (@(0, 3010) -notcontains $p.ExitCode) { throw ('Installation refusee ou interrompue (' + $p.ExitCode + '). Double-cliquez de nouveau sur l''icone.') }
    Start-Sleep -Seconds 3
    if (-not (Installe)) { throw 'Le programme de Google n''est pas en place. Double-cliquez de nouveau sur l''icone.' }
  }
  Dire 'C''est installe. La page de Google s''ouvre dans Chrome.'
  $chrome = $null
  foreach ($c in @("$env:ProgramFiles\Google\Chrome\Application\chrome.exe", "${env:ProgramFiles(x86)}\Google\Chrome\Application\chrome.exe", "$env:LOCALAPPDATA\Google\Chrome\Application\chrome.exe")) { if (Test-Path $c) { $chrome = $c; break } }
  if ($chrome) { Start-Process $chrome $page } else { Start-Process $page }
  Dire '1. Cliquez sur ACTIVER'
  Dire '2. Nom : Rocade-Pamiers'
  Dire '3. Tapez votre code a 6 chiffres, 2 fois, puis DEMARRER'
} catch {
  Write-Host ''; Write-Host ('  PROBLEME : ' + $_.Exception.Message) -ForegroundColor Yellow
}
Write-Host ''
[void](Read-Host '  Quand c''est fini, appuyez sur Entree pour fermer cette fenetre')
