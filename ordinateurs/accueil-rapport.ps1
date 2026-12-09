# Projet 2027 - controle de la page Accueil de cet ordinateur (lance toutes les 5 minutes, cache).
# 1. Repare : relance la page si elle ne repond plus, redemande les reservations a Amenitiz si elles sont en retard.
# 2. Rapporte : ecrit un petit resume (numeros de reservation + empreinte des commentaires, pas de noms)
#    dans "Partage hotels\_controle-accueil" ; le serveur compare les 3 ordinateurs et previent si ce n'est pas pareil.
# 3. Se met a jour tout seul depuis GitHub (une fois par heure).
$ErrorActionPreference = 'SilentlyContinue'
$Version = '2026-12-09a'
$Base = 'http://localhost:8767'
$Ici = 'C:\CommandeQR'
$Moi = $env:COMPUTERNAME
$Journal = Join-Path $Ici 'data\controle-accueil.log'
$EtatFich = Join-Path $Ici 'data\controle-accueil-etat.json'
$Source = 'https://raw.githubusercontent.com/larocade-projet2027/projet-2027a/main/ordinateurs/accueil-rapport.ps1'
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
if ($sante -and $heure -ge 7 -and $heure -lt 22) {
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
  page = [bool]$sante; reparations = $reparations; elements = $elements; hotels = $hotels
}

$bureau = [Environment]::GetFolderPath('Desktop')
$candidats = @((Join-Path $bureau 'Partage hotels'), "$env:USERPROFILE\Desktop\Partage hotels", "$env:USERPROFILE\OneDrive\Desktop\Partage hotels", "$env:USERPROFILE\OneDrive\Bureau\Partage hotels")
$partage = $candidats | Where-Object { Test-Path $_ } | Select-Object -First 1
if ($partage) {
  $dossier = Join-Path $partage '_controle-accueil'
  if (-not (Test-Path $dossier)) { New-Item -ItemType Directory -Path $dossier | Out-Null }
  $fich = Join-Path $dossier ($Moi + '.json')
  $tmp = Join-Path $env:TEMP ('controle-accueil-' + $Moi + '.json')
  [IO.File]::WriteAllText($tmp, ($rapport | ConvertTo-Json -Depth 6), (New-Object Text.UTF8Encoding($false)))
  Move-Item $tmp $fich -Force
} else { Log 'Dossier Partage hotels introuvable sur le Bureau : resume non envoye.' }

# ---- 4. Mise a jour automatique (une fois par heure) ----
$derniere = $null; try { $derniere = [datetime]::Parse($etat['maj']) } catch {}
if (-not $derniere -or ($maintenant - $derniere).TotalMinutes -ge 60) {
  $etat['maj'] = $maintenant.ToString('o')
  try {
    $neuf = Join-Path $env:TEMP 'accueil-rapport-neuf.ps1'
    Invoke-WebRequest -Uri $Source -OutFile $neuf -TimeoutSec 30 -UseBasicParsing
    $ancien = $MyInvocation.MyCommand.Path
    if ((Test-Path $neuf) -and (Get-Item $neuf).Length -gt 1000 -and (Get-Content $neuf -Raw) -match 'Projet 2027 - controle de la page Accueil') {
      if ((Get-FileHash $neuf).Hash -ne (Get-FileHash $ancien).Hash) { Copy-Item $neuf $ancien -Force; Log 'Controle mis a jour depuis GitHub.' }
    }
  } catch {}
}
try { $etat | ConvertTo-Json | Set-Content -Path $EtatFich -Encoding UTF8 } catch {}
