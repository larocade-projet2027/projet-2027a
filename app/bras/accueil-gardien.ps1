# Gardien 24 h/24 de la page Accueil (La Rocade / La Métairie)
# Toutes les 30 secondes : contrôle tout, répare ce qui peut l'être, et écrit l'état dans data\etat.json (affiché sur la page)
$ErrorActionPreference = 'Continue'
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$dataDir = Join-Path $root 'data'
$logFile = Join-Path $dataDir 'accueil.log'
$etatFile = Join-Path $dataDir 'etat.json'
$utf8 = New-Object Text.UTF8Encoding($false)
function Log($m) { try { Add-Content -Path $logFile -Value ("{0:yyyy-MM-dd HH:mm:ss} [gardien] {1}" -f (Get-Date), $m) -Encoding UTF8 } catch {} }

# Un seul gardien à la fois
$created = $false
$mutex = New-Object System.Threading.Mutex($true, 'Local\AccueilLaRocadeGardien', [ref]$created)
if (-not $created) { exit }
Log 'Gardien démarré (contrôle complet toutes les 30 secondes)'

$hasMenu = Test-Path (Join-Path $root 'serveur.ps1')
$menuPort = 8765; $menuPublic = ''
if ($hasMenu) {
  try { $cfg = Get-Content (Join-Path $root 'config.json') -Raw -Encoding UTF8 | ConvertFrom-Json; $menuPort = [int]$cfg.port; $menuPublic = [string]$cfg.urlPublique } catch {}
}

function Find-Chrome {
  foreach ($p in @("$env:ProgramFiles\Google\Chrome\Application\chrome.exe", "${env:ProgramFiles(x86)}\Google\Chrome\Application\chrome.exe", "$env:LOCALAPPDATA\Google\Chrome\Application\chrome.exe")) {
    if ($p -and (Test-Path $p)) { return $p }
  }
  return $null
}
function Start-Accueil {
  Start-Process -FilePath 'powershell.exe' -WindowStyle Hidden -ArgumentList @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-WindowStyle', 'Hidden', '-File', ('"' + (Join-Path $root 'accueil.ps1') + '"'))
}
function Stop-Accueil {
  try {
    Get-CimInstance Win32_Process -Filter "Name='powershell.exe'" | Where-Object { $_.CommandLine -like '*\accueil.ps1*' } | ForEach-Object { Invoke-CimMethod -InputObject $_ -MethodName Terminate | Out-Null }
  } catch { Log ('ERREUR arrêt : ' + $_.Exception.Message) }
}
function Get-Url([string]$u, [int]$t = 10) {
  try { return (Invoke-WebRequest -Uri $u -UseBasicParsing -TimeoutSec $t) } catch { return $null }
}
function Item($nom, $etat, $detail) { return [ordered]@{ nom = $nom; etat = $etat; detail = $detail } }

$selfPath = $MyInvocation.MyCommand.Path
$selfStamp = (Get-Item $selfPath).LastWriteTime
$fails = 0
$lastChrome = [DateTime]::MinValue
$prevState = @{}
$recRepair = ''
$vfAlerte = ''
while ($true) {
  $items = @()

  # 1. La page Accueil répond-elle ?
  $sante = $null
  $r = Get-Url 'http://localhost:8767/api/sante' 15
  if ($r -and $r.StatusCode -eq 200) { try { $sante = $r.Content | ConvertFrom-Json } catch {} }
  if ($sante) {
    $fails = 0
    $items += Item 'Page Accueil' 'ok' 'Fonctionne'
  } else {
    $fails++
    if ($fails -ge 2) {
      Log 'La page ne répond plus : redémarrage automatique'
      Stop-Accueil; Start-Sleep -Seconds 3; Start-Accueil; $fails = 0
      $items += Item 'Page Accueil' 'repare' 'Ne répondait plus : redémarrée automatiquement'
    } else { $items += Item 'Page Accueil' 'attention' 'Ne répond pas, nouvel essai dans 30 secondes' }
  }

  # 2. Internet
  $net = Get-Url 'https://hotel-la-rocade.amenitiz.io/' 10
  if ($net) { $items += Item 'Internet' 'ok' 'Connexion OK' } else { $items += Item 'Internet' 'panne' 'Pas d''internet ou Amenitiz injoignable (vérifiez la box)' }

  # 3. Réservations Amenitiz de chaque hôtel (doivent arriver toutes les 30 secondes)
  $stale = $false
  if ($sante -and $sante.hotels) {
    foreach ($p in $sante.hotels.PSObject.Properties) {
      $h = $p.Value; $sec = [int]$h.secondes; $nom = 'Réservations ' + $h.nom
      if ($sec -ge 0 -and $sec -le 180) { $items += Item $nom 'ok' ('À jour (il y a ' + $sec + ' s)') }
      elseif ([string]$h.extension -like 'Pas connect*') { $items += Item $nom 'panne' 'Chrome n''est plus connecté à Amenitiz : ouvrez Amenitiz dans Chrome et reconnectez-vous'; $stale = $true }
      elseif ($sec -lt 0) { $items += Item $nom 'attention' 'Aucune réservation reçue pour l''instant'; $stale = $true }
      else { $items += Item $nom 'attention' ('Dernière mise à jour il y a ' + [int]($sec / 60) + ' min'); $stale = $true }
    }
  }

  # 4. Chrome ouvert (l'extension en a besoin) : relancé tout seul s'il a été fermé
  $chromeOn = @(Get-Process -Name chrome -ErrorAction SilentlyContinue).Count -gt 0
  if ($chromeOn) { $items += Item 'Chrome + extension' 'ok' 'Chrome est ouvert (Amenitiz + VosFactures gardés ouverts derrière)' }
  elseif (((Get-Date) - $lastChrome).TotalMinutes -ge 1) {
    $c = Find-Chrome
    if ($c) {
      try { Start-Process -FilePath $c -ArgumentList @('--start-minimized', 'https://hotel-la-rocade.amenitiz.io/fr/admin/dashboard') -WindowStyle Minimized; Log 'Chrome était fermé : relancé automatiquement (réduit)' } catch {}
    }
    $lastChrome = Get-Date
    $items += Item 'Chrome + extension' 'repare' 'Chrome était fermé : relancé automatiquement'
  } else { $items += Item 'Chrome + extension' 'attention' 'Chrome est fermé : il sera relancé automatiquement dans 1 minute' }

  # 5. Menu QR du restaurant et imprimante (ordinateur de Pamiers seulement)
  if ($hasMenu) {
    $m = Get-Url ("http://localhost:$menuPort/api/info") 10
    if ($m) { $items += Item 'Menu QR (restaurant)' 'ok' 'Fonctionne' } else { $items += Item 'Menu QR (restaurant)' 'panne' 'Ne répond pas (son propre gardien le relance toutes les 5 minutes)' }
    if ($menuPublic) {
      $pm = Get-Url ($menuPublic.TrimEnd('/') + '/api/info') 15
      if ($pm) { $items += Item 'Menu QR en 4G (internet)' 'ok' 'Accessible depuis internet' } else { $items += Item 'Menu QR en 4G (internet)' 'attention' 'Pas accessible depuis internet en ce moment (Tailscale)' }
    }
    try {
      $pr = @(Get-CimInstance Win32_Printer -ErrorAction Stop | Where-Object { $_.Name -match 'L2730' -and $_.Name -notmatch 'fax|phone|tele' })
      if ($pr.Count -eq 0) { $items += Item 'Imprimante Brother' 'attention' 'Imprimante introuvable' }
      elseif ($pr[0].WorkOffline) { $items += Item 'Imprimante Brother' 'panne' 'Hors ligne : vérifiez qu''elle est allumée et branchée' }
      else { $items += Item 'Imprimante Brother' 'ok' 'Prête' }
    } catch {}
  }

  # 6. Feuille des recouches imprimée chaque matin à 8 h (ordinateur de Pamiers seulement)
  if ($hasMenu) {
    $now = Get-Date; $today = $now.ToString('yyyy-MM-dd')
    $rf = Join-Path $dataDir 'recouches-imprime.txt'
    $st = ''; if (Test-Path $rf) { try { $st = (Get-Content $rf -Raw).Trim() } catch {} }
    if ($st.StartsWith($today)) { $items += Item 'Feuille des recouches (8 h)' 'ok' ('Imprimée ce matin' + $(if ($st.Length -gt 11) { ' à ' + $st.Substring(11) } else { '' })) }
    elseif ($now.Hour -lt 8 -or ($now.Hour -eq 8 -and $now.Minute -lt 35)) { $items += Item 'Feuille des recouches (8 h)' 'ok' 'Impression prévue à 8 h' }
    else {
      # pas imprimée : après midi le logiciel ne le fait plus tout seul, le gardien la relance une fois
      if ($now.Hour -ge 12 -and $recRepair -ne $today) {
        $recRepair = $today
        try { [IO.File]::WriteAllText((Join-Path $dataDir 'imprimer-recouches-maintenant.txt'), 'gardien', $utf8); Log 'Feuille des recouches pas imprimée ce matin : impression relancée' } catch {}
      }
      $items += Item 'Feuille des recouches (8 h)' 'panne' 'Pas imprimée ce matin : vérifiez la Brother (papier, allumée) ; nouvel essai automatique'
    }
  }

  # 7. Connexion de Chrome à VosFactures (factures automatiques) : vérifiée par l'extension toutes les 2 minutes
  $sf = Join-Path $dataDir 'sessions.json'
  $vfEtat = ''
  if (Test-Path $sf) {
    try {
      $sj = Get-Content $sf -Raw -Encoding UTF8 | ConvertFrom-Json
      $age = ((Get-Date) - [DateTime]::Parse([string]$sj.quand)).TotalMinutes
      if ($age -gt 10) { $items += Item 'VosFactures (factures auto)' 'attention' 'Pas de nouvelles de l''extension Chrome depuis plus de 10 minutes' }
      elseif ([string]$sj.vosfactures -eq 'ok') { $items += Item 'VosFactures (factures auto)' 'ok' 'Chrome est connecté à VosFactures'; $vfEtat = 'ok' }
      elseif ([string]$sj.vosfactures -eq 'deconnecte') { $items += Item 'VosFactures (factures auto)' 'panne' 'Chrome n''est plus connecté à VosFactures : ouvrez cordes.vosfactures.fr dans Chrome et reconnectez-vous (cochez « Se souvenir de moi »)'; $vfEtat = 'deconnecte' }
      else { $items += Item 'VosFactures (factures auto)' 'attention' 'VosFactures ne répond pas (internet ?)' }
    } catch {}
  }
  # Secours (si l'extension n'envoie pas encore son état) : on regarde le journal des factures
  if (-not $vfEtat) {
    try {
      $last = @(Get-Content $logFile -Tail 400 -Encoding UTF8 | Where-Object { $_ -match 'facture VosFactures|Facture VosFactures F/' }) | Select-Object -Last 1
      if ($last -match 'Pas connect') {
        $items += Item 'VosFactures (factures auto)' 'panne' 'Chrome n''est plus connecté à VosFactures : ouvrez cordes.vosfactures.fr dans Chrome et reconnectez-vous (cochez « Se souvenir de moi »)'; $vfEtat = 'deconnecte'
      } elseif (-not (Test-Path $sf)) { $items += Item 'VosFactures (factures auto)' 'ok' 'Pas d''erreur de connexion' }
    } catch {}
  }
  # Alerte par e-mail à Ivo dès que VosFactures se déconnecte (une seule fois par déconnexion)
  if ($vfEtat -eq 'deconnecte' -and $vfAlerte -ne 'envoyee') {
    try {
      $ed = Join-Path $dataDir 'envois'
      if (-not (Test-Path $ed)) { New-Item -ItemType Directory -Path $ed | Out-Null }
      $al = [ordered]@{ a = @('pic09100@gmail.com'); cc = @(); objet = '⚠️ VosFactures déconnecté - Hôtel La Rocade'; texte = ('Bonjour Ivo,' + [char]13 + [char]10 + [char]13 + [char]10 + 'Chrome n''est plus connecté à VosFactures sur l''ordinateur de l''hôtel : les factures automatiques sont en attente.' + [char]13 + [char]10 + 'Ouvrez cordes.vosfactures.fr dans Chrome et reconnectez-vous (cochez « Se souvenir de moi »). Les factures en attente partiront toutes seules juste après.' + [char]13 + [char]10 + [char]13 + [char]10 + 'Message automatique de la page Accueil La Rocade.'); pieces = @() }
      [IO.File]::WriteAllText((Join-Path $ed ('alerte-vosfactures-' + (Get-Date).ToString('yyyyMMdd-HHmm') + '.envoi')), ($al | ConvertTo-Json), $utf8)
      Log 'VosFactures déconnecté : alerte envoyée par e-mail à Ivo'
    } catch {}
    $vfAlerte = 'envoyee'
  }
  if ($vfEtat -eq 'ok') { $vfAlerte = '' }

  # Écriture de l'état + journal des changements
  $global = 'ok'
  foreach ($i in $items) { if ($i.etat -eq 'panne') { $global = 'panne' } elseif ($i.etat -ne 'ok' -and $global -eq 'ok') { $global = 'attention' } }
  foreach ($i in $items) {
    $k = $i.nom
    if ($prevState.ContainsKey($k) -and $prevState[$k] -ne $i.etat) { Log ($k + ' : ' + $prevState[$k] + ' -> ' + $i.etat + ' (' + $i.detail + ')') }
    $prevState[$k] = $i.etat
  }
  $etat = [ordered]@{ controle = (Get-Date).ToString('dd/MM/yyyy HH:mm:ss'); global = $global; elements = @($items) }
  try { [IO.File]::WriteAllText($etatFile, ($etat | ConvertTo-Json -Depth 4), $utf8) } catch {}

  # Pont Projet 2027 (serveur Infomaniak <-> menu de Pamiers et Brother) : toujours en marche
  $pontPs = Join-Path $root 'pont-serveur.ps1'
  if ((Test-Path $pontPs) -and (Test-Path (Join-Path $root 'pont-cle.txt'))) {
    $pontOk = $false
    try { $mx = [System.Threading.Mutex]::OpenExisting('Local\Projet2027Pont'); $mx.Dispose(); $pontOk = $true } catch {}
    if (-not $pontOk) {
      try { Start-Process -FilePath 'powershell.exe' -WindowStyle Hidden -ArgumentList @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-WindowStyle', 'Hidden', '-File', ('"' + $pontPs + '"')); Log 'Pont Projet 2027 (re)lancé' } catch { Log ('ERREUR pont : ' + $_.Exception.Message) }
    }
  }
  # Lien direct entre les pages Accueil des ordinateurs, par le Cœur (24/12/2026)
  $lienPs = Join-Path $root 'lien-coeur.ps1'
  if (Test-Path $lienPs) {
    $lienOk = $false
    try { $mx = [System.Threading.Mutex]::OpenExisting('Local\Projet2027Lien'); $mx.Dispose(); $lienOk = $true } catch {}
    if (-not $lienOk) { try { Start-Process -FilePath 'powershell.exe' -WindowStyle Hidden -ArgumentList @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-WindowStyle', 'Hidden', '-File', ('"' + $lienPs + '"')); Log 'Lien entre ordinateurs (re)lancé' } catch { Log ('ERREUR lien : ' + $_.Exception.Message) } }
  }
  # Exploration de Lock Manager, lecture seule, une fois par version (19/12/2026, ordinateur de La Rocade)
  $lmx = Join-Path $root 'explorer-lm.ps1'
  if (($env:COMPUTERNAME -eq 'DESKTOP-K6P91AR') -and (Test-Path $lmx) -and -not $script:lmxLance) {
    $script:lmxLance = $true
    try { Start-Process -FilePath 'powershell.exe' -WindowStyle Hidden -ArgumentList @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-WindowStyle', 'Hidden', '-File', ('"' + $lmx + '"')); Log 'Exploration Lock Manager lancee' } catch { Log ('ERREUR exploration LM : ' + $_.Exception.Message) }
  }
  # Imprimante de La Métairie (19/12/2026) : imprime les PDF envoyés par le Cœur (e-mail « IMPRIMANTE METAIRIE … »)
  $impPs = Join-Path $root 'imprimante.ps1'
  if (Test-Path $impPs) {
    $impOk = $false
    try { $mx = [System.Threading.Mutex]::OpenExisting('Local\Projet2027Imprimante'); $mx.Dispose(); $impOk = $true } catch {}
    if (-not $impOk) {
      $impMsg = 'gardien : imprimante lancee'
      try { Start-Process -FilePath 'powershell.exe' -WindowStyle Hidden -ArgumentList @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-WindowStyle', 'Hidden', '-File', ('"' + $impPs + '"')); Log 'Imprimante Projet 2027 (re)lancée' } catch { Log ('ERREUR imprimante : ' + $_.Exception.Message); $impMsg = 'gardien : ERREUR lancement ' + $_.Exception.Message }
      if (-not $script:impSigne -or ((Get-Date) - $script:impSigne).TotalMinutes -ge 10) {
        $script:impSigne = Get-Date
        try { $null = (New-Object Net.WebClient).DownloadString('https://200-234-73-222.sslip.io/api/imprimante/signe?pc=' + [Uri]::EscapeDataString([string]$env:COMPUTERNAME) + '&m=' + [Uri]::EscapeDataString($impMsg)) } catch {}
      }
    }
  }
  # Robot des codes des chambres (Lock Manager) : lundi et vendredi à partir de 9 h, 3 essais au plus, ou à la demande
  $crPs = Join-Path $root 'codes-robot.ps1'
  $crStop = Join-Path $dataDir 'codes-robot-stop.txt'
  if (Test-Path $crStop) {
    try {
      Get-CimInstance Win32_Process -Filter "Name='powershell.exe'" | Where-Object { $_.CommandLine -like '*codes-robot.ps1*' } | ForEach-Object { Invoke-CimMethod -InputObject $_ -MethodName Terminate | Out-Null; Log 'Robot des codes arrêté (demande d''arrêt)' }
      Remove-Item $crStop -Force
    } catch { Log ('ERREUR arrêt robot des codes : ' + $_.Exception.Message) }
  }
  if (Test-Path $crPs) {
    try {
      $lancer = Test-Path (Join-Path $dataDir 'codes-robot-maintenant.txt')
      $n2 = Get-Date
      if (-not $lancer -and -not ((Test-Path (Join-Path $dataDir 'codes-robot-pause.txt')) -and ([IO.File]::ReadAllText((Join-Path $dataDir 'codes-robot-pause.txt')) -match 'pause')) -and ($n2.DayOfWeek -eq 'Monday' -or $n2.DayOfWeek -eq 'Friday') -and ($n2.Hour * 60 + $n2.Minute) -ge 540 -and $n2.Hour -lt 19) {
        $st = @(); try { $st = ([IO.File]::ReadAllText((Join-Path $dataDir 'codes-robot-dernier.txt'))).Trim().Split(' ') } catch {}
        if ($st.Count -lt 4 -or $st[0] -ne $n2.ToString('yyyy-MM-dd')) { $lancer = $true }
        else {
          $age = ($n2 - [DateTime]::ParseExact(($st[0] + ' ' + $st[1]), 'yyyy-MM-dd HH:mm', $null)).TotalMinutes
          if ((($st[2] -eq 'ECHEC' -and $age -ge 20) -or ($st[2] -eq 'ENCOURS' -and $age -ge 45)) -and [int]$st[3] -lt 3) { $lancer = $true }
        }
      }
      if ($lancer) {
        $enMarche = $false
        try { $mx = [System.Threading.Mutex]::OpenExisting('Local\CodesRobotRocade'); $mx.Dispose(); $enMarche = $true } catch {}
        if (-not $enMarche) {
          Start-Process -FilePath 'powershell.exe' -WindowStyle Hidden -ArgumentList @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-WindowStyle', 'Hidden', '-File', ('"' + $crPs + '"'))
          Log 'Robot des codes des chambres lancé'
          Start-Sleep -Seconds 15
        }
      }
    } catch { Log ('ERREUR robot des codes : ' + $_.Exception.Message) }
  }
  # Icône du Bureau « Cœur toujours actif » (24/12/2026) : posée une seule fois, tant que ce n'est pas installé
  try {
    $fb = Join-Path $root 'installer-fond.bat'; $fm = Join-Path $dataDir 'coeur-fond-icone.txt'
    if ((Test-Path $fb) -and (Test-Path (Join-Path $root 'installer-fond.ps1')) -and (Test-Path (Join-Path $root 'coeur-fond.ps1')) -and -not (Test-Path $fm)) {
      Copy-Item $fb (Join-Path ([Environment]::GetFolderPath('Desktop')) '3 - Coeur toujours actif.bat') -Force
      [IO.File]::WriteAllText($fm, (Get-Date).ToString('yyyy-MM-dd HH:mm'), $utf8); Log 'Icône « Coeur toujours actif » posée sur le Bureau'
    }
  } catch { Log ('ERREUR icône Coeur en fond : ' + $_.Exception.Message) }
  # Démonstration du menu QR (25/12/2026, Ivo) : icône sur le Bureau du 1er étage de La Métairie, ouverte une fois toute seule
  try {
    if (([string]$env:COMPUTERNAME).ToUpper() -eq 'DESKTOP-TKO2OLM') {
      $demoUrl = 'https://menu.200-234-73-222.sslip.io/demo/qr'; $dm = Join-Path $dataDir 'demo-qr-icone.txt'
      $demoLnk = Join-Path ([Environment]::GetFolderPath('Desktop')) 'Demo restaurant - QR code.url'
      if (-not (Test-Path $demoLnk)) { [IO.File]::WriteAllText($demoLnk, "[InternetShortcut]`r`nURL=$demoUrl`r`n", $utf8); Log 'Icône « Demo restaurant - QR code » posée sur le Bureau' }
      if (-not (Test-Path $dm)) { [IO.File]::WriteAllText($dm, (Get-Date).ToString('yyyy-MM-dd HH:mm'), $utf8); Start-Process $demoUrl; Log 'Page de démonstration du menu QR ouverte' }
    }
  } catch { Log ('ERREUR icône démonstration : ' + $_.Exception.Message) }
  # Icône du Bureau « Commandes restaurant » (25/12/2026) : posée une seule fois
  try {
    $cu = Join-Path $root 'commandes-restaurant.url'; $cm = Join-Path $dataDir 'commandes-icone.txt'
    if ((Test-Path $cu) -and -not (Test-Path $cm)) {
      Copy-Item $cu (Join-Path ([Environment]::GetFolderPath('Desktop')) 'Commandes restaurant.url') -Force
      [IO.File]::WriteAllText($cm, (Get-Date).ToString('yyyy-MM-dd HH:mm'), $utf8); Log 'Icône « Commandes restaurant » posée sur le Bureau'
    }
  } catch { Log ('ERREUR icône Commandes restaurant : ' + $_.Exception.Message) }
  # Icône du Bureau « Nouveau site La Rocade » (28/12/2026, Ivo) : posée une seule fois (étage de La Métairie)
  try {
    $su = Join-Path $root 'site-rocade.url'; $sm = Join-Path $dataDir 'site-rocade-icone.txt'
    if ((Test-Path $su) -and -not (Test-Path $sm)) {
      Copy-Item $su (Join-Path ([Environment]::GetFolderPath('Desktop')) 'Nouveau site La Rocade.url') -Force
      [IO.File]::WriteAllText($sm, (Get-Date).ToString('yyyy-MM-dd HH:mm'), $utf8); Log 'Icône « Nouveau site La Rocade » posée sur le Bureau'
    }
  } catch { Log ('ERREUR icône Nouveau site La Rocade : ' + $_.Exception.Message) }
  # Icône du Bureau « Administrateur La Rocade » (01/01/2027, Ivo) : page /gerer, posée une seule fois (étage de La Métairie)
  try {
    $gu = Join-Path $root 'admin-rocade.url'; $gm = Join-Path $dataDir 'admin-rocade-icone.txt'
    if ((Test-Path $gu) -and -not (Test-Path $gm)) {
      Copy-Item $gu (Join-Path ([Environment]::GetFolderPath('Desktop')) 'Administrateur La Rocade.url') -Force
      $s2 = Join-Path $root 'site-rocade.url'; if (Test-Path $s2) { Copy-Item $s2 (Join-Path ([Environment]::GetFolderPath('Desktop')) 'Nouveau site La Rocade.url') -Force }
      [IO.File]::WriteAllText($gm, (Get-Date).ToString('yyyy-MM-dd HH:mm'), $utf8); Log 'Icône « Administrateur La Rocade » posée sur le Bureau'
    }
  } catch { Log ('ERREUR icône Administrateur La Rocade : ' + $_.Exception.Message) }
  # Accès à distance (28/12/2026, Ivo : diriger les 3 ordinateurs de n'importe lequel) : Bureau à distance Chrome
  try {
    $bur = [Environment]::GetFolderPath('Desktop')
    $pu = Join-Path $root 'piloter-ordinateurs.url'; $pm = Join-Path $dataDir 'piloter-icone.txt'
    if ((Test-Path $pu) -and -not (Test-Path $pm)) {
      Copy-Item $pu (Join-Path $bur 'Diriger les ordinateurs.url') -Force
      [IO.File]::WriteAllText($pm, (Get-Date).ToString('yyyy-MM-dd HH:mm'), $utf8); Log 'Icône « Diriger les ordinateurs » posée sur le Bureau'
    }
    # Icône d'installation : là tant que le programme de Google n'est pas installé, enlevée ensuite
    $ab = Join-Path $root 'acces-distance.bat'; $ai = Join-Path $bur 'Installer acces a distance.bat'
    if ((Test-Path $ab) -and (Test-Path (Join-Path $root 'acces-distance.ps1'))) {
      $adOk = [bool](Get-Service -Name 'chromoting' -ErrorAction SilentlyContinue)
      if (-not $adOk -and -not (Test-Path $ai)) { Copy-Item $ab $ai -Force; Log 'Icône « Installer accès à distance » posée sur le Bureau' }
      elseif ($adOk -and (Test-Path $ai) -and ((Get-Service -Name 'chromoting').Status -eq 'Running')) { Remove-Item $ai -Force; Log 'Accès à distance en marche : icône d''installation enlevée' }
    }
  } catch { Log ('ERREUR icônes accès à distance : ' + $_.Exception.Message) }
  # ---------- Mise à jour automatique par le Cœur (Ivo, 12/12/2026) ----------
  # Toutes les 10 minutes : liste des programmes sur https://200-234-73-222.sslip.io/bras/liste.json ;
  # ce qui a changé est téléchargé, vérifié (empreinte + syntaxe des .ps1), l'ancienne version gardée (.avant-maj),
  # et si la page Accueil ne repart pas dans les 3 minutes après une mise à jour de accueil.ps1 : retour à l'ancienne version.
  try {
    if ($script:majVerif -and ((Get-Date) - $script:majVerif.quand).TotalMinutes -ge 3) {
      $okPage = $null -ne (Get-Url 'http://localhost:8767/' 10)
      if (-not $okPage) {
        $dst = $script:majVerif.dest
        if (Test-Path ($dst + '.avant-maj')) { Copy-Item -Path ($dst + '.avant-maj') -Destination $dst -Force }
        Add-Content -Path (Join-Path $dataDir 'maj-refus.txt') -Value $script:majVerif.sha -Encoding UTF8
        Log ('Mise à jour du Cœur annulée (la page ne repartait pas) : ' + $script:majVerif.nom)
        Stop-Accueil; Start-Sleep -Seconds 2; Start-Accueil
      } else { Log ('Mise à jour du Cœur vérifiée : ' + $script:majVerif.nom) }
      $script:majVerif = $null
    }
    if (-not $script:majProchaine) { $script:majProchaine = (Get-Date).AddMinutes(1) }
    if ((Get-Date) -ge $script:majProchaine) {
      $script:majProchaine = (Get-Date).AddMinutes(10)
      [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
      $base = 'https://200-234-73-222.sslip.io/bras/'
      $wc = New-Object Net.WebClient; $wc.Encoding = [Text.Encoding]::UTF8
      $liste = $wc.DownloadString($base + 'liste.json') | ConvertFrom-Json
      $refus = @(); $rf2 = Join-Path $dataDir 'maj-refus.txt'
      if (Test-Path $rf2) { $refus = @(Get-Content $rf2 -Encoding UTF8 | ForEach-Object { ([string]$_).Trim() }) }
      $pc = ([string]$env:COMPUTERNAME).ToUpper()
      foreach ($f in @($liste.fichiers)) {
        $pour = @($f.ordinateurs | ForEach-Object { ([string]$_).ToUpper() })
        if (($pour -notcontains '*') -and ($pour -notcontains $pc)) { continue }
        $dst = Join-Path $root ([string]$f.chemin)
        if ($f.si_present -and -not (Test-Path $dst)) { continue }
        $sha = ([string]$f.sha256).ToUpper()
        if ($refus -contains $sha) { continue }
        if ((Test-Path $dst) -and ((Get-FileHash -Path $dst -Algorithm SHA256).Hash -eq $sha)) { continue }
        $octets = $wc.DownloadData($base + 'f/' + [Uri]::EscapeDataString([string]$f.nom))
        $h = [BitConverter]::ToString(([Security.Cryptography.SHA256]::Create()).ComputeHash($octets)).Replace('-', '')
        if ($h -ne $sha) { Log ('Mise à jour du Cœur refusée (fichier abîmé) : ' + $f.nom); continue }
        $tmp = $dst + '.nouveau'
        [IO.File]::WriteAllBytes($tmp, $octets)
        if ($dst -like '*.ps1') {
          $errs = $null; $null = [System.Management.Automation.Language.Parser]::ParseFile($tmp, [ref]$null, [ref]$errs)
          if ($errs -and $errs.Count -gt 0) { Remove-Item $tmp -Force; Add-Content -Path $rf2 -Value $sha -Encoding UTF8; Log ('Mise à jour du Cœur refusée (erreur dans le programme) : ' + $f.nom); continue }
        }
        if (Test-Path $dst) { Copy-Item -Path $dst -Destination ($dst + '.avant-maj') -Force }
        Move-Item -Path $tmp -Destination $dst -Force
        Log ('Mise à jour reçue du Cœur : ' + $f.chemin)
        if ($f.nom -eq 'accueil.ps1') { $script:majVerif = @{ quand = (Get-Date); dest = $dst; sha = $sha; nom = [string]$f.nom } }
      }
      [IO.File]::WriteAllText((Join-Path $dataDir 'maj-derniere.txt'), (Get-Date).ToString('yyyy-MM-dd HH:mm'), $utf8)
    }
  } catch { Log ('Mise à jour du Cœur impossible pour l''instant : ' + $_.Exception.Message) }
  Start-Sleep -Seconds 30
  # Nouvelle version du gardien installée : il se remplace tout seul
  try {
    if ((Get-Item $selfPath).LastWriteTime -ne $selfStamp) {
      Log 'Nouvelle version du gardien : redémarrage'
      $mutex.ReleaseMutex(); $mutex.Dispose()
      Start-Process -FilePath 'powershell.exe' -WindowStyle Hidden -ArgumentList @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-WindowStyle', 'Hidden', '-File', ('"' + $selfPath + '"'))
      exit
    }
  } catch {}
}
