# Version 10/12/2026 20h (mise a jour automatique depuis le Coeur)
# SECOURS (10/12/2026) : ancienne attribution faite par l'ordinateur de Pamiers, utilisee seulement si le Coeur ne repond pas depuis 10 minutes.
# Attribution automatique des chambres - Hôtel La Rocade (règles d'Ivo du 04/12/2026, mises à jour le 10/12/2026)
# Installée sur l'ordinateur de Pamiers le 10/12/2026.
# 10/12 : Premium = la 143 d'abord, puis la 139 ; une chambre occupée dans le planning Amenitiz OU dans un commentaire compte comme prise ;
#         chambres gardées pour le 115 : data\chambres-reservees.txt (une ligne « 144;2026-12-11 » = 144 bloquée jusqu'au 11/12 inclus).
# Chargé toutes les minutes par accueil.ps1. Ne fait rien si data\attribution-active.txt n'existe pas.
# Contenu du fichier : « simulation » (propose seulement, dans data\attribution-propositions.json) ou « actif » (écrit le n° dans le commentaire).
# Règles : chambre du type demandé ; si complet on monte : Supérieure/Premium -> Triple -> Familiale 4 -> 151.
# Dans un type : la chambre libre depuis le plus longtemps (usure équilibrée). Jamais de bungalow (161-167).
# Un numéro déjà écrit dans le commentaire n'est jamais changé. Aucune chambre possible : on le note pour prévenir Ivo.
if (-not (Get-Command Comment-For -ErrorAction SilentlyContinue)) {
  function Comment-For($coms, $r) { if ($coms.ContainsKey($r.id)) { return @{ t = [string]$coms[$r.id].t } }; return @{ t = [string]$r.comAmz } }
}
function Attribuer-Chambres-Local {
  $af = Join-Path $dataDir 'attribution-active.txt'
  if (-not (Test-Path $af)) { return }
  $mode = (Get-Content $af -Raw).Trim().ToLower()
  Use-Hotel 'rocade'
  $SUP = @(140,141,142,144,145,146,147,148,149,150,154,155,156,157); $PREM = @(143,139); $TRI = @(101,102,103)
  $FAM = @(104,153,105,106); $F5 = @(151); $PMR = @(105,106)
  $toutes = @($SUP + $PREM + $TRI + $FAM + $F5 + (161..167))
  $resas = @(Get-Reservations)
  if ($resas.Count -eq 0) { return }
  $coms = Get-Comments
  $auj = (Get-Date).Date
  # Numéros de chambre écrits dans le commentaire (sans « ancien 155 »), seulement les vraies chambres
  $num = {
    param([string]$c)
    $c = [regex]::Replace($c, '(?i)an[cs]ien+\s*(n\s*°?\s*)?\d{3}', '')
    @([regex]::Matches($c, '(?<!\d)\d{3}(?!\d)') | ForEach-Object { [int]$_.Value } | Where-Object { $toutes -contains $_ } | Select-Object -Unique)
  }
  $occ = New-Object System.Collections.ArrayList
  $texte = @{}
  foreach ($r in $resas) {
    $t = [string](Comment-For $coms $r).t; $texte[$r.id] = $t
    if ($r.statut -eq 'cancelled') { continue }
    foreach ($n in (& $num $t)) { [void]$occ.Add(@{ n = $n; ci = $r.ci.Date; co = $r.co.Date }) }
    foreach ($n in (& $num ([string]$r.chNum))) { [void]$occ.Add(@{ n = $n; ci = $r.ci.Date; co = $r.co.Date }) }
  }
  # Usure : dernière nuit occupée de chaque chambre (gardée d'un jour sur l'autre)
  $uf = Join-Path $dataDir 'chambres-usure.json'
  $usure = @{}
  $u0 = Read-Json $uf $null
  if ($u0) { foreach ($p in $u0.PSObject.Properties) { $usure[[int]$p.Name] = [DateTime]::Parse([string]$p.Value) } }
  foreach ($o in $occ) {
    $fin = $o.co; if ($o.ci -le $auj -and $o.co -gt $auj) { $fin = $auj }
    if ($fin -le $auj -and (-not $usure.ContainsKey($o.n) -or $usure[$o.n] -lt $fin)) { $usure[$o.n] = $fin }
  }
  $us = [ordered]@{}; foreach ($k in ($usure.Keys | Sort-Object)) { $us[[string]$k] = $usure[$k].ToString('yyyy-MM-dd') }
  Write-Json $uf $us
  $rf = Join-Path $dataDir 'chambres-reservees.txt'
  if (Test-Path $rf) {
    foreach ($l in (Get-Content $rf -Encoding UTF8)) {
      $p = ([string]$l).Split(';'); $n = 0
      if ($p.Count -ge 2 -and [int]::TryParse($p[0].Trim(), [ref]$n)) {
        $jusq = [DateTime]::MinValue; try { $jusq = [DateTime]::Parse($p[1].Trim()).Date } catch {}
        if ($jusq -ge $auj) { [void]$occ.Add(@{ n = $n; ci = $auj; co = $jusq.AddDays(1) }) }
      }
    }
  }
  $libre = { param($n, $ci, $co) -not ($occ | Where-Object { $_.n -eq $n -and $ci -lt $_.co -and $_.ci -lt $co }) }
  $props = @(Read-Json (Join-Path $dataDir 'attribution-propositions.json') @())
  $faites = @{}; foreach ($p in $props) { if ($p) { $faites[[string]$p.id] = $p } }
  foreach ($r in ($resas | Sort-Object { $_.ci })) {
    if ($r.statut -eq 'cancelled' -or $r.co.Date -le $auj) { continue }
    $t = $texte[$r.id]
    if ((& $num $t).Count -gt 0) { continue }
    $ch = ([string]$r.chambres).ToLower()
    if ($ch -match 'low co') { continue }
    # Chambre déjà choisie dans le planning Amenitiz : on recopie ce numéro (pas d'autre chambre)
    $amzCh = @(& $num ([string]$r.chNum))
    if ($amzCh.Count -gt 0) {
      $nomA = ([string]$r.nom).Trim(); if (-not $nomA) { $nomA = [string]$r.entreprise }
      if ($mode -eq 'actif') { Save-Comment $r.id ((($amzCh -join ' + ') + ' (planning Amenitiz) ' + $t).Trim()); Log ('Attribution : ' + $nomA + ' -> chambre ' + ($amzCh -join ' + ') + ' (déjà choisie dans Amenitiz)') }
      continue
    }
    # 28/12/2026 : plusieurs types dans une reservation (« 1 x Premium, 1 x Superieure ») : une chambre pour CHAQUE chambre reservee
    $demandes = New-Object System.Collections.ArrayList
    foreach ($m in [regex]::Matches($ch, '(\d+)\s*x\s+(.+?)\s*(?=,\s*\d+\s*x\s|$)')) { for ($i = 0; $i -lt [int]$m.Groups[1].Value; $i++) { [void]$demandes.Add($m.Groups[2].Value) } }
    if ($demandes.Count -eq 0) { [void]$demandes.Add($ch) }
    $chaines = New-Object System.Collections.ArrayList
    foreach ($d in $demandes) {
      $chaine = $null
      if ($d -match 'premium') { $chaine = @(,$PREM) + @(,$TRI) + @(,$FAM) + @(,$F5) }
      elseif ($d -match 'pmr') { $chaine = @(,$PMR) + @(,$FAM) + @(,$F5) }
      elseif ($d -match 'sup') { $chaine = @(,$SUP) + @(,$TRI) + @(,$FAM) + @(,$F5) }
      elseif ($d -match 'tripl') { $chaine = @(,$TRI) + @(,$FAM) + @(,$F5) }
      elseif ($d -match 'famil') { $chaine = @(,$FAM) + @(,$F5) }
      if ($chaine) { [void]$chaines.Add($chaine) }
    }
    $nb = $demandes.Count
    if ($chaines.Count -lt $nb) { continue }
    $pris = @()
    foreach ($chaine in $chaines) {
      $choix = $null
      foreach ($g in $chaine) {
        $cands = @($g | Where-Object { ($pris -notcontains $_) -and (& $libre $_ $r.ci.Date $r.co.Date) })
        if ($cands.Count -gt 0) {
          if ([object]::ReferenceEquals($g, $PREM)) { $choix = $cands | Sort-Object { [array]::IndexOf($PREM, $_) } | Select-Object -First 1; break }
          $choix = $cands | Sort-Object @{ Expression = { if ($usure.ContainsKey($_)) { $usure[$_] } else { [DateTime]'2000-01-01' } } }, @{ Expression = { [array]::IndexOf($g, $_) } } | Select-Object -First 1
          break
        }
      }
      if ($choix) { $pris += $choix; [void]$occ.Add(@{ n = $choix; ci = $r.ci.Date; co = $r.co.Date }) }
    }
    $nom = ([string]$r.nom).Trim(); if (-not $nom) { $nom = [string]$r.entreprise }
    $txtCh = ($pris -join ' + ')
    $deja = $faites[[string]$r.id]
    if ($pris.Count -lt $nb) {
      if (-not $deja -or [string]$deja.resultat -ne 'aucune') {
        Log ('Attribution : AUCUNE chambre libre pour ' + $nom + ' (' + $r.ci.ToString('dd/MM') + '-' + $r.co.ToString('dd/MM') + ', ' + $r.chambres + ')')
        $faites[[string]$r.id] = [pscustomobject]@{ id = $r.id; nom = $nom; sejour = $r.ci.ToString('dd/MM') + '-' + $r.co.ToString('dd/MM'); demande = $r.chambres; resultat = 'aucune'; chambres = $txtCh; quand = (Get-Date).ToString('dd/MM HH:mm'); mode = $mode }
      }
      continue
    }
    if ($mode -eq 'actif') {
      $nouveau = ($txtCh + ' (attribuée auto) ' + $t).Trim()
      Save-Comment $r.id $nouveau
      Log ('Attribution : ' + $nom + ' -> chambre ' + $txtCh + ' (' + $r.chambres + ')')
    } elseif (-not $deja -or [string]$deja.chambres -ne $txtCh) {
      Log ('Attribution (simulation) : ' + $nom + ' -> chambre ' + $txtCh + ' (' + $r.chambres + ')')
    }
    $faites[[string]$r.id] = [pscustomobject]@{ id = $r.id; nom = $nom; sejour = $r.ci.ToString('dd/MM') + '-' + $r.co.ToString('dd/MM'); demande = $r.chambres; resultat = 'ok'; chambres = $txtCh; quand = (Get-Date).ToString('dd/MM HH:mm'); mode = $mode }
  }
  Write-Json (Join-Path $dataDir 'attribution-propositions.json') @($faites.Values)
}
