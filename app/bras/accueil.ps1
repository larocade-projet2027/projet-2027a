# Accueil La Rocade - page d'accueil des réservations (Windows PowerShell 5.1, aucune dépendance)
# Lit l'export Excel d'Amenitiz téléchargé par Chrome, affiche arrivées / recouches / départs / nouvelles réservations
# Page : http://localhost:8767/   (uniquement sur cet ordinateur)
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.IO.Compression
Add-Type -AssemblyName System.IO.Compression.FileSystem
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$dataDir = Join-Path $root 'data'
$amzDir = Join-Path $dataDir 'amenitiz'
New-Item -ItemType Directory -Force -Path $amzDir | Out-Null
$logFile = Join-Path $dataDir 'accueil.log'
$comFile = Join-Path $dataDir 'accueil-commentaires.json'
$downloads = Join-Path $env:USERPROFILE 'Downloads'
$port = 8767
$base = 'https://hotel-la-rocade.amenitiz.io'
# Les hôtels (même compte Amenitiz)
$hotels = [ordered]@{
  rocade   = @{ nom = 'Hôtel La Rocade';   ville = 'Pamiers';         sub = 'hotel-la-rocade';   dir = 'amenitiz';          com = 'accueil-commentaires.json';          man = 'reservations-manuelles.json' }
  metairie = @{ nom = 'Hôtel La Métairie'; ville = 'Cordes-sur-Ciel'; sub = 'hotel-la-metairie'; dir = 'amenitiz-metairie'; com = 'accueil-commentaires-metairie.json'; man = 'reservations-manuelles-metairie.json' }
}
$script:caches = @{}
$script:lastHashes = @{}
$script:hk = 'rocade'
function Use-Hotel([string]$k) {
  if (-not $hotels.Contains($k)) { $k = 'rocade' }
  $h = $hotels[$k]
  $script:hk = $k
  $script:amzDir = Join-Path $dataDir $h.dir
  New-Item -ItemType Directory -Force -Path $script:amzDir | Out-Null
  $script:comFile = Join-Path $dataDir $h.com
  $script:manFile = Join-Path $dataDir $h.man
  $script:base = 'https://' + $h.sub + '.amenitiz.io'
}
# Hôtel affiché par défaut sur cet ordinateur (fichier data\hotel-defaut.txt : rocade ou metairie)
$defFile = Join-Path $dataDir 'hotel-defaut.txt'
$script:defHotel = 'rocade'
if (Test-Path $defFile) { $d = (Get-Content $defFile -Raw).Trim().ToLower(); if ($hotels.Contains($d)) { $script:defHotel = $d } }
$fr = [Globalization.CultureInfo]::GetCultureInfo('fr-FR')
$utf8 = New-Object Text.UTF8Encoding($false)

function Log($m) { try { Add-Content -Path $logFile -Value ("{0:yyyy-MM-dd HH:mm:ss} {1}" -f (Get-Date), $m) -Encoding UTF8 } catch {} }

# ---------- Chrome : télécharge l'export Excel (Chrome est déjà connecté à Amenitiz) ----------
function Find-Chrome {
  foreach ($p in @("$env:ProgramFiles\Google\Chrome\Application\chrome.exe", "${env:ProgramFiles(x86)}\Google\Chrome\Application\chrome.exe", "$env:LOCALAPPDATA\Google\Chrome\Application\chrome.exe")) {
    if ($p -and (Test-Path $p)) { return $p }
  }
  return $null
}
$script:lastAsk = [DateTime]::MinValue
function Ask-Export {
  $now = Get-Date
  # L'extension Chrome envoie déjà les réservations toutes les 30 s : ne pas ouvrir Chrome (cela dérangeait Amenitiz pendant une réservation)
  if ($script:lastExt -and ($now - $script:lastExt).TotalMinutes -lt 5) { return }
  if (($now - $script:lastAsk).TotalSeconds -lt 60) { return }
  $script:lastAsk = $now
  $from = $now.Date.AddDays(-1).ToString('dd/MM/yyyy')
  $to = $now.Date.AddDays(400).ToString('dd/MM/yyyy')
  $q = 'search%5Bsearch_term%5D=&search%5Bdate_range%5D=custom&search%5Bcustom_date_range%5D=departure_date' +
       '&search%5Bcustom_arrival_date%5D=' + [Uri]::EscapeDataString($from) +
       '&search%5Bcustom_departure_date%5D=' + [Uri]::EscapeDataString($to) +
       '&search%5Bsort_by%5D=arrival_date'
  $url = $base + '/fr/admin/reservations-export.xlsx?' + $q
  $chrome = Find-Chrome
  try {
    if ($chrome) { Start-Process -FilePath $chrome -ArgumentList @($url) -WindowStyle Minimized } else { Start-Process $url }
    Log 'Demande de l''export Amenitiz envoyée à Chrome'
  } catch { Log ('ERREUR ouverture Chrome : ' + $_.Exception.Message) }
}

# ---------- Récupère le dernier export arrivé dans Téléchargements ----------
function Collect-Downloads {
  $files = @(Get-ChildItem -Path $downloads -Filter 'reservations-export*.xlsx' -ErrorAction SilentlyContinue | Sort-Object LastWriteTime -Descending)
  if ($files.Count -eq 0) { return }
  $newest = $files[0]
  $dest = Join-Path $amzDir 'export.xlsx'
  # Déjà importé ? (même date que la copie) -> rien à faire
  if ((Test-Path $dest) -and $newest.LastWriteTime -le (Get-Item $dest).LastWriteTime) {
    return
  }
  # Fichier encore en cours de téléchargement : on attend le tour suivant
  if (((Get-Date) - $newest.LastWriteTime).TotalSeconds -lt 3) { return }
  try {
    Copy-Item $newest.FullName $dest -Force
    (Get-Item $dest).LastWriteTime = $newest.LastWriteTime
    Set-Content -Path (Join-Path $amzDir 'export-date.txt') -Value ((Get-Date).ToString('o')) -Encoding ASCII
    $script:caches[$script:hk] = $null
    Log ('Nouvel export Amenitiz importé : ' + $newest.Name)
  } catch { Log ('ERREUR import export : ' + $_.Exception.Message) }
}

# ---------- Lecture du fichier Excel (xlsx = zip + xml) ----------
function Col-Index([string]$ref) {
  $letters = ($ref -replace '[0-9]', '')
  $n = 0
  foreach ($ch in $letters.ToCharArray()) { $n = $n * 26 + ([int][char]$ch - 64) }
  return $n - 1
}
function Read-Xlsx([string]$path) {
  $zip = [IO.Compression.ZipFile]::OpenRead($path)
  try {
    $shared = @()
    $se = $zip.GetEntry('xl/sharedStrings.xml')
    if ($se) {
      $sr = New-Object IO.StreamReader($se.Open(), [Text.Encoding]::UTF8); $sx = [xml]$sr.ReadToEnd(); $sr.Close()
      foreach ($si in $sx.sst.si) { $shared += [string]$si.InnerText }
    }
    $e = $zip.GetEntry('xl/worksheets/sheet1.xml')
    $sr = New-Object IO.StreamReader($e.Open(), [Text.Encoding]::UTF8); $x = [xml]$sr.ReadToEnd(); $sr.Close()
  } finally { $zip.Dispose() }
  $rows = New-Object System.Collections.ArrayList
  foreach ($r in $x.worksheet.sheetData.row) {
    $vals = @{}
    foreach ($c in @($r.c)) {
      if ($null -eq $c) { continue }
      $i = Col-Index ([string]$c.r)
      $t = [string]$c.t
      $v = ''
      if ($t -eq 'inlineStr') { $v = [string]$c.is.InnerText }
      elseif ($t -eq 's') { $v = $shared[[int]$c.v] }
      else { $v = [string]$c.v }
      $vals[$i] = $v
    }
    [void]$rows.Add($vals)
  }
  return , $rows
}

function To-Date($v) {
  $s = [string]$v
  if (-not $s) { return $null }
  $d = 0.0
  if ([double]::TryParse($s, [Globalization.NumberStyles]::Float, [Globalization.CultureInfo]::InvariantCulture, [ref]$d)) { return [DateTime]::FromOADate($d).Date }
  $dt = [DateTime]::MinValue
  if ([DateTime]::TryParseExact($s, @('dd/MM/yyyy', 'yyyy-MM-dd', 'dd/MM/yyyy HH:mm'), $fr, [Globalization.DateTimeStyles]::None, [ref]$dt)) { return $dt.Date }
  return $null
}
function To-Num($v) {
  $s = ([string]$v).Replace(' ', '').Replace([string][char]160, '').Replace(',', '.')
  $d = 0.0
  if ([double]::TryParse($s, [Globalization.NumberStyles]::Float, [Globalization.CultureInfo]::InvariantCulture, [ref]$d)) { return $d }
  return 0.0
}
function Money([double]$v) { return ($v.ToString('#,##0.00', $fr) + ' €') }

$script:cache = $null
function Get-Reservations {
  $f = Join-Path $amzDir 'export.xlsx'
  if (-not (Test-Path $f)) { return @() }
  $stamp = (Get-Item $f).LastWriteTime
  $c = $script:caches[$script:hk]
  if ($c -and $c.stamp -eq $stamp) { return $c.list }
  $rows = Read-Xlsx $f
  # Ligne d'en-tête = celle qui contient "id" et "Check-in"
  $hi = -1
  for ($i = 0; $i -lt [Math]::Min(10, $rows.Count); $i++) { if (([string]$rows[$i][0]).Trim().ToLower() -eq 'id') { $hi = $i; break } }
  if ($hi -lt 0) { Log 'ERREUR : en-têtes introuvables dans l''export'; return @() }
  $col = @{}
  foreach ($k in $rows[$hi].Keys) { $col[([string]$rows[$hi][$k]).Trim().TrimEnd(':').Trim()] = $k }
  function G($r, $name) { if ($col.ContainsKey($name)) { return [string]$r[$col[$name]] } return '' }
  $persLues = $null
  $list = New-Object System.Collections.ArrayList
  for ($i = $hi + 1; $i -lt $rows.Count; $i++) {
    $r = $rows[$i]
    $id = (G $r 'id').Trim()
    if (-not $id) { continue }
    $ci = To-Date (G $r 'Check-in'); $co = To-Date (G $r 'Check-out'); $bk = To-Date (G $r 'Réservé')
    if (-not $ci -or -not $co) { continue }
    $nom = ((G $r 'Prénom') + ' ' + (G $r 'Nom')).Trim()
    $ent = (G $r 'Nom de l''entreprise').Trim()
    $civ = (G $r 'Civilité').Trim()
    if ($civ) { $nom = "$civ $nom" }
    $total = To-Num (G $r 'Prix total')
    $du = To-Num (G $r 'Montant dû')
    # Booking.com : le client a déjà payé la chambre à Booking (carte virtuelle à débiter par l'hôtel).
    # Tant que la carte virtuelle n'est pas débitée, Amenitiz compte la chambre en « Montant dû » : on la considère payée.
    # Reste à payer à l'hôtel = seulement la taxe de séjour et les extras ajoutés à l'hôtel.
    $chBk = To-Num (G $r 'Recettes chambres (taxes incl)')
    if (((G $r 'Source') -match '(?i)booking') -and $chBk -gt 0 -and $du -ge ($chBk - 0.01)) { $du = [Math]::Round([Math]::Max(0.0, $du - $chBk), 2) }
    # Expedia avec carte virtuelle (30/12/2026, chambre 146) : le client a déjà payé Expedia, même si la carte n'est pas encore débitée.
    # Et Expedia n'envoie pas la taxe de séjour : 0,78 € (La Métairie 1,05 €) par adulte et par nuit, à payer à l'hôtel (adultes lus par l'extension Chrome).
    $estExp = ((G $r 'Source') -match '(?i)expedia')
    if ($estExp -and ((G $r 'Commentaire de l''hôtel') -match '(?i)virtual card|carte virtuelle') -and $chBk -gt 0 -and $du -ge ($chBk - 0.01)) { $du = [Math]::Round([Math]::Max(0.0, $du - $chBk), 2) }
    $taxeS = To-Num (G $r 'Taxe de séjour'); $pers = 0
    if ($estExp -and $taxeS -le 0) {
      if ($null -eq $persLues) { $persLues = Read-Json (Join-Path $dataDir 'personnes.json') $null }
      if ($persLues) { try { $pers = [int]$persLues.$id } catch { $pers = 0 } }
      if ($pers -gt 0) {
        $taxeS = [Math]::Round($pers * [Math]::Max(1, [int]($co - $ci).TotalDays) * $(if ($script:hk -eq 'metairie') { 1.05 } else { 0.78 }), 2)
        $total = [Math]::Round($total + $taxeS, 2); $du = [Math]::Round($du + $taxeS, 2)
      }
    }
    [void]$list.Add(@{
      id = $id; ci = $ci; co = $co; bk = $bk
      nom = $nom; entreprise = $ent
      source = (G $r 'Source').Trim(); statut = (G $r 'Statut').Trim().ToLower()
      chambres = ((G $r 'Chambres réservées') -replace '\s+', ' ').Trim()
      extras = (G $r 'Extras réservés').Trim()
      total = $total; du = $du
      demande = (G $r 'Demande spéciale').Trim()
      comAmz = (G $r 'Commentaire de l''hôtel').Trim()
      chNum = (G $r 'Numéro de chambre').Trim()
      tel = (G $r 'Numéro de téléphone').Trim(); email = (G $r 'E-mail').Trim()
      taxe = $taxeS; persManque = ($estExp -and $taxeS -le 0); chTtc = (To-Num (G $r 'Recettes chambres (taxes incl)')); exTtc = (To-Num (G $r 'Extra (taxes incl)'))
      adresse = (G $r 'Adresse').Trim(); ville = (G $r 'Ville').Trim(); cp = (G $r 'Code postal').Trim(); pays = (G $r 'Pays').Trim()
    })
  }
  $script:caches[$script:hk] = @{ stamp = $stamp; list = $list }
  return $list
}

# ---------- Commentaires écrits par l'hôtel (gardés sur cet ordinateur) ----------
function Get-Comments {
  $h = @{}
  if (Test-Path $comFile) {
    try { $j = Get-Content $comFile -Raw -Encoding UTF8 | ConvertFrom-Json; foreach ($p in $j.PSObject.Properties) { $h[$p.Name] = $p.Value } } catch { Log ('ERREUR lecture commentaires : ' + $_.Exception.Message) }
  }
  return $h
}
function Save-Comment([string]$id, [string]$txt) {
  $h = Get-Comments
  $h[$id] = @{ t = $txt; d = (Get-Date).ToString('dd/MM/yyyy HH:mm'); m = [string](Get-Date).Ticks }
  if (Test-Path $comFile) { Copy-Item $comFile ($comFile + '.sauvegarde') -Force }
  [IO.File]::WriteAllText($comFile, ($h | ConvertTo-Json -Depth 4), $utf8)
}

# ---------- Commentaires pareils sur les 3 ordinateurs (24/12/2026) ----------
# Chaque ordinateur dépose ses commentaires dans « Partage hotels\_commentaires » et reprend ceux des autres : le plus récent gagne.
# Avant le 24/12/2026, seul l'ordinateur de l'hôtel lui-même fait foi (les vieux commentaires des autres ne comptent pas).
$syncDebut = [DateTime]'2026-12-24T09:30:00'
$syncMaitre = @{ rocade = 'DESKTOP-K6P91AR'; metairie = 'HOTELMETAIRIE' }
function Date-Com($v) { if ([string]$v.m -match '^\d{18}$') { return (New-Object DateTime([long]$v.m)) }; $d = [DateTime]::MinValue; [void][DateTime]::TryParseExact([string]$v.d, 'dd/MM/yyyy HH:mm', [Globalization.CultureInfo]::InvariantCulture, [Globalization.DateTimeStyles]::None, [ref]$d); return $d }
function Fusion-Commentaires($h, $autre, [bool]$autreMaitre, [bool]$moiMaitre) {
  $n = 0
  foreach ($p in $autre.PSObject.Properties) {
    $dr = Date-Com $p.Value; $tr = [string]$p.Value.t
    if (-not $autreMaitre -and $dr -lt $syncDebut) { continue }
    if ($dr -gt (Get-Date).AddMinutes(10)) { continue }   # horloge fausse sur l'autre ordinateur
    if ($h.ContainsKey($p.Name)) {
      $l = $h[$p.Name]; $tl = [string]$l.t; $dl = Date-Com $l
      if ($tr -ceq $tl) { continue }
      if (-not $moiMaitre -and $dl -lt $syncDebut) { $dl = [DateTime]::MinValue }
      if ($dr -lt $dl -or ($dr -eq $dl -and [string]::CompareOrdinal($tr, $tl) -le 0)) { continue }
    }
    $h[$p.Name] = @{ t = $tr; d = [string]$p.Value.d }; if ($p.Value.m) { $h[$p.Name].m = [string]$p.Value.m }; $n++
  }
  return $n
}
function Sync-Commentaires {
  $bureau = [Environment]::GetFolderPath('Desktop')
  $partage = @((Join-Path $bureau 'Partage hotels'), "$env:USERPROFILE\Desktop\Partage hotels", "$env:USERPROFILE\OneDrive\Desktop\Partage hotels", "$env:USERPROFILE\OneDrive\Bureau\Partage hotels") | Where-Object { Test-Path $_ } | Select-Object -First 1
  if (-not $partage) { return }
  $dos = Join-Path $partage '_commentaires'
  if (-not (Test-Path $dos)) { New-Item -ItemType Directory -Path $dos | Out-Null }
  foreach ($k in @('rocade', 'metairie')) {
    Use-Hotel $k
    $h = Get-Comments
    if ($h.Count -eq 0 -and (Test-Path $comFile) -and (Get-Item $comFile).Length -gt 20) { continue }   # fichier illisible : on ne touche à rien
    $n = 0
    foreach ($f in @(Get-ChildItem $dos -Filter ($k + '-*.json') -File -ErrorAction SilentlyContinue | Where-Object { $_.Name -notmatch 'sync-conflict' })) {
      $pc = $f.BaseName.Substring($k.Length + 1)
      if ($pc -eq $env:COMPUTERNAME) { continue }
      try { $a = Get-Content $f.FullName -Raw -Encoding UTF8 | ConvertFrom-Json } catch { continue }
      if ($a) { $n += Fusion-Commentaires $h $a ($pc -eq $syncMaitre[$k]) ($env:COMPUTERNAME -eq $syncMaitre[$k]) }
    }
    if ($n -gt 0) {
      if (Test-Path $comFile) { Copy-Item $comFile ($comFile + '.sauvegarde') -Force }
      [IO.File]::WriteAllText($comFile, ($h | ConvertTo-Json -Depth 4), $utf8)
      Log ('Commentaires ' + $k + ' : ' + $n + ' repris des autres ordinateurs')
    }
    $moi = Join-Path $dos ($k + '-' + $env:COMPUTERNAME + '.json')
    if ($h.Count -gt 0 -and (Test-Path $comFile) -and (-not (Test-Path $moi) -or (Get-FileHash $moi).Hash -ne (Get-FileHash $comFile).Hash)) { Copy-Item $comFile $moi -Force }
  }
  Use-Hotel 'rocade'
}

# ---------- Réservations manuelles (téléphone) faites sur cette page ----------
# 28/12/2026 : la liste lue est remise à plat (Windows la rend parfois « liste dans une liste ») ; chaque numéro une seule fois
function Man-Plat($x) {
  $vus = @{}; $file = New-Object System.Collections.Stack; $file.Push($x); $res = @()
  while ($file.Count -gt 0) {
    $e = $file.Pop()
    if ($null -eq $e) { continue }
    if ($e -is [array]) { for ($i = $e.Count - 1; $i -ge 0; $i--) { $file.Push($e[$i]) }; continue }
    if (-not $e.id -and $e.PSObject.Properties['value']) { $file.Push(@($e.value)); continue }
    if ($e.id -and $e.arrivee -and -not $vus.ContainsKey([string]$e.id)) { $vus[[string]$e.id] = 1; $res += $e }
  }
  return $res
}
function Load-ManRaw {
  if (-not (Test-Path $manFile)) { return @() }
  try { return @(Man-Plat (Get-Content $manFile -Raw -Encoding UTF8 | ConvertFrom-Json)) } catch { Log ('ERREUR lecture réservations manuelles : ' + $_.Exception.Message); return @() }
}
function Save-ManRaw($arr) {
  if (Test-Path $manFile) { Copy-Item $manFile ($manFile + '.sauvegarde') -Force }
  $json = ConvertTo-Json -InputObject @($arr) -Depth 4
  [IO.File]::WriteAllText($manFile, $json, $utf8)
}
# ---------- Les 3 ordinateurs reliés en direct par le Cœur (24/12/2026) ----------
# Chaque ordinateur a ses propres numéros (jamais deux fois le même) : Pamiers M0001…, étage M100001…, réception M200001…, les suivants M300001…
$manDebut = $(switch ($env:COMPUTERNAME) { 'DESKTOP-K6P91AR' { 0 } 'DESKTOP-TKO2OLM' { 100000 } 'HOTELMETAIRIE' { 200000 } default { 300000 } })
# Une seule fois : les anciennes réservations manuelles de La Métairie (M0001…) reçoivent un numéro à elles, avec leur commentaire
function Lien-Preparer {
  $pret = Join-Path $dataDir 'lien-pret.txt'
  if (Test-Path $pret) { return }
  $locaux = @()
  if ($manDebut -gt 0) {
    $bureau = [Environment]::GetFolderPath('Desktop')
    foreach ($k in @('rocade', 'metairie')) {
      Use-Hotel $k
      if (-not (Test-Path $manFile)) { continue }
      $arr = @(Man-Plat (Get-Content $manFile -Raw -Encoding UTF8 | ConvertFrom-Json))
      $coms = Get-Comments; $sent = Get-Sent; $chg = 0
      $autre = $null
      if ($env:COMPUTERNAME -ne $syncMaitre[$k]) { $fa = Join-Path $bureau ('Partage hotels\_commentaires\' + $k + '-' + $syncMaitre[$k] + '.json'); if (Test-Path $fa) { $autre = Get-Content $fa -Raw -Encoding UTF8 | ConvertFrom-Json } }
      foreach ($m in $arr) {
        $vid = [string]$m.id
        if ($vid -notmatch '^M(\d{1,5})$') { continue }
        $c = $coms[$vid]
        # commentaire venu de l'autre hôtel pour une AUTRE réservation du même numéro : pas à nous
        if ($c -and $autre -and $autre.$vid -and [string]$autre.$vid.t -ceq [string]$c.t) { $c = $null }
        # déjà concernée par une facture automatique ici : on ne change pas son numéro (risque de double facture), elle reste sur cet ordinateur
        if ($script:vfLoaded -and (([string]$m.note + ' ' + [string]$c.t) -match '(?i)factur')) { $locaux += ($k + ':' + $vid); continue }
        $nid = 'M' + ($manDebut + [int]$vid.Substring(1)).ToString()
        $m.id = $nid; $chg++
        if ($c) { $coms[$nid] = @{ t = [string]$c.t; d = [string]$c.d; m = [string](Get-Date).Ticks } }
        if ($sent.ContainsKey($k + ':' + $vid)) { $sent[$k + ':' + $nid] = $sent[$k + ':' + $vid] }
      }
      if ($chg -gt 0) {
        Copy-Item $manFile ($manFile + '.avant-lien') -Force
        if (Test-Path $comFile) { Copy-Item $comFile ($comFile + '.avant-lien') -Force; [IO.File]::WriteAllText($comFile, ($coms | ConvertTo-Json -Depth 4), $utf8) }
        Write-Json $mailSentFile $sent
        Save-ManRaw $arr
        Log ('Lien entre ordinateurs : ' + $chg + ' réservation(s) manuelle(s) renumérotée(s) pour ' + $k)
      }
    }
    Use-Hotel 'rocade'
  }
  [IO.File]::WriteAllLines((Join-Path $dataDir 'lien-locaux.txt'), [string[]]$locaux, $utf8)
  [IO.File]::WriteAllText($pret, (Get-Date).ToString('yyyy-MM-dd HH:mm'), $utf8)
}
# Reprend ce que les autres ordinateurs ont fait (déposé par lien-coeur.ps1)
function Lien-Reprendre {
  $f = Join-Path $dataDir 'lien-recu.json'
  $pris = $f + '.pris'
  if (Test-Path $f) { Move-Item $f $pris -Force }
  elseif (-not (Test-Path $pris) -or ((Get-Date) - (Get-Item $pris).LastWriteTime).TotalSeconds -lt 30) { return }   # raté la dernière fois : nouvel essai
  else { (Get-Item $pris).LastWriteTime = Get-Date }
  $o = [IO.File]::ReadAllText($pris, $utf8) | ConvertFrom-Json
  $locaux = @(); $fl = Join-Path $dataDir 'lien-locaux.txt'; if (Test-Path $fl) { $locaux = @(Get-Content $fl -Encoding UTF8) }
  foreach ($k in @('rocade', 'metairie')) {
    $x = $o.hotels.$k; if (-not $x) { continue }
    Use-Hotel $k
    $h = Get-Comments
    if (-not ($h.Count -eq 0 -and (Test-Path $comFile) -and (Get-Item $comFile).Length -gt 20) -and $x.com) {
      $n = Fusion-Commentaires $h $x.com $true ($env:COMPUTERNAME -eq $syncMaitre[$k])
      if ($n -gt 0) {
        if (Test-Path $comFile) { Copy-Item $comFile ($comFile + '.sauvegarde') -Force }
        [IO.File]::WriteAllText($comFile, ($h | ConvertTo-Json -Depth 4), $utf8)
        Log ('Lien : ' + $n + ' commentaire(s) ' + $k + ' repris des autres ordinateurs')
      }
    }
    # fichier illisible : on n'y touche pas (sinon on effacerait les réservations)
    $arr = @(); if (Test-Path $manFile) { $arr = @(Man-Plat (Get-Content $manFile -Raw -Encoding UTF8 | ConvertFrom-Json)) }
    $n = 0
    foreach ($m in @($x.man)) {
      if (-not $m -or $locaux -contains ($k + ':' + [string]$m.id)) { continue }
      $l = @($arr | Where-Object { [string]$_.id -eq [string]$m.id }) | Select-Object -First 1
      if (-not $l) { $arr += $m; $n++; continue }
      if ([string]$l.creeLe -ne [string]$m.creeLe -or [string]$l.arrivee -ne [string]$m.arrivee) { continue }
      if ($m.annulee -and -not $l.annulee) { $l.annulee = $true; $n++ }
      if ([double]$m.regle -gt [double]$l.regle) { $l.regle = [double]$m.regle; $n++ }
    }
    if ($n -gt 0) { Save-ManRaw $arr; Log ('Lien : ' + $n + ' changement(s) de réservations manuelles ' + $k + ' repris des autres ordinateurs') }
  }
  Remove-Item $pris -Force -ErrorAction SilentlyContinue
  Use-Hotel 'rocade'
}
function Get-Manuelles {
  $list = New-Object System.Collections.ArrayList
  foreach ($m in (Load-ManRaw)) {
    if ($m.annulee) { continue }
    $ci = [DateTime]::ParseExact([string]$m.arrivee, 'yyyy-MM-dd', $null)
    $co = [DateTime]::ParseExact([string]$m.depart, 'yyyy-MM-dd', $null)
    $bk = [DateTime]::ParseExact(([string]$m.creeLe).Substring(0, 10), 'yyyy-MM-dd', $null)
    $total = [double]$m.total; $regle = [double]$m.regle
    [void]$list.Add(@{
      id = [string]$m.id; ci = $ci; co = $co; bk = $bk
      nom = ((([string]$m.prenom) + ' ' + ([string]$m.nom)).Trim()); entreprise = [string]$m.entreprise
      source = 'Réservation manuelle'; statut = 'manuelle'
      chambres = [string]$m.chambre; personnes = [string]$m.personnes
      total = $total; du = [Math]::Max(0.0, $total - $regle)
      demande = ''; comAmz = [string]$m.note; tel = [string]$m.tel; email = [string]$m.email; manuelle = $true
    })
  }
  return , $list
}
function Clean([string]$s, [int]$max) { $s = ([string]$s).Trim(); if ($s.Length -gt $max) { $s = $s.Substring(0, $max) }; return $s }
function Add-Manuelle($o) {
  $ci = [DateTime]::ParseExact([string]$o.arrivee, 'yyyy-MM-dd', $null)
  $co = [DateTime]::ParseExact([string]$o.depart, 'yyyy-MM-dd', $null)
  if ($co -le $ci) { throw 'Le départ doit être après l''arrivée' }
  if (-not (Clean $o.nom 80) -and -not (Clean $o.prenom 80)) { throw 'Nom manquant' }
  $arr = @(Load-ManRaw)
  $n = $manDebut
  foreach ($m in $arr) { $k = 0; if ([int]::TryParse(([string]$m.id).TrimStart('M'), [ref]$k) -and $k -gt $n -and $k -lt ($manDebut + 100000)) { $n = $k } }
  $id = 'M' + ($n + 1).ToString('0000')
  $total = To-Num $o.total; $regle = To-Num $o.regle
  $new = [ordered]@{
    id = $id; nom = (Clean $o.nom 80); prenom = (Clean $o.prenom 80); entreprise = (Clean $o.entreprise 80)
    tel = (Clean $o.tel 40); email = (Clean $o.email 120); personnes = (Clean $o.personnes 40)
    chambre = (Clean $o.chambre 120); arrivee = $ci.ToString('yyyy-MM-dd'); depart = $co.ToString('yyyy-MM-dd')
    total = $total; regle = $regle; note = (Clean $o.note 1000)
    creeLe = (Get-Date).ToString('yyyy-MM-dd HH:mm'); annulee = $false
  }
  $arr += [pscustomobject]$new
  Save-ManRaw $arr
  Log ('Réservation manuelle ' + $id + ' : ' + $new.prenom + ' ' + $new.nom + ' du ' + $new.arrivee + ' au ' + $new.depart)
  return $id
}
function Update-Manuelle([string]$id, [scriptblock]$change) {
  $arr = @(Load-ManRaw); $found = $false
  foreach ($m in $arr) { if ([string]$m.id -eq $id) { & $change $m; $found = $true } }
  if (-not $found) { throw 'réservation introuvable' }
  Save-ManRaw $arr
}

# ---------- E-mail automatique quand un commentaire contient « facture » ----------
$mailCfgFile = Join-Path $dataDir 'email.json'
$mailQueueFile = Join-Path $dataDir 'factures-a-envoyer.json'
$mailSentFile = Join-Path $dataDir 'factures-envoyees.json'
function Read-Json($f, $default) { if (Test-Path $f) { try { return (Get-Content $f -Raw -Encoding UTF8 | ConvertFrom-Json) } catch {} }; return $default }
function Write-Json($f, $o) { [IO.File]::WriteAllText($f, (ConvertTo-Json -InputObject $o -Depth 6), $utf8) }
function Get-MailCfg { return (Read-Json $mailCfgFile $null) }
function Get-Sent {
  $h = @{}
  $j = Read-Json $mailSentFile $null
  if ($j) { foreach ($p in $j.PSObject.Properties) { $h[$p.Name] = [string]$p.Value } }
  return $h
}
function Find-Resa([string]$id) {
  foreach ($r in @(@(Get-Reservations) | ForEach-Object { $_ }) + @(@(Get-Manuelles) | ForEach-Object { $_ })) {
    if ($r -is [hashtable] -and $r.id -eq $id) { return $r }
  }
  return $null
}
function Mail-Body($r, [string]$comment, [string]$hotelNom) {
  $e = { param($s) [Net.WebUtility]::HtmlEncode([string]$s) }
  $n = [int]($r.co - $r.ci).TotalDays
  $rows = @(
    @('Hôtel', $hotelNom), @('Client', $r.nom), @('Entreprise', $r.entreprise), @('Téléphone', $r.tel), @('E-mail', $r.email),
    @('Arrivée', $r.ci.ToString('dddd dd/MM/yyyy', $fr)), @('Départ', $r.co.ToString('dddd dd/MM/yyyy', $fr)), @('Nuits', $n),
    @('Chambre(s)', $r.chambres), @('Réservé par', $r.source), @('Réservé le', $(if ($r.bk) { $r.bk.ToString('dd/MM/yyyy') } else { '' })),
    @('Prix total', (Money $r.total)), @('Déjà payé', (Money ([Math]::Max(0.0, $r.total - $r.du)))), @('Reste à payer', (Money ([Math]::Max(0.0, $r.du)))),
    @('Demande du client', $r.demande), @('Commentaire', $comment), @('Réf. Amenitiz', $r.id)
  )
  $script:mailFields = [ordered]@{}
  foreach ($x in $rows) { if ([string]$x[1]) { $script:mailFields[[string]$x[0]] = [string]$x[1] } }
  $h = '<div style="font-family:Segoe UI,Arial,sans-serif;font-size:15px"><h2 style="color:#B42318;margin:0 0 10px">À FACTURER</h2><table cellpadding="6" style="border-collapse:collapse">'
  foreach ($x in $rows) { if ([string]$x[1]) { $h += '<tr><td style="border:1px solid #ccc;background:#f4f4f4;font-weight:bold">' + (& $e $x[0]) + '</td><td style="border:1px solid #ccc">' + ((& $e $x[1]) -replace "`n", '<br>') + '</td></tr>' } }
  $h += '</table><p style="color:#666;font-size:12px">Envoyé automatiquement par la page Accueil La Rocade le ' + (Get-Date).ToString('dd/MM/yyyy HH:mm') + '</p></div>'
  return $h
}
function Send-Mail([string]$subject, [string]$html, $fields = $null) {
  $c = Get-MailCfg
  [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
  # 1er chemin (le plus fiable) : la même boîte que les factures 115 (GMX, réglée sur la page /envoi-gmail)
  $errG = ''
  $g = Read-Json (Join-Path $dataDir 'envoi-gmail.json') $null
  if ($g -and $g.motdepasse -and $g.expediteur) {
    try {
      $dest = @(([string]$(if ($c -and $c.destinataire) { $c.destinataire } else { 'comptabilite.larocade@gmail.com' })) -split '[;,\s]+' | Where-Object { $_ })
      $sec = ConvertTo-SecureString ([string]$g.motdepasse)
      $msg = New-Object Net.Mail.MailMessage
      $msg.From = New-Object Net.Mail.MailAddress([string]$g.expediteur, 'Accueil La Rocade')
      foreach ($a in $dest) { $msg.To.Add($a) }
      $msg.ReplyToList.Add('comptabilite.larocade@gmail.com')
      $msg.Subject = $subject; $msg.Body = $html; $msg.IsBodyHtml = $true
      $msg.SubjectEncoding = [Text.Encoding]::UTF8; $msg.BodyEncoding = [Text.Encoding]::UTF8
      $srv = [string]$g.serveur; if (-not $srv) { $srv = 'mail.gmx.net' }
      $smtp = New-Object Net.Mail.SmtpClient($srv, 587)
      $smtp.EnableSsl = $true; $smtp.Timeout = 60000
      $smtp.Credentials = New-Object Net.NetworkCredential([string]$g.expediteur, $sec)
      try { $smtp.Send($msg) } finally { $msg.Dispose(); $smtp.Dispose() }
      return
    } catch { $errG = $_.Exception.Message; Log ('E-mail « à facturer » : boîte GMX en erreur, essai par l''ancien chemin : ' + $errG) }
  }
  # 2e chemin (secours) : l'ancien système
  if ($c -and [string]$c.mode -eq 'formsubmit') {
    # Envoi sans mot de passe par le service gratuit FormSubmit (l'adresse qui reçoit doit l'activer une fois)
    if (-not $c.destinataire) { throw 'Adresse qui reçoit pas encore réglée' }
    if (-not $fields) { $fields = [ordered]@{ Message = ($html -replace '<[^>]+>', ' ') } }
    $body = [ordered]@{ _subject = $subject; _template = 'table'; _captcha = 'false' }
    foreach ($k in $fields.Keys) { $body[$k] = [string]$fields[$k] }
    $dest = @([string]$c.destinataire -split '[;,\s]+' | Where-Object { $_ })
    $to = [Uri]::EscapeDataString($dest[0])
    $hdr = @{ Accept = 'application/json'; Referer = 'http://localhost:8767/'; Origin = 'http://localhost:8767' }
    $json = ConvertTo-Json -InputObject $body -Compress
    $r = Invoke-RestMethod -Uri ('https://formsubmit.co/ajax/' + $to) -Method Post -Headers $hdr -ContentType 'application/json; charset=utf-8' -Body ([Text.Encoding]::UTF8.GetBytes($json)) -TimeoutSec 30
    if ([string]$r.success -ne 'true' -and $r.success -ne $true) { throw ('FormSubmit : ' + [string]$r.message) }
    return
  }
  if (-not $c -or -not $c.destinataire -or -not $c.expediteur -or -not $c.motdepasse) { throw 'E-mail pas encore réglé' }
  $sec = ConvertTo-SecureString ([string]$c.motdepasse)
  $msg = New-Object Net.Mail.MailMessage
  $msg.From = New-Object Net.Mail.MailAddress([string]$c.expediteur, 'Accueil La Rocade')
  foreach ($a in ([string]$c.destinataire -split '[;,\s]+' | Where-Object { $_ })) { $msg.To.Add($a) }
  $msg.Subject = $subject; $msg.Body = $html; $msg.IsBodyHtml = $true
  $msg.SubjectEncoding = [Text.Encoding]::UTF8; $msg.BodyEncoding = [Text.Encoding]::UTF8
  $smtp = New-Object Net.Mail.SmtpClient([string]$c.serveur, [int]$c.port)
  $smtp.EnableSsl = $true; $smtp.Timeout = 20000
  $smtp.Credentials = New-Object Net.NetworkCredential([string]$c.expediteur, $sec)
  try { $smtp.Send($msg) } finally { $msg.Dispose(); $smtp.Dispose() }
}
# ---------- Envoi automatique d'e-mails AVEC PIÈCE JOINTE depuis Gmail (factures 115 / Département) ----------
# Une tâche dépose un fichier data\envois\<nom>.envoi (JSON : a, cc, objet, texte, pieces) ; il est envoyé par Gmail (smtp.gmail.com)
# avec le code d'application Google enregistré une fois par Ivo sur la page /envoi-gmail. Résultat : <nom>.resultat.txt
$envoiCfgFile = Join-Path $dataDir 'envoi-gmail.json'
$envoiDir = Join-Path $dataDir 'envois'
function New-GmailMessage($c, $j) {
  $msg = New-Object Net.Mail.MailMessage
  $msg.From = New-Object Net.Mail.MailAddress([string]$c.expediteur, 'Hôtel Rocade')
  foreach ($a in @($j.a)) { if ([string]$a) { $msg.To.Add([string]$a) } }
  foreach ($a in @($j.cc)) { if ([string]$a) { $msg.CC.Add([string]$a) } }
  $msg.Subject = [string]$j.objet; $msg.Body = [string]$j.texte; $msg.IsBodyHtml = $false
  $msg.SubjectEncoding = [Text.Encoding]::UTF8; $msg.BodyEncoding = [Text.Encoding]::UTF8
  if ([string]$c.expediteur -ne 'comptabilite.larocade@gmail.com') {
    # Envoi depuis une autre boîte (GMX…) : les réponses et une copie arrivent quand même dans comptabilite.larocade@gmail.com
    $msg.ReplyToList.Add('comptabilite.larocade@gmail.com')
    if (@($j.a).Count -gt 0) { $msg.Bcc.Add('comptabilite.larocade@gmail.com') }
  }
  foreach ($p in @($j.pieces)) {
    if (-not [string]$p) { continue }
    $full = [IO.Path]::GetFullPath([string]$p)
    if (-not $full.StartsWith($dataDir, [StringComparison]::OrdinalIgnoreCase)) { throw ('Pièce jointe refusée (hors du dossier data) : ' + $full) }
    if (-not (Test-Path $full)) { throw ('Pièce jointe introuvable : ' + $full) }
    $att = New-Object Net.Mail.Attachment($full)
    $att.NameEncoding = [Text.Encoding]::UTF8
    $msg.Attachments.Add($att)
  }
  return $msg
}
function Get-SmtpServer([string]$adr) {
  $d = ($adr -split '@')[-1].ToLower()
  if ($d -match '^gmx\.') { return 'mail.gmx.net' }
  if ($d -match '^(web\.de)$') { return 'smtp.web.de' }
  if ($d -match '^(outlook|hotmail|live)\.') { return 'smtp-mail.outlook.com' }
  if ($d -match '^(orange|wanadoo)\.fr$') { return 'smtp.orange.fr' }
  if ($d -match '^(laposte\.net)$') { return 'smtp.laposte.net' }
  return 'smtp.gmail.com'
}
function Send-Gmail($j) {
  $c = Read-Json $envoiCfgFile $null
  if (-not $c -or -not $c.motdepasse -or -not $c.expediteur) { throw 'Code Gmail pas encore enregistré (page http://localhost:8767/envoi-gmail)' }
  [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
  $sec = ConvertTo-SecureString ([string]$c.motdepasse)
  $msg = New-GmailMessage $c $j
  if ($msg.To.Count -eq 0) { $msg.Dispose(); throw 'Aucun destinataire' }
  $srv = [string]$c.serveur; if (-not $srv) { $srv = Get-SmtpServer ([string]$c.expediteur) }
  $smtp = New-Object Net.Mail.SmtpClient($srv, 587)
  $smtp.EnableSsl = $true; $smtp.Timeout = 60000
  $smtp.Credentials = New-Object Net.NetworkCredential([string]$c.expediteur, $sec)
  try { $smtp.Send($msg) } finally { $msg.Dispose(); $smtp.Dispose() }
}
$script:envoiAttenteLog = $false
function Check-Envois {
  if (-not (Test-Path $envoiDir)) { return }
  $jobs = @(Get-ChildItem -Path $envoiDir -Filter '*.envoi' -File -ErrorAction SilentlyContinue)
  if ($jobs.Count -eq 0) { return }
  $c = Read-Json $envoiCfgFile $null
  if (-not $c -or -not $c.motdepasse) {
    if (-not $script:envoiAttenteLog) { Log 'Envoi Gmail en attente : code Gmail pas encore enregistré (page /envoi-gmail)'; $script:envoiAttenteLog = $true }
    foreach ($f in $jobs) { [IO.File]::WriteAllText(($f.FullName -replace '\.envoi$', '.resultat.txt'), ('EN ATTENTE ' + (Get-Date).ToString('dd/MM/yyyy HH:mm') + ' : code Gmail pas encore enregistré'), $utf8) }
    return
  }
  $okDir = Join-Path $envoiDir 'envoyes'
  if (-not (Test-Path $okDir)) { New-Item -ItemType Directory -Path $okDir | Out-Null }
  foreach ($f in $jobs) {
    $res = $f.FullName -replace '\.envoi$', '.resultat.txt'
    try {
      $j = Get-Content $f.FullName -Raw -Encoding UTF8 | ConvertFrom-Json
      Send-Gmail $j
      $stamp = (Get-Date).ToString('yyyy-MM-dd_HHmmss')
      Move-Item -Path $f.FullName -Destination (Join-Path $okDir ($stamp + '_' + $f.Name)) -Force
      [IO.File]::WriteAllText($res, ('ENVOYE ' + (Get-Date).ToString('dd/MM/yyyy HH:mm:ss') + ' : ' + [string]$j.objet), $utf8)
      Log ('E-mail envoyé par Gmail : ' + [string]$j.objet + ' -> ' + ((@($j.a) + @($j.cc)) -join ', '))
    } catch {
      $m = $_.Exception.Message; if ($_.Exception.InnerException) { $m += ' / ' + $_.Exception.InnerException.Message }
      Rename-Item -Path $f.FullName -NewName ($f.Name -replace '\.envoi$', '.erreur') -Force -ErrorAction SilentlyContinue
      [IO.File]::WriteAllText($res, ('ERREUR ' + (Get-Date).ToString('dd/MM/yyyy HH:mm:ss') + ' : ' + $m), $utf8)
      Log ('ERREUR envoi Gmail (' + $f.Name + ') : ' + $m)
    }
  }
}
# Met une réservation « à facturer » dans la file (une seule fois par réservation)
function Queue-Facture([string]$hk, [string]$id, [string]$comment) {
  $key = $hk + ':' + $id
  $sent = Get-Sent
  if ($sent.ContainsKey($key)) { return }
  $q = @(Read-Json $mailQueueFile @())
  if (@($q | Where-Object { $_.key -eq $key }).Count -gt 0) { return }
  $q += [pscustomobject]@{ key = $key; hk = $hk; id = $id; comment = $comment; quand = (Get-Date).ToString('o') }
  Write-Json $mailQueueFile @($q)
  Log ('À facturer : ' + $key + ' mis dans la file d''envoi')
}
$script:lastMailTry = [DateTime]::MinValue
function Process-Factures([bool]$force = $false) {
  if (-not (Test-Path $mailQueueFile)) { return }
  if (-not $force -and ((Get-Date) - $script:lastMailTry).TotalMinutes -lt 5) { return }
  $script:lastMailTry = Get-Date
  $q = @(Read-Json $mailQueueFile @())
  if ($q.Count -eq 0) { return }
  if (-not (Get-MailCfg)) { return }
  $keep = @(); $sent = Get-Sent; $prev = $script:hk
  foreach ($it in $q) {
    try {
      Use-Hotel ([string]$it.hk)
      $r = Find-Resa ([string]$it.id)
      if (-not $r) { throw 'réservation introuvable' }
      $hn = $hotels[[string]$it.hk].nom
      $subject = 'À FACTURER - ' + $hn + ' - ' + $r.nom + ' (' + $r.ci.ToString('dd/MM') + ' au ' + $r.co.ToString('dd/MM/yyyy') + ')'
      $bodyHtml = Mail-Body $r ([string]$it.comment) $hn
      Send-Mail $subject $bodyHtml $script:mailFields
      $sent[[string]$it.key] = (Get-Date).ToString('dd/MM/yyyy HH:mm')
      Log ('E-mail « à facturer » envoyé : ' + $it.key + ' (' + $r.nom + ')')
    } catch { Log ('E-mail « à facturer » non envoyé (' + $it.key + ') : ' + $_.Exception.Message); $keep += $it }
  }
  Use-Hotel $prev
  Write-Json $mailSentFile $sent
  Write-Json $mailQueueFile @($keep)
}

function Build-Json {
  $today = (Get-Date).Date
  $amz = Get-Reservations
  $man = Get-Manuelles
  $list = @(@($amz) | ForEach-Object { $_ }) + @(@($man) | ForEach-Object { $_ })
  $coms = Get-Comments
  $sentF = Get-Sent
  $queueF = @(Read-Json $mailQueueFile @() | ForEach-Object { [string]$_.key })
  $types = @($amz | ForEach-Object { ($_.chambres -replace '^\d+\s*x\s*', '').Trim() } | Where-Object { $_ -and $_ -notmatch ',' } | Sort-Object -Unique)
  $out = @{ arrivees = @(); recouches = @(); departs = @(); nouvelles = @() }
  foreach ($r in $list) {
    if ($null -eq $r -or -not ($r -is [hashtable]) -or -not $r.id) { continue }
    if ($r.statut -eq 'cancelled' -or $r.statut -eq 'annulée' -or $r.statut -eq 'annule') { continue }
    $n = [int]($r.co - $r.ci).TotalDays
    $nuits = if ($n -le 1) { "$n nuit" } else { "$n nuits" }
    $paye = ($r.du -le 0.009)
    $com = ''; $comDate = ''; $saved = $false
    if ($coms.ContainsKey($r.id)) { $com = [string]$coms[$r.id].t; $comDate = [string]$coms[$r.id].d; $saved = $true } else { $com = $r.comAmz }
    $o = [ordered]@{
      id = $r.id; nom = $r.nom; entreprise = $r.entreprise; chambres = $r.chambres
      arrivee = $r.ci.ToString('dd/MM/yyyy'); depart = $r.co.ToString('dd/MM/yyyy'); nuits = $nuits
      reserveLe = $(if ($r.bk) { $r.bk.ToString('dd/MM/yyyy') } else { '' })
      source = $r.source; statut = $r.statut
      total = (Money $r.total); du = (Money ([Math]::Max(0.0, $r.du))); regle = (Money ([Math]::Max(0.0, $r.total - $r.du))); paye = $paye
      demande = $r.demande; comAmz = $r.comAmz
      commentaire = $com; commentaireDate = $comDate; commentaireEnregistre = $saved
      tel = $r.tel; email = $r.email
      manuelle = [bool]$r.manuelle; personnes = [string]$r.personnes
      factureEnvoyee = $(if ($sentF.ContainsKey($script:hk + ':' + $r.id)) { $sentF[$script:hk + ':' + $r.id] } else { '' })
      factureEnAttente = ($queueF -contains ($script:hk + ':' + $r.id))
      lienAmz = $(if ($r.manuelle) { '' } else { $base + '/fr/admin/reservations?search%5Bsearch_term%5D=' + $r.id })
    }
    if ($r.ci -eq $today) { $out.arrivees += $o }
    elseif ($r.ci -lt $today -and $r.co -gt $today) {
      $o.nuits = $nuits + ' · ' + ([int]($today - $r.ci).TotalDays + 1) + 'e nuit'
      $out.recouches += $o
    }
    if ($r.co -eq $today) { $out.departs += $o }
    if ($r.bk -and $r.bk -eq $today) { $out.nouvelles += $o }
  }
  $ed = Join-Path $amzDir 'export-date.txt'
  $maj = ''
  if (Test-Path $ed) { try { $maj = ([DateTime]::Parse((Get-Content $ed -Raw).Trim())).ToString('dd/MM/yyyy à HH:mm') } catch {} }
  $res = [ordered]@{
    hotel = $script:hk; hotelNom = $hotels[$script:hk].nom; hotelVille = $hotels[$script:hk].ville; amenitiz = $script:base
    autres = @($hotels.Keys | Where-Object { $_ -ne $script:hk } | ForEach-Object { @{ cle = $_; nom = $hotels[$_].nom } })
    aujourdhui = $today.ToString('dddd d MMMM yyyy', $fr)
    miseAJour = $maj
    exportMinutes = $(if (Test-Path $ed) { try { [int]((Get-Date) - [DateTime]::Parse((Get-Content $ed -Raw).Trim())).TotalMinutes } catch { -1 } } else { -1 })
    vide = (@($amz).Count -eq 0)
    types = @($types)
    arrivees = @($out.arrivees); recouches = @($out.recouches); departs = @($out.departs); nouvelles = @($out.nouvelles)
  }
  return ($res | ConvertTo-Json -Depth 5 -Compress)
}

# ---------- Serveur web (local uniquement) ----------

# ---------- Impression des recouches (chambres à faire) chaque matin à 8 h ----------
Add-Type -AssemblyName System.Drawing
$recPrintedFile = Join-Path $dataDir 'recouches-imprime.txt'
$recNowFile = Join-Path $dataDir 'imprimer-recouches-maintenant.txt'
function Norm-Txt([string]$t) { return ((([string]$t).Normalize([Text.NormalizationForm]::FormD) -replace '\p{Mn}', '')).ToLower() }
function Est-115([string]$t) { return ((Norm-Txt $t) -match '(?<![\d.,])115(?!\d|[.,]\d)') }
function Est-CD([string]$t) { return ((Norm-Txt $t) -match 'cons[ei]\w*\s*d|depart?e?m[ae]nt|\bcd\b') }
# Pas de ménage : 115 ou Conseil Départemental dans le NOM ou le COMMENTAIRE (ou l'ancienne règle « facture Sandra … »)
function Sans-Menage([string]$t) {
  $n = Norm-Txt $t
  return ((Est-115 $t) -or (Est-CD $t) -or ($n -match 'factur' -and $n -match 'sandra' -and ($n -match '115' -or $n -match 'cons[ei]|depar|\bcd\b')))
}
function Txt-Social($r) { return (@([string]$r.nom, [string]$r.entreprise, [string]$r.commentaire, [string]$r.comAmz) | Where-Object { $_ }) -join ' ' }
function Find-Brother {
  foreach ($p in [System.Drawing.Printing.PrinterSettings]::InstalledPrinters) {
    $n = ($p -replace '[^A-Za-z0-9]', '').ToLower()
    if ($n.Contains('mfcl2730dw') -and $n -notmatch 'fax|phone|tele') { return $p }
  }
  return $null
}
# Numéros de chambre écrits dans le commentaire (ex. « 149 … + 146 »), sans l'ancienne chambre (« ancien 144 »)
# Liste des vraies chambres de La Rocade (une par ligne) : data\chambres-rocade.txt
function Room-List {
  $f = Join-Path $dataDir 'chambres-rocade.txt'
  if (-not (Test-Path $f)) { return @() }
  return @(Get-Content $f -Encoding UTF8 | ForEach-Object { ([string]$_).Trim() } | Where-Object { $_ -match '^\d{3}\b' } | ForEach-Object { $_.Substring(0, 3) } | Select-Object -Unique)
}
function Room-Types {
  $t = @{}
  $f = Join-Path $dataDir 'chambres-rocade.txt'
  if (Test-Path $f) { foreach ($l in (Get-Content $f -Encoding UTF8)) { $l = ([string]$l).Trim(); if ($l -match '^(\d{3})\s*[;:-]?\s*(.*)$') { $t[$matches[1]] = $matches[2].Trim() } } }
  return $t
}
function Room-Numbers($r) {
  $c = [string]$r.commentaire
  $c = [regex]::Replace($c, '(?i)an[cs]ien+\s*(n\s*°?\s*)?\d{3}', '')
  $ns = @([regex]::Matches($c, '(?<!\d)\d{3}(?!\d)') | ForEach-Object { $_.Value } | Select-Object -Unique)
  # « 115 » (le SIAO) n'est pas une chambre ; si la liste des chambres existe, on ne garde que les vraies chambres
  $lst = @(Room-List)
  if ($lst.Count -gt 0) { $ns = @($ns | Where-Object { $lst -contains $_ }) } else { $ns = @($ns | Where-Object { $_ -ne '115' }) }
  if ($ns.Count -eq 0) { $n = ([string]$r.nom).Trim(); if (-not $n -or $n -eq '—') { $n = [string]$r.entreprise }; return @('? (' + $n + ')') }
  return $ns
}
function Room-Key([string]$c) { if ($c -match '\d{3}') { return [int]$matches[0] } else { return 9999 } }
function Print-Recouches([string]$why) {
  Use-Hotel 'rocade'
  $d = Build-Json | ConvertFrom-Json
  $allR = @($d.recouches); $allD = @($d.departs)
  $rec = @($allR | Where-Object { -not (Sans-Menage (Txt-Social $_)) } | Sort-Object { Room-Key ([string]$_.commentaire) })
  # Départs : TOUS (aussi 115 / Conseil Départemental) - la chambre est libérée, il faut la faire
  $dep = @($allD | Sort-Object { Room-Key ([string]$_.commentaire) })
  $jR = $allR.Count - $rec.Count; $jD = 0
  $lines = New-Object System.Collections.ArrayList
  [void]$lines.Add(@{ t = 'CHAMBRES A FAIRE - RECOUCHES ET DEPARTS'; s = 'titre' })
  [void]$lines.Add(@{ t = ('Hôtel La Rocade - ' + (Get-Date).ToString('dddd d MMMM yyyy', $fr) + ' - imprimé à ' + (Get-Date).ToString('HH:mm')); s = 'petit' })
  [void]$lines.Add(@{ t = ([string]$rec.Count + ' recouche(s) + ' + $dep.Count + ' départ(s) = ' + ($rec.Count + $dep.Count) + ' chambre(s) à faire'); s = 'gras' })
  # Chambres occupées par le 115 / Conseil Départemental (sans les bungalows) : listées en bas, sans recouche
  # Bungalows (161 à 167) : jamais dans cette liste
  $bungalows = @('161','162','163','164','165','166','167')
  $occL = New-Object System.Collections.ArrayList
  foreach ($r in @($allR | Where-Object { (Sans-Menage (Txt-Social $_)) -and -not (([string]$_.commentaire + ' ' + [string]$_.chambres) -match '(?i)bungal') } | Sort-Object { Room-Key ([string]$_.commentaire) })) {
    $nc = ([string]$r.commentaire).Normalize([Text.NormalizationForm]::FormD) -replace '\p{Mn}', ''
    $qui = if (Est-115 (Txt-Social $r)) { '115' } else { 'Conseil Départemental' }
    foreach ($ch in (Room-Numbers $r)) { if ($bungalows -notcontains [string]$ch) { [void]$occL.Add(('Chambre ' + $ch + '   -   ' + $qui + '   -   ne pas faire')) } }
  }
  $occ = @($occL)
  if ($occ.Count -gt 0) { [void]$lines.Add(@{ t = ('+ ' + $occ.Count + ' chambre(s) 115 / Conseil Départemental occupée(s) : NE PAS FAIRE LA RECOUCHE (liste en bas)'); s = 'petit' }) }
  foreach ($part in @(@{ titre = '1. RECOUCHES'; l = $rec; vide = 'Aucune recouche à faire.'; mot = 'Recouche' }, @{ titre = '2. DEPARTS'; l = $dep; vide = 'Aucun départ à faire.'; mot = 'Départ' })) {
    [void]$lines.Add(@{ t = ''; s = 'sep' })
    [void]$lines.Add(@{ t = ($part.titre + ' (' + @($part.l).Count + ')'); s = 'titre' })
    if (@($part.l).Count -eq 0) { [void]$lines.Add(@{ t = $part.vide; s = 'normal' }) }
    foreach ($r in @($part.l)) {
      foreach ($ch in (Room-Numbers $r)) { [void]$lines.Add(@{ t = ('Chambre ' + $ch + '   -   ' + $part.mot); s = 'gros' }) }
    }
  }
  if ($occ.Count -gt 0) {
    [void]$lines.Add(@{ t = ''; s = 'sep' })
    [void]$lines.Add(@{ t = ('3. CHAMBRES 115 / CONSEIL DEPARTEMENTAL (' + $occ.Count + ')'); s = 'titre' })
    [void]$lines.Add(@{ t = 'Chambres occupées - NE PAS FAIRE LA RECOUCHE'; s = 'gras' })
    foreach ($ligne in $occ) { [void]$lines.Add(@{ t = $ligne; s = 'normal' }) }
  }
  # 4. Chambres libres ce soir (pour louer tout de suite) : toutes les chambres - recouches (occupées) - arrivées du jour
  $lst = @(Room-List)
  [void]$lines.Add(@{ t = ''; s = 'sep' })
  [void]$lines.Add(@{ t = '4. CHAMBRES LIBRES CE SOIR (à louer)'; s = 'titre' })
  if ($lst.Count -eq 0) { [void]$lines.Add(@{ t = 'Liste des chambres de l''hôtel pas encore enregistrée.'; s = 'normal' }) }
  else {
    $prise = @{}
    foreach ($r in @($allR) + @($d.arrivees)) { foreach ($ch in (Room-Numbers $r)) { $prise[[string]$ch] = $true } }
    $depCh = @{}
    foreach ($r in @($dep)) { foreach ($ch in (Room-Numbers $r)) { $depCh[[string]$ch] = $true } }
    $libres = @($lst | Where-Object { -not $prise.ContainsKey($_) } | Sort-Object { [int]$_ })
    [void]$lines.Add(@{ t = ([string]$libres.Count + ' chambre(s) libre(s) - (D) = départ du jour, libre après le ménage'); s = 'gras' })
    $types = Room-Types
    foreach ($ch in $libres) {
      $lbl = 'Chambre ' + $ch
      if ($types.ContainsKey($ch) -and $types[$ch]) { $lbl += '   -   ' + $types[$ch] }
      if ($depCh.ContainsKey($ch)) { $lbl += '   (D) départ : libre après le ménage' }
      [void]$lines.Add(@{ t = $lbl; s = 'normal' })
    }
  }
  $list = @($rec) + @($dep); $nbJaune = $jR + $jD
  $doc = New-Object System.Drawing.Printing.PrintDocument
  $pn = Find-Brother
  if ($pn) { $doc.PrinterSettings.PrinterName = $pn }
  if (-not $doc.PrinterSettings.IsValid) { throw 'Imprimante Brother introuvable' }
  $doc.DocumentName = 'Recouches ' + (Get-Date).ToString('dd-MM-yyyy')
  # Jamais de recto verso : chaque page sur sa propre feuille
  try { $doc.PrinterSettings.Duplex = [System.Drawing.Printing.Duplex]::Simplex } catch {}
  try { $doc.DefaultPageSettings.PrinterSettings.Duplex = [System.Drawing.Printing.Duplex]::Simplex } catch {}
  $script:rl = $lines; $script:ri = 0
  $script:rf = @{
    titre = (New-Object System.Drawing.Font('Arial', 18, [System.Drawing.FontStyle]::Bold))
    gras = (New-Object System.Drawing.Font('Arial', 13, [System.Drawing.FontStyle]::Bold))
    gros = (New-Object System.Drawing.Font('Arial', 16, [System.Drawing.FontStyle]::Bold))
    normal = (New-Object System.Drawing.Font('Arial', 11))
    petit = (New-Object System.Drawing.Font('Arial', 10))
    sep = (New-Object System.Drawing.Font('Arial', 6))
  }
  $doc.add_PrintPage({
    param($sender, $e)
    $w = $e.MarginBounds.Width; $y = $e.MarginBounds.Top
    while ($script:ri -lt $script:rl.Count) {
      $l = $script:rl[$script:ri]; $f = $script:rf[$l.s]; $txt = $l.t; if (-not $txt) { $txt = ' ' }
      $sz = $e.Graphics.MeasureString($txt, $f, $w)
      if (($y + $sz.Height) -gt $e.MarginBounds.Bottom -and $y -gt $e.MarginBounds.Top) { $e.HasMorePages = $true; return }
      if ($l.s -eq 'sep') { $e.Graphics.DrawLine([System.Drawing.Pens]::Gray, $e.MarginBounds.Left, ($y + $sz.Height / 2), $e.MarginBounds.Right, ($y + $sz.Height / 2)) }
      else { $e.Graphics.DrawString($txt, $f, [System.Drawing.Brushes]::Black, (New-Object System.Drawing.RectangleF($e.MarginBounds.Left, $y, $w, $sz.Height))) }
      $y += $sz.Height + 2; $script:ri++
    }
    $e.HasMorePages = $false
  })
  $doc.Print(); $doc.Dispose()
  try { [IO.File]::WriteAllText($recPrintedFile, (Get-Date).ToString('yyyy-MM-dd HH:mm'), $utf8) } catch {}
  Log ('Feuille recouches + départs imprimée (' + $why + ') : ' + $rec.Count + ' recouche(s), ' + $dep.Count + ' départ(s), ' + $nbJaune + ' sans ménage')
  return $list.Count
}
$script:recFail = [DateTime]::MinValue
function Check-RecouchesPrint {
  if ($script:defHotel -ne 'rocade') { return }
  if (Test-Path $recNowFile) {
    Remove-Item $recNowFile -Force -ErrorAction SilentlyContinue
    try { [void](Print-Recouches 'test') } catch { Log ('ERREUR impression recouches : ' + $_.Exception.Message) }
    return
  }
  $now = Get-Date
  if ($now.Hour -lt 8 -or $now.Hour -ge 12) { return }
  $stamp = ''; if (Test-Path $recPrintedFile) { $stamp = (Get-Content $recPrintedFile -Raw).Trim() }
  if ($stamp.StartsWith($now.ToString('yyyy-MM-dd'))) { return }
  # attendre des réservations à jour (au plus tard 8 h 30)
  $ed = Join-Path (Join-Path $dataDir 'amenitiz') 'export-date.txt'
  $age = 9999; if (Test-Path $ed) { try { $age = ((Get-Date) - [DateTime]::Parse((Get-Content $ed -Raw).Trim())).TotalMinutes } catch {} }
  if ($age -gt 10 -and $now.Hour -eq 8 -and $now.Minute -lt 30) { return }
  if (($now - $script:recFail).TotalMinutes -lt 5) { return }
  try { [void](Print-Recouches '8 h'); [IO.File]::WriteAllText($recPrintedFile, $now.ToString('yyyy-MM-dd HH:mm'), $utf8) }
  catch { $script:recFail = $now; Log ('ERREUR impression recouches (nouvel essai dans 5 min) : ' + $_.Exception.Message) }
}


# ---------- Impression des factures VosFactures (PDF) sur la Brother ----------
$pdfQueueFile = Join-Path $dataDir 'imprimer-pdf.txt'
$pdfDir = Join-Path $dataDir 'vosfactures'
function Find-PdfReader {
  foreach ($k in @('HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\Acrobat.exe', 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\AcroRd32.exe', 'HKLM:\SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\App Paths\AcroRd32.exe', 'HKLM:\SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\App Paths\Acrobat.exe')) {
    try { $v = (Get-ItemProperty -Path $k -ErrorAction Stop).'(default)'; if ($v -and (Test-Path $v)) { return $v } } catch {}
  }
  foreach ($p in @("$env:ProgramFiles\Adobe\Acrobat DC\Acrobat\Acrobat.exe", "${env:ProgramFiles(x86)}\Adobe\Acrobat Reader DC\Reader\AcroRd32.exe", "$env:ProgramFiles\Adobe\Acrobat Reader DC\Reader\AcroRd32.exe")) { if ($p -and (Test-Path $p)) { return $p } }
  return $null
}
function Print-Pdf([string]$file) {
  $pn = Find-Brother
  $rd = Find-PdfReader
  if ($rd -and $pn) { Start-Process -FilePath $rd -ArgumentList @('/n', '/t', ('"' + $file + '"'), ('"' + $pn + '"')) -WindowStyle Minimized; return 'Adobe' }
  if ($pn) { Start-Process -FilePath $file -Verb PrintTo -ArgumentList ('"' + $pn + '"') -WindowStyle Minimized; return 'PrintTo' }
  Start-Process -FilePath $file -Verb Print -WindowStyle Minimized; return 'Print'
}
function Check-PdfQueue {
  if (-not (Test-Path $pdfQueueFile)) { return }
  $lines = @(Get-Content $pdfQueueFile -Encoding UTF8 | Where-Object { $_.Trim() })
  Remove-Item $pdfQueueFile -Force -ErrorAction SilentlyContinue
  if (-not (Test-Path $pdfDir)) { New-Item -ItemType Directory -Path $pdfDir | Out-Null }
  foreach ($l in $lines) {
    $parts = $l.Split('|'); $url = $parts[0].Trim(); $nom = $(if ($parts.Count -gt 1) { $parts[1].Trim() } else { 'facture' })
    if ($url.StartsWith('fichier:')) {
      $lf = $url.Substring(8).Trim()
      if ($lf.StartsWith($root, [StringComparison]::OrdinalIgnoreCase) -and (Test-Path $lf)) { try { $how = Print-Pdf $lf; Log ('Document ' + $nom + ' imprimé sur la Brother (' + $how + ')') } catch { Log ('ERREUR impression ' + $nom + ' : ' + $_.Exception.Message) } }
      continue
    }
    if ($url -notmatch '^https://[a-z0-9-]+\.vosfactures\.fr/') { Log ('Impression PDF refusée (adresse inconnue) : ' + $url); continue }
    $f = Join-Path $pdfDir (($nom -replace '[^A-Za-z0-9_-]', '-') + '.pdf')
    try {
      [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
      Invoke-WebRequest -Uri $url -OutFile $f -UseBasicParsing -TimeoutSec 60
      $how = Print-Pdf $f
      Log ('Facture VosFactures ' + $nom + ' imprimée sur la Brother (' + $how + ')')
    } catch { Log ('ERREUR impression facture ' + $nom + ' : ' + $_.Exception.Message) }
  }
}

# ---------- Factures automatiques VosFactures (fichier séparé : une erreur dedans n'arrête pas la page) ----------
$script:vfLoaded = $false
$vfPath = Join-Path $root 'vosfactures.ps1'
try { if (Test-Path $vfPath) { . $vfPath } } catch { Log ('ERREUR chargement vosfactures.ps1 : ' + $_.Exception.Message) }
# Prix Soiree etape selon la date d'arrivee (regle d'Ivo 13/12/2026) : 103,90 EUR jusqu'au 31/12/2026, 104,90 EUR a partir du 01/01/2027
# (2 personnes = +40 EUR, donc 143,90 puis 144,90). Le prix suit la date d'arrivee du client.
try {
  if (Get-Command Vf-BuildSE -ErrorAction SilentlyContinue) {
    $script:VfBuildSEOrig = ${function:Vf-BuildSE}
    function Vf-BuildSE($r, [string]$com, $rooms, [string]$roomTxt, [int]$nuits, [double]$paidAmz) {
      $script:vfSePrix = $(if ($r.ci -ge [datetime]'2027-01-01') { 104.90 } else { 103.90 })
      # 28/12/2026 : plusieurs chambres dans la reservation : le prix d'une Soiree etape pour CHAQUE chambre, +40 EUR seulement si 2 personnes dans la meme
      $nbc = 0; foreach ($m in [regex]::Matches([string]$r.chambres, '(\d+)\s*x\s')) { $nbc += [int]$m.Groups[1].Value }
      if ($nbc -lt 2 -or $r.ci -lt [datetime]'2026-12-28') { return (& $script:VfBuildSEOrig $r $com $rooms $roomTxt $nuits $paidAmz) }
      $pers = [Math]::Max(1, [int][Math]::Round([int][Math]::Round([double]$r.taxe / $vfTaxeUnit) / [double]$nuits))
      $script:vfSePrix = $nbc * $script:vfSePrix - ([Math]::Min($nbc, $pers) - 1) * 40
      $b = & $script:VfBuildSEOrig $r $com $rooms $roomTxt $nuits $paidAmz
      $b.positions[0].description = ([string]$b.positions[0].description) -replace ' - \d+ personnes \(2e lit \+ repas inclus\)', (' - ' + $nbc + ' chambres, ' + $pers + ' personnes')
      Vf-Signer $b
      return $b
    }
    function Vf-Signer($b) {
      $b.sig = (($b.positions | ForEach-Object { $_.name + '|' + $_.quantity + '|' + $_.total_price_gross + '|' + $_.description }) -join ';') + '#' + $b.invoice.status + $b.invoice.paid
    }
    # 28/12/2026 : tous les types de chambre ecrits sur la facture ; chambre deja payee a Agoda (« paye Agoda » dans le commentaire) jamais redemandee au client
    $script:VfBuildOrig = ${function:Vf-Build}
    function Vf-Build($r, [string]$com) {
      if ($r.ci -lt [datetime]'2026-12-28') { return (& $script:VfBuildOrig $r $com) }
      if ((Vf-Norm $com) -match '\bpaye?e?\s+(par\s+)?agoda' -and $r -is [hashtable]) {
        $r = $r.Clone(); $r.source = 'Agoda'
        if (([double]$r.total - [double]$r.du) -lt [double]$r.chTtc) { $r.du = [Math]::Round([Math]::Max(0.0, [double]$r.total - [double]$r.chTtc), 2) }
      }
      $b = & $script:VfBuildOrig $r $com
      $ty = @(([string]$r.chambres -split ',\s*(?=\d+\s*x\s)') | ForEach-Object {
        $q = $(if ($_ -match '^\s*(\d+)\s*x') { [int]$matches[1] } else { 1 })
        $n = ((($_ -replace '^\s*\d+\s*x\s*', '') -replace '^\s*\d+\.\s*', '').Trim() -replace '^Chambres\b', 'Chambre') -replace 'ures$', 'ure'
        if ($q -gt 1) { [string]$q + ' x ' + $n } else { $n } })
      if ($ty.Count -gt 1 -and [string]$b.positions[0].name -notmatch 'tape$') { $b.positions[0].name = $ty -join ' + '; Vf-Signer $b }
      return $b
    }
    # 30/12/2026 : Expedia n'envoie pas la taxe de sejour : on attend (15 min au plus) le nombre d'adultes avant de faire la facture
    $script:VfCreateOrig = ${function:Vf-Create}; $script:vfAttente = @{}
    function Vf-Create($r, [string]$com, $done) {
      # 01/01/2027 : chambre payee sur notre site -> facture MASEHO deja faite par le Coeur, jamais une deuxieme facture ici
      if ((Vf-Norm $com) -match '\bpaye\s+site\b') { return }
      if ($r.persManque) {
        if (-not $script:vfAttente.ContainsKey([string]$r.id)) { $script:vfAttente[[string]$r.id] = Get-Date }
        if (((Get-Date) - $script:vfAttente[[string]$r.id]).TotalMinutes -lt 15) { return }
      }
      & $script:VfCreateOrig $r $com $done
    }
  }
} catch { Log ('ERREUR prix Soiree etape 2027 : ' + $_.Exception.Message) }

function Send($ctx, [int]$code, [string]$type, [string]$text) {
  try {
    $b = [Text.Encoding]::UTF8.GetBytes($text)
    $r = $ctx.Response
    $r.StatusCode = $code
    $r.ContentType = "$type; charset=utf-8"
    $r.Headers.Add('Cache-Control', 'no-store')
    $r.ContentLength64 = $b.Length
    $r.OutputStream.Write($b, 0, $b.Length)
    $r.OutputStream.Close()
  } catch { try { $ctx.Response.Abort() } catch {} }
}

$listener = New-Object System.Net.HttpListener
$listener.Prefixes.Add("http://localhost:$port/")
$listener.Prefixes.Add("http://127.0.0.1:$port/")
try { $listener.Start() } catch { Log ('Port ' + $port + ' déjà utilisé : la page tourne sans doute déjà. ' + $_.Exception.Message); exit }
Log "Accueil La Rocade démarré sur http://localhost:$port/"
# Le gardien surveille la page toutes les 30 secondes et la relance si elle ne répond plus
function Start-Gardien {
  try {
    $g = @(Get-CimInstance Win32_Process -Filter "Name='powershell.exe'" -ErrorAction Stop | Where-Object { $_.CommandLine -like '*accueil-gardien.ps1*' })
    # Un gardien plus ancien que son fichier (nouvelle version installée) est remplacé
    $gf = Join-Path $root 'accueil-gardien.ps1'
    if ($g.Count -gt 0 -and (Test-Path $gf) -and (Get-Item $gf).LastWriteTime -gt $g[0].CreationDate) {
      foreach ($p in $g) { Invoke-CimMethod -InputObject $p -MethodName Terminate | Out-Null }
      Start-Sleep -Seconds 1
      $g = @()
      Log 'Ancien gardien remplacé par la nouvelle version'
    }
    if ($g.Count -eq 0) {
      Start-Process -FilePath 'powershell.exe' -WindowStyle Hidden -ArgumentList @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-WindowStyle', 'Hidden', '-File', ('"' + (Join-Path $root 'accueil-gardien.ps1') + '"'))
      Log 'Gardien lancé (contrôle toutes les 30 secondes)'
    }
  } catch { Log ('ERREUR lancement gardien : ' + $_.Exception.Message) }
}
# Mode « derrière » (coeur-fond.ps1, aucune session Windows ouverte) : ni gardien, ni Chrome, ni impression, ni attribution
$enFond = ($env:COEUR_FOND -eq '1')
if (-not $enFond) { Start-Gardien }

try { Lien-Preparer } catch { Log ('ERREUR préparation du lien : ' + $_.Exception.Message) }
$lastAuto = [DateTime]::MinValue
$script:lastExt = [DateTime]::MinValue
$script:lastHash = ''
$selfPath = $MyInvocation.MyCommand.Path
$selfStamp = (Get-Item $selfPath).LastWriteTime
$vfStamp = $(if (Test-Path $vfPath) { (Get-Item $vfPath).LastWriteTime } else { $null })
$script:lastAttrib = [DateTime]::MinValue
$wait = $listener.GetContextAsync()
while ($listener.IsListening) {
  $ctx = $null
  try { if ($wait.Wait(1000)) { $ctx = $wait.Result; $wait = $listener.GetContextAsync() } } catch { Start-Sleep -Seconds 1; try { $wait = $listener.GetContextAsync() } catch {} }
  Use-Hotel 'rocade'
  try { Lien-Reprendre } catch { Log ('ERREUR lien entre ordinateurs : ' + $_.Exception.Message) }
  Use-Hotel 'rocade'
  try { Collect-Downloads } catch {}
  try { Process-Factures } catch {}
  if (-not $enFond) {
    try { Check-RecouchesPrint } catch {}
    try { Check-PdfQueue } catch {}
  }
  # Attribution automatique des chambres (fichier attribution.ps1, rechargé toutes les minutes) - installée le 10/12/2026
  if (-not $enFond -and ((Get-Date) - $script:lastAttrib).TotalSeconds -ge 60) { $script:lastAttrib = Get-Date; try { $ap = Join-Path $root 'attribution.ps1'; if (Test-Path $ap) { . $ap; Attribuer-Chambres } } catch { Log ('ERREUR attribution : ' + $_.Exception.Message) } }
  # Commentaires partagés entre les ordinateurs (toutes les 30 secondes)
  if (-not $script:lastSync -or ((Get-Date) - $script:lastSync).TotalSeconds -ge 30) { $script:lastSync = Get-Date; try { Sync-Commentaires } catch { Log ('ERREUR partage des commentaires : ' + $_.Exception.Message) }; Use-Hotel 'rocade' }
  try { Check-Envois } catch {}
  try { $ox = Join-Path $dataDir 'ouvrir-extensions.txt'; if (-not $enFond -and (Test-Path $ox)) { Remove-Item $ox -Force; $cx = Find-Chrome; if ($cx) { Start-Process -FilePath $cx -ArgumentList @('chrome://extensions/') } } } catch {}
  if ($script:vfLoaded -and -not $enFond) { try { Check-VosFactures } catch { Log ('ERREUR VosFactures : ' + $_.Exception.Message) } }
  # Nouvelle version du logiciel installée : on redémarre tout seul
  try {
    if ((Get-Item $selfPath).LastWriteTime -ne $selfStamp -or ((Test-Path $vfPath) -and (Get-Item $vfPath).LastWriteTime -ne $vfStamp)) {
      Log 'Nouvelle version détectée : redémarrage automatique'
      $listener.Stop(); $listener.Close()
      exit
    }
  } catch {}
  # Mise à jour automatique : chaque matin à l'ouverture puis toutes les 30 minutes de 7 h à 22 h
  $now = Get-Date
  if (-not $enFond -and $now.Hour -ge 7 -and $now.Hour -lt 22 -and ($now - $lastAuto).TotalMinutes -ge 30 -and ($now - $script:lastExt).TotalMinutes -ge 30 -and $script:defHotel -eq 'rocade') { $lastAuto = $now; Ask-Export }
  if ($null -eq $ctx) { continue }
  try {
    $req = $ctx.Request
    $path = $req.Url.AbsolutePath
    $hq = [string]$req.QueryString['h']
    if ($path -eq '/metairie' -or $path -eq '/rocade') { $hq = $path.Substring(1) }
    if (-not $hq) { $hq = $script:defHotel }
    Use-Hotel $hq
    if (-not $req.IsLocal) { Send $ctx 403 'text/plain' 'Accès réservé à cet ordinateur'; continue }
    if ($req.HttpMethod -eq 'GET' -and ($path -eq '/' -or $path -eq '/accueil' -or $path -eq '/metairie' -or $path -eq '/rocade')) {
      Send $ctx 200 'text/html' (Get-Content (Join-Path $root 'web\accueil.html') -Raw -Encoding UTF8)
    }
    elseif ($req.HttpMethod -eq 'POST' -and $path -eq '/api/import') {
      try { Add-Content -Path (Join-Path $dataDir 'import-origine.txt') -Value ((Get-Date).ToString('HH:mm:ss') + ' ' + [string]$req.Headers['Origin'] + ' ' + [string]$req.QueryString['h']) -Encoding UTF8 } catch {}
      # Export Excel envoyé toutes les 30 secondes par l'extension Chrome (connectée à Amenitiz)
      $ms = New-Object IO.MemoryStream
      $req.InputStream.CopyTo($ms)
      $bytes = $ms.ToArray()
      if ($req.Headers['X-LaRocade'] -ne 'extension') { Send $ctx 403 'application/json' '{"ok":false}'; continue }
      if ($bytes.Length -lt 100 -or $bytes.Length -gt 5MB -or $bytes[0] -ne 0x50 -or $bytes[1] -ne 0x4B) { Send $ctx 400 'application/json' '{"ok":false}'; continue }
      $script:lastExt = Get-Date
      $sha = [BitConverter]::ToString((New-Object Security.Cryptography.SHA1Managed).ComputeHash($bytes))
      if ($sha -ne $script:lastHashes[$script:hk]) {
        $dest = Join-Path $amzDir 'export.xlsx'
        [IO.File]::WriteAllBytes($dest, $bytes)
        $script:lastHashes[$script:hk] = $sha
        $script:caches[$script:hk] = $null
        if (-not $script:extLogged) { $script:extLogged = @{} }
        if (-not $script:extLogged[$script:hk]) { Log ('Extension Chrome : réservations reçues d''Amenitiz pour ' + $hotels[$script:hk].nom + ' (contrôle toutes les 30 secondes)'); $script:extLogged[$script:hk] = $true }
      }
      Set-Content -Path (Join-Path $amzDir 'export-date.txt') -Value ((Get-Date).ToString('o')) -Encoding ASCII
      Send $ctx 200 'application/json' '{"ok":true}'
    }
    elseif ($req.HttpMethod -eq 'POST' -and $path -eq '/api/import-etat') {
      $sr = New-Object IO.StreamReader($req.InputStream, [Text.Encoding]::UTF8)
      if ($req.Headers['X-LaRocade'] -ne 'extension') { Send $ctx 403 'application/json' '{"ok":false}'; continue }
      $msg = Clean ($sr.ReadToEnd()) 200
      if (-not $script:extEtat) { $script:extEtat = @{} }
      $prev = $script:extEtat[$script:hk]
      if (-not $prev -or $prev.msg -ne $msg) { Log ('Extension Chrome (' + $hotels[$script:hk].nom + ') : ' + $msg) }
      $script:extEtat[$script:hk] = @{ msg = $msg; quand = Get-Date }
      if ($msg -eq 'PAUSE') { $script:lastExt = Get-Date }
      Send $ctx 200 'application/json' '{"ok":true}'
    }
    elseif ($req.HttpMethod -eq 'POST' -and $path -eq '/api/sessions') {
      $sr = New-Object IO.StreamReader($req.InputStream, [Text.Encoding]::UTF8)
      if ($req.Headers['X-LaRocade'] -ne 'extension') { Send $ctx 403 'application/json' '{"ok":false}'; continue }
      try {
        $j = $sr.ReadToEnd() | ConvertFrom-Json
        $o = [ordered]@{ vosfactures = (Clean ([string]$j.vosfactures) 20); version = (Clean ([string]$j.version) 20); quand = (Get-Date).ToString('o') }
        [IO.File]::WriteAllText((Join-Path $dataDir 'sessions.json'), ($o | ConvertTo-Json), $utf8)
      } catch {}
      Send $ctx 200 'application/json' '{"ok":true}'
    }
    elseif ($req.HttpMethod -eq 'POST' -and ($path -eq '/api/personnes-manquantes' -or $path -eq '/api/personnes')) {
      # 30/12/2026 : nombre d'adultes des réservations Expedia (taxe de séjour), lu dans Amenitiz par l'extension
      if ($req.Headers['X-LaRocade'] -ne 'extension') { Send $ctx 403 'application/json' '{"ok":false}'; continue }
      if ($path -eq '/api/personnes-manquantes') {
        $ids = @(Get-Reservations | Where-Object { $_.persManque -and $_.statut -ne 'cancelled' -and $_.co -ge (Get-Date).Date } | Sort-Object { $_.ci } | Select-Object -First 5 | ForEach-Object { [string]$_.id })
        Send $ctx 200 'application/json' (ConvertTo-Json -InputObject @($ids) -Compress)
      } else {
        $t = (New-Object IO.StreamReader($req.InputStream, [Text.Encoding]::UTF8)).ReadToEnd()
        if ($t -match '^(\d{5,15});([1-9]\d?)$') {
          $pid2 = $matches[1]; $nb2 = [int]$matches[2]; $pf = Join-Path $dataDir 'personnes.json'; $h2 = [ordered]@{}
          $j2 = Read-Json $pf $null; if ($j2) { foreach ($p2 in $j2.PSObject.Properties) { $h2[$p2.Name] = $p2.Value } }
          $h2[$pid2] = $nb2; Write-Json $pf $h2
          $script:caches[$script:hk] = $null; $script:vfLast = [DateTime]::MinValue
          Log ('Taxe de séjour Expedia : réservation ' + $pid2 + ', ' + $nb2 + ' adulte(s)')
        }
        Send $ctx 200 'application/json' '{"ok":true}'
      }
    }
    elseif ($req.HttpMethod -eq 'GET' -and $path -eq '/api/ext-version') {
      $v = ''
      try { $v = [string]((Get-Content (Join-Path $root 'extension-amenitiz\manifest.json') -Raw -Encoding UTF8 | ConvertFrom-Json).version) } catch {}
      Send $ctx 200 'application/json' ('{"version":"' + $v + '"}')
    }
    elseif ($req.HttpMethod -eq 'GET' -and $path -eq '/api/sante') {
      $ed = Join-Path $amzDir 'export-date.txt'; $age = -1
      if (Test-Path $ed) { try { $age = [int]((Get-Date) - [DateTime]::Parse((Get-Content $ed -Raw).Trim())).TotalMinutes } catch {} }
      $hs = @{}
      foreach ($k in $hotels.Keys) {
        $f = Join-Path (Join-Path $dataDir $hotels[$k].dir) 'export-date.txt'; $sec = -1
        if (Test-Path $f) { try { $sec = [int]((Get-Date) - [DateTime]::Parse((Get-Content $f -Raw).Trim())).TotalSeconds } catch {} }
        $em = ''; if ($script:extEtat -and $script:extEtat[$k]) { $em = $script:extEtat[$k].msg }
        $hs[$k] = @{ nom = $hotels[$k].nom; secondes = $sec; extension = $em }
      }
      Send $ctx 200 'application/json' (@{ ok = $true; exportMinutes = $age; hotels = $hs } | ConvertTo-Json -Depth 4 -Compress)
    }
    elseif ($req.HttpMethod -eq 'GET' -and $path -eq '/api/etat') {
      $ef = Join-Path $dataDir 'etat.json'
      if (Test-Path $ef) { Send $ctx 200 'application/json' (Get-Content $ef -Raw -Encoding UTF8) } else { Send $ctx 200 'application/json' '{"controle":"","elements":[]}' }
    }
    elseif ($req.HttpMethod -eq 'GET' -and $path -eq '/api/version') {
      # La page demande toutes les 2 secondes si quelque chose a changé (très léger)
      $sv = ''; foreach ($fv in @($comFile, $manFile, (Join-Path $amzDir 'export.xlsx'), $mailSentFile)) { if (Test-Path $fv) { $sv += [string](Get-Item $fv).LastWriteTimeUtc.Ticks }; $sv += '-' }
      Send $ctx 200 'application/json' ('{"v":"' + $sv + '"}')
    }
    elseif ($req.HttpMethod -eq 'GET' -and $path -eq '/api/accueil') {
      Send $ctx 200 'application/json' (Build-Json)
    }
    elseif ($req.HttpMethod -eq 'POST' -and $path -eq '/api/imprimer-recouches') {
      try { $nb = Print-Recouches 'bouton'; Send $ctx 200 'application/json' ('{"ok":true,"nb":' + $nb + '}') }
      catch { Send $ctx 200 'application/json' (@{ ok = $false; erreur = $_.Exception.Message } | ConvertTo-Json -Compress) }
    }
    elseif ($req.HttpMethod -eq 'POST' -and $path -eq '/api/actualiser') {
      $script:lastAsk = [DateTime]::MinValue
      if ($script:hk -eq 'rocade' -and $script:defHotel -eq 'rocade') { Ask-Export }
      Send $ctx 200 'application/json' '{"ok":true}'
    }
    elseif ($req.HttpMethod -eq 'POST' -and $path -eq '/api/commentaire') {
      $sr = New-Object IO.StreamReader($req.InputStream, [Text.Encoding]::UTF8)
      $o = $sr.ReadToEnd() | ConvertFrom-Json
      $id = [string]$o.id
      if (-not $id -or $id -notmatch '^[0-9A-Za-z_-]{1,40}$') { throw 'réservation invalide' }
      $t = [string]$o.texte
      if ($t.Length -gt 2000) { $t = $t.Substring(0, 2000) }
      Save-Comment $id $t
      $fact = $false
      if ($t -match '(?i)factur') { Queue-Facture $script:hk $id $t; Process-Factures $true; $fact = $true }
      Send $ctx 200 'application/json' (@{ ok = $true; date = (Get-Date).ToString('dd/MM/yyyy HH:mm'); facture = $fact } | ConvertTo-Json -Compress)
    }
    elseif ($req.HttpMethod -eq 'POST' -and $path -eq '/api/manuelle') {
      $sr = New-Object IO.StreamReader($req.InputStream, [Text.Encoding]::UTF8)
      $o = $sr.ReadToEnd() | ConvertFrom-Json
      try { $id = Add-Manuelle $o; Send $ctx 200 'application/json' (@{ ok = $true; id = $id } | ConvertTo-Json -Compress) }
      catch { Send $ctx 400 'application/json' (@{ ok = $false; erreur = $_.Exception.Message } | ConvertTo-Json -Compress) }
    }
    elseif ($req.HttpMethod -eq 'POST' -and ($path -eq '/api/manuelle/annuler' -or $path -eq '/api/manuelle/paye')) {
      $sr = New-Object IO.StreamReader($req.InputStream, [Text.Encoding]::UTF8)
      $o = $sr.ReadToEnd() | ConvertFrom-Json
      $id = [string]$o.id
      if ($id -notmatch '^M\d{1,6}$') { throw 'réservation invalide' }
      if ($path -eq '/api/manuelle/annuler') { Update-Manuelle $id { param($m) $m.annulee = $true }; Log ('Réservation manuelle annulée : ' + $id) }
      else { Update-Manuelle $id { param($m) $m.regle = $m.total }; Log ('Réservation manuelle payée : ' + $id) }
      Send $ctx 200 'application/json' '{"ok":true}'
    }
    elseif ($req.HttpMethod -eq 'POST' -and $path -eq '/api/relancer-chrome') {
      Send $ctx 200 'application/json' '{"ok":true}'
      Log 'Bouton « Mettre à jour Chrome » : Chrome fermé puis rouvert'
      Start-Process -FilePath 'powershell.exe' -WindowStyle Hidden -ArgumentList @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-WindowStyle', 'Hidden', '-File', ('"' + (Join-Path $root 'relancer-chrome.ps1') + '"'))
    }
    elseif ($path -eq '/api/vf-jobs' -or $path -eq '/api/vf-resultat') {
      if ($script:vfLoaded) { Vf-ExtApi $ctx $req $path } else { Send $ctx 200 'application/json' '[]' }
    }
    elseif ($path -eq '/api/vosfactures') {
      if ($script:vfLoaded) { Vf-Api $ctx $req $path } else { Send $ctx 200 'application/json' '{"ok":false,"test":"module VosFactures non chargé"}' }
    }
    elseif ($req.HttpMethod -eq 'GET' -and $path -eq '/concurrents') {
      Send $ctx 200 'text/html' (Get-Content (Join-Path $root 'web\concurrents.html') -Raw -Encoding UTF8)
    }
    elseif ($req.HttpMethod -eq 'GET' -and $path -eq '/api/concurrents') {
      $cf = Join-Path $dataDir 'concurrents.json'
      $txt = '{}'; if (Test-Path $cf) { $txt = Get-Content $cf -Raw -Encoding UTF8 }
      Send $ctx 200 'application/json' $txt
    }
    elseif ($req.HttpMethod -eq 'GET' -and $path -eq '/reglages') {
      Send $ctx 200 'text/html' (Get-Content (Join-Path $root 'web\reglages.html') -Raw -Encoding UTF8)
    }
    elseif ($req.HttpMethod -eq 'GET' -and $path -eq '/api/email') {
      $c = Get-MailCfg
      $o = @{ mode = 'formsubmit'; destinataire = ''; expediteur = ''; serveur = 'mail.gmx.net'; port = 587; motdepasseEnregistre = $false; enAttente = @(Read-Json $mailQueueFile @()).Count }
      if ($c) { if ($c.mode) { $o.mode = [string]$c.mode } else { $o.mode = 'smtp' } $o.destinataire = [string]$c.destinataire; $o.expediteur = [string]$c.expediteur; $o.serveur = [string]$c.serveur; $o.port = [int]$c.port; $o.motdepasseEnregistre = [bool]$c.motdepasse }
      Send $ctx 200 'application/json' ($o | ConvertTo-Json -Compress)
    }
    elseif ($req.HttpMethod -eq 'POST' -and $path -eq '/api/email') {
      $sr = New-Object IO.StreamReader($req.InputStream, [Text.Encoding]::UTF8)
      $o = $sr.ReadToEnd() | ConvertFrom-Json
      $c = Get-MailCfg
      $enc = ''; if ($c) { $enc = [string]$c.motdepasse }
      $pw = [string]$o.motdepasse
      if ($pw) { $enc = ConvertTo-SecureString ($pw -replace '\s', '') -AsPlainText -Force | ConvertFrom-SecureString }
      $srv = Clean $o.serveur 100; if (-not $srv) { $srv = 'smtp.gmail.com' }
      $port = 587; [void][int]::TryParse([string]$o.port, [ref]$port)
      $mode = 'smtp'; if ([string]$o.mode -eq 'formsubmit') { $mode = 'formsubmit' }
      Write-Json $mailCfgFile ([ordered]@{ mode = $mode; destinataire = (Clean $o.destinataire 300); expediteur = (Clean $o.expediteur 120); serveur = $srv; port = $port; motdepasse = $enc })
      Log 'Réglages e-mail enregistrés'
      $res = @{ ok = $true; test = '' }
      if ($o.test) {
        try { Send-Mail 'Test - Accueil La Rocade' '<p>Ceci est un e-mail de test de la page Accueil La Rocade. Les réservations marquées « facture » arriveront ici.</p>' ([ordered]@{ Message = 'E-mail de test de la page Accueil La Rocade. Les réservations marquées « facture » arriveront ici.' }); $res.test = 'ok' }
        catch { $res.test = $_.Exception.Message; Log ('Test e-mail raté : ' + $_.Exception.Message) }
      }
      Process-Factures $true
      Send $ctx 200 'application/json' ($res | ConvertTo-Json -Compress)
    }
    elseif ($req.HttpMethod -eq 'GET' -and $path -eq '/envoi-gmail') {
      Send $ctx 200 'text/html' (Get-Content (Join-Path $root 'web\envoi-gmail.html') -Raw -Encoding UTF8)
    }
    elseif ($req.HttpMethod -eq 'GET' -and $path -eq '/api/envoi-gmail') {
      $c = Read-Json $envoiCfgFile $null
      $o = @{ expediteur = 'comptabilite.larocade@gmail.com'; enregistre = $false; attente = @(Get-ChildItem -Path $envoiDir -Filter '*.envoi' -File -ErrorAction SilentlyContinue).Count }
      if ($c) { $o.expediteur = [string]$c.expediteur; $o.enregistre = [bool]$c.motdepasse; $o.le = [string]$c.le }
      Send $ctx 200 'application/json' ($o | ConvertTo-Json -Compress)
    }
    elseif ($req.HttpMethod -eq 'POST' -and $path -eq '/api/envoi-gmail') {
      $sr = New-Object IO.StreamReader($req.InputStream, [Text.Encoding]::UTF8)
      $o = $sr.ReadToEnd() | ConvertFrom-Json
      $code = ([string]$o.code) -replace '\s', ''
      $exp = Clean $o.expediteur 120; if (-not $exp) { $exp = 'comptabilite.larocade@gmail.com' }
      $res = @{ ok = $false; message = '' }
      if ([string]$o.libre) { $code = [string]$o.code }
      if (-not $code -or ((-not [string]$o.libre) -and $code.Length -ne 16)) { $res.message = 'Le code doit avoir 16 lettres (vous en avez collé ' + $code.Length + ').' }
      else {
        $enc = ConvertTo-SecureString $code -AsPlainText -Force | ConvertFrom-SecureString
        Write-Json $envoiCfgFile ([ordered]@{ expediteur = $exp; serveur = (Get-SmtpServer $exp); motdepasse = $enc; le = (Get-Date).ToString('dd/MM/yyyy HH:mm') })
        try {
          Send-Gmail ([pscustomobject]@{ a = @($exp); cc = @(); objet = 'Test envoi automatique - Hôtel Rocade'; texte = 'Ceci est un test : les factures 115 et du Département pourront maintenant partir toutes seules depuis cette boîte Gmail.'; pieces = @() })
          $res.ok = $true; $res.message = 'Bravo, ça marche ! Un e-mail de test est arrivé dans ' + $exp + '.'
          Log ('Code Gmail enregistré et testé pour ' + $exp); $script:envoiAttenteLog = $false
        } catch {
          $m = $_.Exception.Message; if ($_.Exception.InnerException) { $m += ' / ' + $_.Exception.InnerException.Message }
          Remove-Item $envoiCfgFile -Force -ErrorAction SilentlyContinue
          $res.message = 'La boîte ' + $exp + ' refuse ce mot de passe ou cet envoi. (' + $m + ')'
          Log ('Code Gmail refusé : ' + $m)
        }
      }
      Send $ctx 200 'application/json' ($res | ConvertTo-Json -Compress)
    }
    elseif ($path -eq '/favicon.ico') { $ctx.Response.StatusCode = 204; $ctx.Response.Close() }
    else { Send $ctx 404 'text/plain' 'Introuvable' }
  } catch {
    Log ('ERREUR requête : ' + $_.Exception.Message)
    try { Send $ctx 500 'application/json' '{"ok":false}' } catch {}
  }
}
