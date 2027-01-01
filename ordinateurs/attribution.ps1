# Attribution des chambres - Hotel La Rocade - 10/12/2026 : C'EST LE COEUR (serveur Projet 2027) QUI DECIDE.
# Cet ordinateur (le « bras ») envoie toutes les minutes au Coeur les reservations (export Amenitiz + commentaires)
# et ecrit dans les commentaires les numeros de chambre que le Coeur a choisis.
# Le planning Amenitiz est remis sur la bonne ligne par le robot de l'extension Chrome (ordres du Coeur).
# Si le Coeur ne repond pas pendant 10 minutes, l'ancienne attribution locale (attribution-locale.ps1) prend le relais.
# Charge toutes les minutes par accueil.ps1.
function Synchro-Extension {
  # 10/12/2026 : Chrome charge l'extension depuis le dossier « Extension La Rocade » du Bureau.
  # On y recopie toujours la derniere version (C:\CommandeQR\extension-amenitiz) : elle se recharge alors toute seule.
  try {
    $src = Join-Path $root 'extension-amenitiz'
    foreach ($dst in @((Join-Path ([Environment]::GetFolderPath('Desktop')) 'Extension La Rocade'), 'C:\Users\hotel\Desktop\Extension La Rocade') | Select-Object -Unique) {
      if (-not (Test-Path $dst)) { continue }
      foreach ($f in @('bg.js', 'content.js', 'manifest.json', 'cle.txt')) {
        $a = Join-Path $src $f; $b = Join-Path $dst $f
        if (-not (Test-Path $a)) { continue }
        if (-not (Test-Path $b) -or (Get-FileHash $a).Hash -ne (Get-FileHash $b).Hash) { Copy-Item $a $b -Force; Log ('Extension : ' + $f + ' mis a jour dans ' + $dst) }
      }
    }
  } catch { Log ('ERREUR synchro extension : ' + $_.Exception.Message) }
}

function MAJ-Depuis-Coeur {
  # 10/12/2026 : les bras se mettent a jour tout seuls depuis le depot du Coeur (GitHub), toutes les 10 minutes.
  # Claude n'a donc plus besoin d'etre relie a cet ordinateur pour changer ses programmes.
  if ($script:majCoeurLe -and ((Get-Date) - $script:majCoeurLe).TotalMinutes -lt 10) { return }
  $script:majCoeurLe = Get-Date
  # 12/12/2026 : les programmes viennent du Coeur (/bras/f/...) ; l'extension Chrome reste dans le depot GitHub.
  $coeur = 'https://200-234-73-222.sslip.io/bras/f/'
  $base = 'https://raw.githubusercontent.com/larocade-projet2027/projet-2027a/main/ordinateurs/'
  $liste = @(@(($coeur + 'attribution.ps1'), 'attribution.ps1'), @(($coeur + 'attribution-locale.ps1'), 'attribution-locale.ps1'),
             @(($coeur + 'accueil-gardien.ps1'), 'accueil-gardien.ps1'),
             @('extension-amenitiz/bg.js', 'extension-amenitiz\bg.js'), @('extension-amenitiz/content.js', 'extension-amenitiz\content.js'),
             @('extension-amenitiz/manifest.json', 'extension-amenitiz\manifest.json'))
  foreach ($x in $liste) {
    try {
      $url = if ($x[0] -like 'https://*') { $x[0] } else { $base + $x[0] + '?t=' + [DateTime]::Now.Ticks }
      [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
      # 24/12/2026 : 8 secondes au plus (avant : 100 s par fichier quand internet etait coupe, la page Accueil se figeait)
      $rq = [Net.HttpWebRequest]::Create($url); $rq.Timeout = 8000; $rq.ReadWriteTimeout = 8000
      $rp = $rq.GetResponse(); $ms = New-Object IO.MemoryStream; $rp.GetResponseStream().CopyTo($ms); $rp.Close(); $b = $ms.ToArray()
      if ($b.Length -lt 100) { continue }
      $dst = Join-Path $root $x[1]
      if ($x[1] -eq 'accueil-gardien.ps1' -and -not (Test-Path $dst)) { continue }
      $avant = if (Test-Path $dst) { [IO.File]::ReadAllBytes($dst) } else { @() }
      if ([Convert]::ToBase64String($avant) -ne [Convert]::ToBase64String($b)) {
        if (Test-Path $dst) { Copy-Item $dst ($dst + '.precedent') -Force }
        [IO.File]::WriteAllBytes($dst, $b); Log ('Mise a jour depuis le Coeur : ' + $x[0])
      }
    } catch [Net.WebException] { return } catch { }
  }
}

# 28/12/2026 : montants des arrivees du jour, pour que le Coeur controle les factures (app/controle_factures.py)
function Montants-Facture($r, $faites) {
  $d = $null; if ($faites.ContainsKey([string]$r.id)) { $d = $faites[[string]$r.id] }
  return @{ total = [double]$r.total; du = [double]$r.du; taxe = [double]$r.taxe; chTtc = [double]$r.chTtc; exTtc = [double]$r.exTtc; extras = [string]$r.extras; comAmz = [string]$r.comAmz;
    factureId = $(if ($d) { [string]$d.id } else { '' }); manuel = $(if ($d -and $d.manuel) { $true } else { $false }) }
}

function Attribuer-Chambres {
  if ($script:coeurPauseJusqu -and (Get-Date) -lt $script:coeurPauseJusqu) { return }
  MAJ-Depuis-Coeur
  Synchro-Extension
  $af = Join-Path $dataDir 'attribution-active.txt'
  if (-not (Test-Path $af)) { return }
  if (-not $script:coeurOkLe) { $script:coeurOkLe = Get-Date }
  Use-Hotel 'rocade'
  $resas = @(Get-Reservations)
  if ($resas.Count -eq 0) { return }
  $coms = Get-Comments
  $faites = @{}; try { if (Get-Command Vf-Done -ErrorAction SilentlyContinue) { $faites = Vf-Done } } catch { }
  $liste = New-Object System.Collections.ArrayList
  foreach ($r in $resas) {
    $t = if ($coms.ContainsKey($r.id)) { [string]$coms[$r.id].t } else { [string]$r.comAmz }
    [void]$liste.Add(@{ id = [string]$r.id; nom = [string]$r.nom; entreprise = [string]$r.entreprise; ci = $r.ci.ToString('yyyy-MM-dd'); co = $r.co.ToString('yyyy-MM-dd');
      chambres = [string]$r.chambres; chNum = [string]$r.chNum; commentaire = $t; statut = [string]$r.statut; source = [string]$r.source;
      tel = $(if ([Math]::Abs(($r.ci.Date - (Get-Date).Date).TotalDays) -le 2) { [string]$r.tel } else { '' }); telok = [bool]([string]$r.tel).Trim();
      fact = $(if ($r.ci.Date -eq (Get-Date).Date) { Montants-Facture $r $faites } else { $null }) })
  }
  $reservees = @()
  $rf = Join-Path $dataDir 'chambres-reservees.txt'
  if (Test-Path $rf) { $reservees = @(Get-Content $rf -Encoding UTF8 | Where-Object { $_ -match '^\s*\d{3}\s*;' } | ForEach-Object {
      $p = $_.Split(';'); try { $p[0].Trim() + ';' + ([DateTime]::Parse($p[1].Trim())).ToString('yyyy-MM-dd') } catch { $null } } | Where-Object { $_ }) }
  try {
    $cle = (Get-Content (Join-Path $root 'pont-cle.txt') -Raw).Trim()
    $corps = [Text.Encoding]::UTF8.GetBytes((@{ resas = $liste; reservees = $reservees; montants = $true } | ConvertTo-Json -Depth 5 -Compress))
    $rep = Invoke-RestMethod -Uri 'https://200-234-73-222.sslip.io/api/pont/resas' -Method Post -Body $corps -ContentType 'application/json; charset=utf-8' -Headers @{ 'X-Cle-Pont' = $cle } -TimeoutSec 10
    $script:coeurOkLe = Get-Date; $script:coeurPauseJusqu = $null
    foreach ($e in @($rep.ecrire)) {
      if (-not $e -or -not $e.id) { continue }
      $actuel = if ($coms.ContainsKey([string]$e.id)) { [string]$coms[[string]$e.id].t } else { '' }
      if (-not $e.force -and $actuel -match '(?<![\d.,])\d{3}(?!\d|[.,]\d)') { continue }  # un numero deja ecrit n'est jamais change (sauf ordre de Claude)
      Save-Comment ([string]$e.id) ([string]$e.texte)
      Log ('Attribution (Coeur) : ' + $e.id + ' -> ' + $e.texte)
    }
  } catch {
    $script:coeurPauseJusqu = (Get-Date).AddMinutes(3)   # 24/12/2026 : internet coupe -> on n'attend plus a chaque minute (la page se figeait)
    Log ('Attribution : le Coeur ne repond pas (' + $_.Exception.Message + ')')
    if (((Get-Date) - $script:coeurOkLe).TotalMinutes -ge 10) {
      try { . (Join-Path $root 'attribution-locale.ps1'); Attribuer-Chambres-Local; Log 'Attribution : secours local utilise' } catch { Log ('ERREUR attribution locale : ' + $_.Exception.Message) }
    }
  }
}
