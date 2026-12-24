# Projet 2027 - controle de la page Accueil de cet ordinateur (lance toutes les 5 minutes, cache).
# 1. Repare : relance la page si elle ne repond plus, redemande les reservations a Amenitiz si elles sont en retard.
# 2. Rapporte : ecrit un petit resume (numeros de reservation + empreinte des commentaires, pas de noms)
#    dans "Partage hotels\_controle-accueil" ; le serveur compare les 3 ordinateurs et previent si ce n'est pas pareil.
# 3. Relais Amenitiz (10/12/2026) : l'ordinateur dont Chrome est connecte a Amenitiz (Pamiers) depose ses exports
#    dans "Partage hotels\_amenitiz" ; un ordinateur dont Chrome est deconnecte (Cordes) les reprend tout seul,
#    pour que sa page Accueil reste a jour sans que personne ait a se reconnecter.
# 4. Se met a jour tout seul depuis GitHub (toutes les 30 min), seulement si la nouvelle version est sans faute.
# 0. Gardien : pas de veille, ecran allume, demarrage automatique, Chrome rouvert s'il est ferme, diagnostic pour le Coeur.
$ErrorActionPreference = 'SilentlyContinue'
$Version = '2026-12-24a'
$Base = 'http://localhost:8767'
$Ici = 'C:\CommandeQR'
$Moi = $env:COMPUTERNAME
$Journal = Join-Path $Ici 'data\controle-accueil.log'
$EtatFich = Join-Path $Ici 'data\controle-accueil-etat.json'
$Source = 'https://200-234-73-222.sslip.io/bras/f/accueil-rapport.ps1'
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

function Log($t) {
  try {
    if ((Test-Path $Journal) -and (Get-Item $Journal).Length -gt 500KB) { Move-Item $Journal "$Journal.ancien" -Force }
    Add-Content -Path $Journal -Value ("{0:dd/MM/yyyy HH:mm:ss} {1}" -f (Get-Date), $t) -Encoding UTF8
  } catch {}
}
function LireJson($chemin) {
  try {
    $r = Invoke-WebRequest -Uri ($Base + $chemin) -TimeoutSec 20 -UseBasicParsing
    $txt = [Text.Encoding]::UTF8.GetString($r.RawContentStream.ToArray())
    return ($txt | ConvertFrom-Json)
  } catch { return $null }
}
function Poster($chemin) { try { Invoke-WebRequest -Uri ($Base + $chemin) -Method Post -TimeoutSec 20 -UseBasicParsing | Out-Null } catch {} }
function Empreinte($t) {
  $t = (($t -as [string]) -replace '\s+', ' ').Trim().ToLowerInvariant()
  $sha = [Security.Cryptography.SHA1]::Create()
  return (($sha.ComputeHash([Text.Encoding]::UTF8.GetBytes($t)) | ForEach-Object { $_.ToString('x2') }) -join '').Substring(0, 10)
}

$etat = @{}
try { if (Test-Path $EtatFich) { $o = Get-Content $EtatFich -Raw | ConvertFrom-Json; $o.PSObject.Properties | ForEach-Object { $etat[$_.Name] = $_.Value } } } catch {}
$maintenant = Get-Date
$reparations = @()

# ---- 0. Gardien de l'ordinateur (10/12/2026) : il doit rester allume, avec Chrome ouvert, 24 h sur 24 ----
$diag = [ordered]@{}
$heure = $maintenant.Hour
try { $diag['demarrage'] = (Get-CimInstance Win32_OperatingSystem).LastBootUpTime.ToString('dd/MM/yyyy HH:mm') } catch {}
# a) Une fois par jour : jamais de mise en veille, ecran toujours allume (sur secteur)
$jour = $maintenant.ToString('yyyy-MM-dd')
if ($etat['veille'] -ne $jour) {
  try {
    powercfg /change standby-timeout-ac 0 | Out-Null
    powercfg /change hibernate-timeout-ac 0 | Out-Null
    powercfg /change monitor-timeout-ac 0 | Out-Null
    $etat['veille'] = $jour
    Log 'Veille et extinction de l ecran desactivees (controle du jour).'
  } catch {}
}
# b) Le controle demarre aussi a l'ouverture de la session (en plus de la tache toutes les 5 min)
try {
  $demarrage = [Environment]::GetFolderPath('Startup')
  $vbsCtl = Join-Path $Ici 'accueil-rapport.vbs'
  $lienCtl = Join-Path $demarrage 'Projet 2027 - Controle Accueil.vbs'
  if ((Test-Path $vbsCtl) -and -not (Test-Path $lienCtl)) { Copy-Item $vbsCtl $lienCtl -Force; $reparations += 'controle ajoute au demarrage'; Log 'Controle ajoute au demarrage de la session.' }
  $vbsPage = Join-Path $Ici 'accueil-demarrer.vbs'
  $lienPage = @(Get-ChildItem $demarrage -Filter '*.vbs' -ErrorAction SilentlyContinue | Where-Object { (Get-Content $_.FullName -Raw) -match 'accueil-demarrer' -or $_.Name -match 'Accueil La' })
  if ((Test-Path $vbsPage) -and $lienPage.Count -eq 0) { Copy-Item $vbsPage (Join-Path $demarrage 'Accueil La Rocade.vbs') -Force; $reparations += 'page Accueil ajoutee au demarrage'; Log 'Page Accueil ajoutee au demarrage de la session.' }
  $diag['demarrage_auto'] = (Test-Path $lienCtl)
} catch {}
# c) Chrome doit etre ouvert 24 h sur 24 : sans lui, Amenitiz n'envoie rien a la page Accueil
$chromeExe = @("$env:ProgramFiles\Google\Chrome\Application\chrome.exe", "${env:ProgramFiles(x86)}\Google\Chrome\Application\chrome.exe", "$env:LOCALAPPDATA\Google\Chrome\Application\chrome.exe") | Where-Object { Test-Path $_ } | Select-Object -First 1
$chromeOuvert = @(Get-Process chrome -ErrorAction SilentlyContinue).Count -gt 0
$diag['chrome'] = $chromeOuvert
if (-not $chromeOuvert -and $chromeExe) {
  try { Start-Process -FilePath $chromeExe -ArgumentList @($Base + '/'); $reparations += 'Chrome rouvert avec la page Accueil'; Log 'Chrome etait ferme : rouvert avec la page Accueil.'; Start-Sleep -Seconds 40 } catch {}
}
# d) Connexion automatique de Windows apres un redemarrage (sinon tout reste bloque sur l'ecran de connexion)
try { $diag['connexion_auto'] = ((Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Winlogon' -ErrorAction Stop).AutoAdminLogon -eq '1') } catch {}
try { $diag['redemarrage_en_attente'] = (Test-Path 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\WindowsUpdate\Auto Update\RebootRequired') } catch {}
try { $diag['maj_programmes'] = [string](Get-Content (Join-Path $Ici 'data\maj-derniere.txt') -Raw).Trim() } catch {}
try { $d = Get-PSDrive C; $diag['disque_libre_go'] = [math]::Round($d.Free / 1GB, 1) } catch {}
# f) Factures automatiques VosFactures : file d'attente et factures retirees (le Coeur previent si une facture est bloquee)
try {
  $tf = Join-Path $Ici 'data\vosfactures-travaux.json'
  if (Test-Path $tf) {
    $tr = @((Get-Content $tf -Raw -Encoding UTF8 | ConvertFrom-Json) | Where-Object { $_ })
    $diag['factures_en_attente'] = $tr.Count
    $diag['factures_bloquees'] = @($tr | Where-Object { [int]$_.essais -ge 3 }).Count
  }
  $ab = Join-Path $Ici 'data\vf-abandons.json'
  if (Test-Path $ab) {
    $diag['factures_retirees_24h'] = @((Get-Content $ab -Raw -Encoding UTF8 | ConvertFrom-Json) | Where-Object { $_ -and ($maintenant - [datetime]::Parse([string]$_.quand)).TotalHours -lt 24 } | ForEach-Object { [string]$_.resa + ' : ' + [string]$_.raison })
  }
} catch {}
# e) Ce qui s'est passe ces 3 derniers jours dans le journal de la page Accueil (sans noms : seulement les erreurs, coupees)
try {
  $jl = Join-Path $Ici 'data\accueil.log'
  if (Test-Path $jl) {
    # sans noms de clients : ce qui est entre parentheses est retire
    $diag['attribution_aucune'] = @(Get-Content $jl -Tail 3000 -Encoding UTF8 | Where-Object { $_ -match 'Attribution : AUCUNE' -and $_ -match ('^' + $maintenant.ToString('yyyy-MM-dd')) }).Count
    $diag['journal'] = @(Get-Content $jl -Tail 4000 -Encoding UTF8 | Where-Object { $_ -match 'ERREUR|Pas connect|redemarr|relanc|demarr' } | Select-Object -Last 12 |
      ForEach-Object { $l = ([string]$_) -replace '\([^)]*\)', '(...)'; if ($l.Length -gt 300) { $l.Substring(0, 300) } else { $l } })
  }
} catch {}
try {
  $diag['allumages'] = @(Get-WinEvent -FilterHashtable @{ LogName = 'System'; Id = 6005, 6006, 1074, 41, 42, 1; StartTime = $maintenant.AddDays(-4) } -MaxEvents 40 -ErrorAction Stop |
    Where-Object { $_.Id -ne 1 -or $_.ProviderName -match 'Power-Troubleshooter' } |
    ForEach-Object { '{0:dd/MM HH:mm} {1}' -f $_.TimeCreated, $(switch ($_.Id) { 6005 { 'demarrage' } 6006 { 'arret' } 1074 { 'arret/redemarrage demande' } 41 { 'arret brutal (courant ?)' } 42 { 'mise en veille' } 1 { 'sortie de veille' } }) })
} catch {}

# ---- 1. La page Accueil repond ? sinon on la relance ----
$sante = LireJson '/api/sante'
if (-not $sante) {
  $vbs = Join-Path $Ici 'accueil-demarrer.vbs'
  if (Test-Path $vbs) { Start-Process wscript.exe -ArgumentList "`"$vbs`"" ; Start-Sleep -Seconds 25 ; $sante = LireJson '/api/sante' }
  if ($sante) { $reparations += 'page Accueil relancee'; Log 'Page Accueil ne repondait plus : relancee.' }
  else { Log 'Page Accueil ne repond pas, meme apres relance.' }
}

# ---- 2. Reservations en retard ? on redemande a Amenitiz (de 7 h a 22 h) ----
$heure = $maintenant.Hour
if ($sante -and $heure -ge 6 -and $heure -lt 23) {
  foreach ($p in $sante.hotels.PSObject.Properties) {
    $s = [int]($p.Value.secondes)
    if ($s -gt 600) {
      $cle = 'actualise_' + $p.Name
      $dernier = $null; try { $dernier = [datetime]::Parse($etat[$cle]) } catch {}
      if (-not $dernier -or ($maintenant - $dernier).TotalMinutes -ge 10) {
        Poster ('/api/actualiser?h=' + $p.Name)
        $etat[$cle] = $maintenant.ToString('o')
        $reparations += ('mise a jour demandee pour ' + $p.Name)
        Log ("Reservations {0} en retard ({1} s) : mise a jour demandee a Amenitiz." -f $p.Name, $s)
      }
    }
  }
}

$bureau = [Environment]::GetFolderPath('Desktop')
$candidats = @((Join-Path $bureau 'Partage hotels'), "$env:USERPROFILE\Desktop\Partage hotels", "$env:USERPROFILE\OneDrive\Desktop\Partage hotels", "$env:USERPROFILE\OneDrive\Bureau\Partage hotels")
$partage = $candidats | Where-Object { Test-Path $_ } | Select-Object -First 1
$exportsVus = @()
# ---- 2 bis. Relais Amenitiz par le dossier partage ----
if ($partage -and $sante) {
  $relais = Join-Path $partage '_amenitiz'
  if (-not (Test-Path $relais)) { New-Item -ItemType Directory -Path $relais | Out-Null }
  foreach ($h in @('rocade', 'metairie')) {
    $s = $null; try { $s = [int]($sante.hotels.$h.secondes) } catch {}
    $ext = ''; try { $ext = [string]$sante.hotels.$h.extension } catch {}
    $copie = Join-Path $relais ($h + '.xlsx')
    # dossier de l'export : data\amenitiz-metairie pour La Metairie, data\amenitiz (sans nom) pour La Rocade
    $motif = $(if ($h -eq 'rocade') { '\\amenitiz(-rocade)?\\' } else { '\\amenitiz-' + $h + '\\' })
    if ($null -ne $s -and $s -lt 180 -and $ext -eq 'OK') {
      # Donneur : nos reservations sont fraiches -> on depose le dernier export de cet hotel
      $f = Get-ChildItem -Path (Join-Path $Ici 'data') -Filter '*.xlsx' -Recurse -ErrorAction SilentlyContinue |
           Where-Object { $_.Length -gt 2000 -and $_.FullName -match $motif -and ($maintenant - $_.LastWriteTime).TotalMinutes -lt 15 } |
           Sort-Object LastWriteTime -Descending | Select-Object -First 1
      if ($f) {
        $exportsVus += $f.FullName.Substring($Ici.Length)
        if (-not (Test-Path $copie) -or (Get-Item $copie).LastWriteTime -lt $f.LastWriteTime) {
          $tmp = Join-Path $env:TEMP ('relais-' + $h + '.xlsx'); Copy-Item $f.FullName $tmp -Force; Move-Item $tmp $copie -Force
        }
      }
    } elseif ($null -ne $s -and $s -gt 600 -and $heure -ge 6 -and $heure -lt 23 -and (Test-Path $copie)) {
      # Receveur : Chrome deconnecte d Amenitiz depuis plus de 10 min -> on reprend l'export depose par l'autre ordinateur
      $c = Get-Item $copie
      $cle = 'relais_' + $h
      if (($maintenant - $c.LastWriteTime).TotalMinutes -lt 30 -and $etat[$cle] -ne $c.LastWriteTime.ToString('o')) {
        try {
          $octets = [IO.File]::ReadAllBytes($c.FullName)
          Invoke-WebRequest -Uri ($Base + '/api/import?h=' + $h) -Method Post -Body $octets -ContentType 'application/octet-stream' -Headers @{ 'X-LaRocade' = 'extension' } -TimeoutSec 30 -UseBasicParsing | Out-Null
          $etat[$cle] = $c.LastWriteTime.ToString('o')
          $reparations += ('reservations ' + $h + ' reprises du dossier partage')
          Log ("Chrome deconnecte d'Amenitiz : reservations {0} reprises du dossier partage ({1:HH:mm})." -f $h, $c.LastWriteTime)
        } catch { Log ('Relais Amenitiz ' + $h + ' refuse par la page : ' + $_.Exception.Message) }
      }
    }
  }
  $s2 = LireJson '/api/sante'; if ($s2) { $sante = $s2 }
}

# ---- 2 ter. Copie des programmes de cet ordinateur dans le dossier partage (code seulement, aucune donnee client) ----
# Sert a installer la meme version sur un autre ordinateur (ex. attribution des chambres de l'etage vers Pamiers).
if ($partage) {
  try {
    $dest = Join-Path $partage ('_programmes\' + $env:COMPUTERNAME)
    $fichiers = @(Get-ChildItem $Ici -Filter '*.ps1' -ErrorAction SilentlyContinue | Where-Object { $_.Name -notmatch 'avant|v25' })
    $fichiers += @(Get-ChildItem (Join-Path $Ici 'extension-amenitiz') -File -ErrorAction SilentlyContinue | Where-Object { $_.Extension -ne '.txt' })
    # jamais de cle ni de code secret dans le dossier partage
    Get-ChildItem $dest -Recurse -Filter 'cle*.txt' -ErrorAction SilentlyContinue | Remove-Item -Force -ErrorAction SilentlyContinue
    foreach ($f in $fichiers) {
      $rel = $f.FullName.Substring($Ici.Length).TrimStart('\')
      $cible = Join-Path $dest $rel
      if (-not (Test-Path $cible) -or (Get-Item $cible).LastWriteTime -lt $f.LastWriteTime) {
        $dossier = Split-Path $cible -Parent
        if (-not (Test-Path $dossier)) { New-Item -ItemType Directory -Path $dossier -Force | Out-Null }
        Copy-Item $f.FullName $cible -Force
      }
    }
    $diag['attribution_active'] = (Test-Path (Join-Path $Ici 'data\attribution-active.txt'))
    # 10/12/2026 : l'attribution des chambres se fait desormais a Pamiers ; on l'arrete sur l'etage de La Metairie (sinon doublons)
    $attr = Join-Path $Ici 'data\attribution-active.txt'
    if ($env:COMPUTERNAME -eq 'DESKTOP-TKO2OLM' -and (Test-Path $attr)) {
      Move-Item $attr (Join-Path $Ici 'data\attribution-arretee-10-12.txt') -Force
      $reparations += 'attribution des chambres arretee ici (faite a Pamiers)'
      Log 'Attribution des chambres arretee sur cet ordinateur : elle se fait maintenant a Pamiers.'
    }
  } catch {}
}

# ---- 3. Resume pour le serveur ----
$hotels = @{}
foreach ($h in @('rocade', 'metairie')) {
  $d = LireJson ('/api/accueil?h=' + $h)
  if (-not $d) { continue }
  $lignes = @()
  foreach ($section in @('arrivees', 'recouches', 'departs')) {
    foreach ($r in @($d.$section)) {
      if (-not $r) { continue }
      $lignes += ('{0}|{1}|{2}|{3}' -f $section, $r.id, $r.depart, (Empreinte $r.commentaire))
    }
  }
  $sec = $null; try { $sec = [int]($sante.hotels.$h.secondes) } catch {}
  $hotels[$h] = @{ miseAJour = $d.miseAJour; secondes = $sec; extension = $(try { $sante.hotels.$h.extension } catch { '' }); lignes = @($lignes | Sort-Object) }
}
$etatPage = LireJson '/api/etat'
$elements = @()
if ($etatPage) { foreach ($e in @($etatPage.elements)) { $elements += @{ nom = $e.nom; etat = $e.etat; detail = $e.detail } } }
$rapport = @{
  ordinateur = $Moi; version = $Version; quand = $maintenant.ToString('yyyy-MM-ddTHH:mm:ss')
  page = [bool]$sante; reparations = $reparations; elements = $elements; hotels = $hotels; exports = $exportsVus; diagnostic = $diag
}

if ($partage) {
  $dossier = Join-Path $partage '_controle-accueil'
  if (-not (Test-Path $dossier)) { New-Item -ItemType Directory -Path $dossier | Out-Null }
  $fich = Join-Path $dossier ($Moi + '.json')
  $tmp = Join-Path $env:TEMP ('controle-accueil-' + $Moi + '.json')
  [IO.File]::WriteAllText($tmp, ($rapport | ConvertTo-Json -Depth 6), (New-Object Text.UTF8Encoding($false)))
  Move-Item $tmp $fich -Force
} else { Log 'Dossier Partage hotels introuvable sur le Bureau : resume envoye seulement au Coeur.' }
# 13/12/2026 : le resume part aussi directement au Coeur (ne depend plus du dossier partage)
try {
  $corps = [Text.Encoding]::UTF8.GetBytes(($rapport | ConvertTo-Json -Depth 6))
  Invoke-WebRequest -Uri 'https://200-234-73-222.sslip.io/bras/rapport' -Method Post -Body $corps -ContentType 'application/json; charset=utf-8' -TimeoutSec 30 -UseBasicParsing | Out-Null
} catch { Log ('Resume non recu par le Coeur : ' + $_.Exception.Message) }

# ---- 4. Le gardien recoit-il les mises a jour du Coeur ? (24/12/2026 : bloque a la reception de La Metairie)
# Sans mise a jour depuis 45 min : on reprend le gardien du Coeur (verifie) et on le relance, une fois par heure au plus.
try {
  $fMaj = Join-Path $Ici 'data\maj-derniere.txt'
  $ageMaj = $(if (Test-Path $fMaj) { ($maintenant - (Get-Item $fMaj).LastWriteTime).TotalMinutes } else { 9999 })
  $essaiG = $null; try { $essaiG = [datetime]::Parse($etat['gardien_repare']) } catch {}
  if ($ageMaj -gt 45 -and (-not $essaiG -or ($maintenant - $essaiG).TotalMinutes -ge 60)) {
    $etat['gardien_repare'] = $maintenant.ToString('o')
    $gNeuf = Join-Path $env:TEMP 'gardien-neuf.ps1'; $gIci = Join-Path $Ici 'accueil-gardien.ps1'
    Invoke-WebRequest -Uri 'https://200-234-73-222.sslip.io/bras/f/accueil-gardien.ps1' -OutFile $gNeuf -TimeoutSec 30 -UseBasicParsing -ErrorAction Stop
    $eg = $null; [void][System.Management.Automation.Language.Parser]::ParseFile($gNeuf, [ref]$null, [ref]$eg)
    if ((Get-Item $gNeuf).Length -gt 5000 -and (Get-Content $gNeuf -Raw) -match 'AccueilLaRocadeGardien' -and @($eg).Count -eq 0) {
      if (Test-Path $gIci) { Copy-Item $gIci ($gIci + '.avant-maj') -Force }
      Copy-Item $gNeuf $gIci -Force -ErrorAction Stop
      Get-CimInstance Win32_Process -Filter "Name='powershell.exe'" | Where-Object { $_.CommandLine -like '*accueil-gardien.ps1*' } | ForEach-Object { Invoke-CimMethod -InputObject $_ -MethodName Terminate | Out-Null }
      Start-Sleep -Seconds 2
      Start-Process -FilePath 'powershell.exe' -WindowStyle Hidden -ArgumentList @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-WindowStyle', 'Hidden', '-File', ('"' + $gIci + '"'))
      Log 'Le gardien ne recevait plus les mises a jour du Coeur : remplace et relance.'
    }
  }
} catch { Log ('Reparation du gardien impossible : ' + $_.Exception.Message) }

# ---- 5. Mise a jour automatique (une fois par heure) ----
$derniere = $null; try { $derniere = [datetime]::Parse($etat['maj']) } catch {}
if (-not $derniere -or ($maintenant - $derniere).TotalMinutes -ge 30) {
  $etat['maj'] = $maintenant.ToString('o')
  try {
    $neuf = Join-Path $env:TEMP 'accueil-rapport-neuf.ps1'
    Invoke-WebRequest -Uri $Source -OutFile $neuf -TimeoutSec 30 -UseBasicParsing
    $ancien = $MyInvocation.MyCommand.Path
    $erreurs = $null; $jetons = $null
    try { [void][System.Management.Automation.Language.Parser]::ParseFile($neuf, [ref]$jetons, [ref]$erreurs) } catch { $erreurs = @('lecture impossible') }
    if ((Test-Path $neuf) -and (Get-Item $neuf).Length -gt 1000 -and (Get-Content $neuf -Raw) -match 'Projet 2027 - controle de la page Accueil' -and @($erreurs).Count -eq 0) {
      if ((Get-FileHash $neuf).Hash -ne (Get-FileHash $ancien).Hash) { Copy-Item $neuf $ancien -Force; Log 'Controle mis a jour depuis GitHub.' }
    }
  } catch {}
}
try { $etat | ConvertTo-Json | Set-Content -Path $EtatFich -Encoding UTF8 } catch {}
