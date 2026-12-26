# Projet 2027 - Pont entre le serveur (Infomaniak) et l'ordinateur de Pamiers.
#  1. Les commandes passees sur le menu du serveur sont envoyees au logiciel du menu de Pamiers,
#     qui imprime les 3 tickets sur la Brother (bon de cuisine, ticket reception, facture).
#  2. La carte reste la meme des deux cotes (changee sur le serveur ou a Pamiers).
#  3. Controle automatique : si le logiciel du menu de Pamiers ne repond plus, il est relance.
# Lance et surveille par le gardien (accueil-gardien.ps1) toutes les 30 secondes ; une seule copie tourne a la fois.
$ErrorActionPreference = 'Stop'
$VERSION = '2026-12-26a'
$SERVEUR = 'https://200-234-73-222.sslip.io'
$LOCAL = 'http://localhost:8765'
$root = 'C:\CommandeQR'
$data = Join-Path $root 'data'
$logFile = Join-Path $data 'pont.log'
$dernierFich = Join-Path $data 'pont-carte-commune.txt'
$menuPath = Join-Path $root 'menu.json'

function Log($m) {
  try {
    if ((Test-Path $logFile) -and (Get-Item $logFile).Length -gt 2MB) { Move-Item $logFile ($logFile + '.ancien') -Force }
    Add-Content -Path $logFile -Value ("{0:yyyy-MM-dd HH:mm:ss} {1}" -f (Get-Date), $m) -Encoding UTF8
  } catch {}
}

$mutex = New-Object System.Threading.Mutex($false, 'Local\Projet2027Pont')
if (-not $mutex.WaitOne(0)) { exit 0 }   # deja en marche

[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
$cle = (Get-Content (Join-Path $root 'pont-cle.txt') -Raw).Trim()
$utf8 = New-Object Text.UTF8Encoding($false)

function Client() {
  $w = New-Object Net.WebClient
  $w.Encoding = [Text.Encoding]::UTF8
  $w.Headers.Add('X-Cle-Pont', $cle)
  $w.Headers.Add('Content-Type', 'application/json')
  return $w
}
Add-Type -TypeDefinition 'public class GmxClient : System.Net.WebClient { protected override System.Net.WebRequest GetWebRequest(System.Uri u) { var r = base.GetWebRequest(u); r.Timeout = 900000; return r; } }' -ErrorAction SilentlyContinue
function Serveur-Get($chemin) { return (Client).DownloadString($SERVEUR + $chemin) }
function Serveur-Post($chemin, [byte[]]$octets) { return $utf8.GetString((Client).UploadData($SERVEUR + $chemin, 'POST', $octets)) }
function Sha([byte[]]$b) {
  $h = [Security.Cryptography.SHA256]::Create().ComputeHash($b)
  return (($h | ForEach-Object { $_.ToString('x2') }) -join '')
}

# Envoie une commande au logiciel du menu de Pamiers. Renvoie @(ok, info, recommencer)
function Envoyer-Local($corps) {
  $req = [Net.HttpWebRequest]::Create($LOCAL + '/api/order')
  $req.Method = 'POST'; $req.ContentType = 'application/json'; $req.Timeout = 20000
  $b = $utf8.GetBytes(($corps | ConvertTo-Json -Depth 6 -Compress))
  $req.ContentLength = $b.Length
  try {
    $s = $req.GetRequestStream(); $s.Write($b, 0, $b.Length); $s.Close()
    $r = $req.GetResponse(); $t = (New-Object IO.StreamReader($r.GetResponseStream(), [Text.Encoding]::UTF8)).ReadToEnd(); $r.Close()
    return @($true, ('bon n' + [char]0xB0 + ' ' + ($t | ConvertFrom-Json).number), $false)
  } catch [Net.WebException] {
    $resp = $_.Exception.Response
    if ($resp -and [int]$resp.StatusCode -eq 409) {
      $t = (New-Object IO.StreamReader($resp.GetResponseStream(), [Text.Encoding]::UTF8)).ReadToEnd()
      $it = ''; try { $it = ($t | ConvertFrom-Json).item } catch {}
      return @($false, ('plat indisponible a Pamiers : ' + $it), $false)
    }
    return @($false, $_.Exception.Message, $true)
  }
}

function Menu-Local-OK() {
  try { $w = New-Object Net.WebClient; $null = $w.DownloadString($LOCAL + '/api/info'); return $true } catch { return $false }
}

$dernierRelance = [datetime]::MinValue
function Reparer-Menu-Local() {
  if (((Get-Date) - $script:dernierRelance).TotalMinutes -lt 3) { return }
  $script:dernierRelance = Get-Date
  Log 'Le logiciel du menu ne repond pas : relance.'
  try { schtasks.exe /Run /TN CommandeQR | Out-Null } catch {}
  Start-Sleep -Seconds 20
  if (-not (Menu-Local-OK)) {
    try { Start-Process powershell.exe -WindowStyle Hidden -ArgumentList '-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File "C:\CommandeQR\serveur.ps1"' } catch {}
  }
}

function Commandes() {
  $j = Serveur-Get '/api/pont/commandes' | ConvertFrom-Json   # (PowerShell 5 : le tableau arrive en un seul bloc)
  $liste = @($j)
  foreach ($c in $liste) {
    if ($null -eq $c -or $null -eq $c.numero) { continue }
    $res = Envoyer-Local $c.corps
    if ($res[2]) { Log ('Commande serveur n' + $c.numero + ' : Pamiers ne repond pas (' + $res[1] + '), nouvel essai bientot'); Reparer-Menu-Local; return }
    $f = @{ numero = $c.numero; ok = $res[0]; info = $res[1] } | ConvertTo-Json -Compress
    $null = Serveur-Post '/api/pont/fait' $utf8.GetBytes($f)
    Log ('Commande serveur n' + $c.numero + ' table ' + $c.corps.table + ' -> ' + $res[1])
  }
}

# Carte identique des deux cotes. Celui qui a change depuis la derniere fois gagne (le serveur si les deux).
function Carte() {
  $commun = ''; if (Test-Path $dernierFich) { $commun = (Get-Content $dernierFich -Raw).Trim() }
  $w = Client; $srv = $w.DownloadData($SERVEUR + '/api/pont/carte')
  $loc = [IO.File]::ReadAllBytes($menuPath)
  $hs = Sha $srv; $hl = Sha $loc
  if ($hs -eq $hl) { if ($commun -ne $hs) { Set-Content $dernierFich $hs }; return }
  if ($commun -eq '' -or ($hs -eq $commun)) {
    # Changee a Pamiers (ou premier passage) : on l'envoie au serveur
    $null = Serveur-Post '/api/pont/carte' $loc
    Set-Content $dernierFich $hl; Log 'Carte de Pamiers envoyee au serveur.'
  } else {
    # Changee sur le serveur : on l'installe a Pamiers par sa page de gestion (garde l'historique)
    $null = (New-Object Net.WebClient).UploadData($LOCAL + '/api/admin/menu', 'POST', $srv)
    Start-Sleep -Milliseconds 500
    $hl2 = Sha ([IO.File]::ReadAllBytes($menuPath))
    Set-Content $dernierFich $hl2
    if ($hl2 -ne $hs) { $null = Serveur-Post '/api/pont/carte' ([IO.File]::ReadAllBytes($menuPath)) }
    Log 'Carte du serveur installee a Pamiers.'
  }
}

function Etat([bool]$okLocal) {
  $stock = $null; $epuises = @()
  if ($okLocal) {
    try { $wl = New-Object Net.WebClient; $wl.Encoding = [Text.Encoding]::UTF8; $stock = $wl.DownloadString($LOCAL + '/api/admin/stock') | ConvertFrom-Json } catch {}
    try { $wl = New-Object Net.WebClient; $je = $wl.DownloadString($LOCAL + '/api/epuises') | ConvertFrom-Json; $epuises = @($je) } catch {}
  }
  $st = @{}; if ($stock) { foreach ($p in $stock.PSObject.Properties) { $st[$p.Name] = [int]$p.Value } }
  $corps = @{ menu_local = $okLocal; version = $VERSION; stock = $st; epuises = @($epuises | ForEach-Object { [int]$_ }) } | ConvertTo-Json -Depth 4 -Compress
  $rep = Serveur-Post '/api/pont/etat' $utf8.GetBytes($corps) | ConvertFrom-Json
  foreach ($e in @($rep.stock_envois)) {
    if ($null -eq $e) { continue }
    try {
      $b = $utf8.GetBytes((@{ id = [int]$e.id; n = $e.n } | ConvertTo-Json -Compress))
      $null = (New-Object Net.WebClient).UploadData($LOCAL + '/api/admin/stock', 'POST', $b)
      Log ('Portions de l''article ' + $e.id + ' mises a ' + $e.n + ' (depuis le serveur)')
    } catch { Log ('ERREUR portions : ' + $_.Exception.Message) }
  }
}

# Arrivees du jour de la page d'accueil (sans telephone ni e-mail) -> serveur, pour le controle des factures Soiree etape.
# Le serveur peut demander de forcer une facture : id ajoute dans data\vf-forcer.txt (le logiciel d'accueil la fait).
function Arrivees() {
  $wl = New-Object Net.WebClient; $wl.Encoding = [Text.Encoding]::UTF8
  $acc = $wl.DownloadString('http://localhost:8767/api/accueil') | ConvertFrom-Json
  $liste = @()
  foreach ($a in @($acc.arrivees)) {
    if ($null -eq $a) { continue }
    $liste += , @{ id = [string]$a.id; nom = [string]$a.nom; entreprise = [string]$a.entreprise; commentaire = [string]$a.commentaire; arrivee = [string]$a.arrivee; depart = [string]$a.depart; total = [string]$a.total; source = [string]$a.source }
  }
  # Clients presents (recouches + arrivees du jour) : pour le controle 115 / Departement
  $pres = @()
  foreach ($a in (@($acc.recouches) + @($acc.arrivees))) {
    if ($null -eq $a) { continue }
    $pres += , @{ id = [string]$a.id; nom = [string]$a.nom; entreprise = [string]$a.entreprise; commentaire = [string]$a.commentaire; arrivee = [string]$a.arrivee; depart = [string]$a.depart; total = ''; source = [string]$a.source }
  }
  $corps = @{ arrivees = $liste; presents = $pres } | ConvertTo-Json -Depth 4 -Compress
  $rep = Serveur-Post '/api/pont/arrivees' $utf8.GetBytes($corps) | ConvertFrom-Json
  foreach ($id in @($rep.forcer)) {
    if (-not $id) { continue }
    Add-Content -Path (Join-Path $data 'vf-forcer.txt') -Value ([string]$id) -Encoding ASCII
    Log ('Facture demandee par le serveur pour la reservation ' + $id)
  }
}

# Boite GMX de l'hotel : lit les EN-TETES des e-mails des 2 derniers jours (lecture seule, IMAP) et les envoie au serveur
# (secretaire : e-mails administratifs ; Agoda). Le mot de passe reste sur cet ordinateur (chiffre par Windows, data\envoi-gmail.json).
function Gmx() {
  $boites = @()
  $f = Join-Path $data 'envoi-gmail.json'
  if (Test-Path $f) { $c = Get-Content $f -Raw -Encoding UTF8 | ConvertFrom-Json; if ($c.motdepasse -and ([string]$c.expediteur -match 'gmx')) { $boites += , $c } }
  $f2 = Join-Path $data 'gmx-boites.json'
  if (Test-Path $f2) { $j = Get-Content $f2 -Raw -Encoding UTF8 | ConvertFrom-Json; foreach ($b in @($j)) { if ($b.expediteur -and $b.motdepasse) { $boites += , $b } } }
  foreach ($c in $boites) { try { Gmx-Boite $c } catch { Log ('ERREUR GMX ' + $c.expediteur + ' : ' + $_.Exception.Message) } }
}
# 26/12/2026 (accord d'Ivo) : le compte GMX deja enregistre ici est transmis UNE fois au Coeur (HTTPS + cle du pont),
# pour qu'il lise GMX sans cet ordinateur. Seulement si le Coeur le demande ; le mot de passe n'est jamais ecrit dans le journal.
function Gmx-Compte() {
  if (-not ((Serveur-Get '/api/pont/gmx-compte' | ConvertFrom-Json).voulu)) { return }
  $l = @(); $vus = @()
  foreach ($n in @('envoi-gmail.json', 'gmx-boites.json')) {
    $f = Join-Path $data $n
    if (-not (Test-Path $f)) { continue }
    $j = Get-Content $f -Raw -Encoding UTF8 | ConvertFrom-Json
    foreach ($c in @($j)) {
      if (-not $c.motdepasse -or ([string]$c.expediteur -notmatch '@gmx\.') -or ($vus -contains [string]$c.expediteur)) { continue }
      $vus += [string]$c.expediteur
      $l += , @{ adresse = [string]$c.expediteur; motdepasse = (New-Object Net.NetworkCredential('', (ConvertTo-SecureString ([string]$c.motdepasse)))).Password }
    }
  }
  if ($l.Count -eq 0) { Log 'Compte GMX demande par le Coeur : aucun compte enregistre ici'; return }
  $rep = Serveur-Post '/api/pont/gmx-compte' $utf8.GetBytes((@{ comptes = $l } | ConvertTo-Json -Depth 4 -Compress)) | ConvertFrom-Json
  Log ('Compte GMX transmis au Coeur : accepte = ' + [string]$rep.ok)
}
function Gmx-Boite($c) {
  $mdp = (New-Object Net.NetworkCredential('', (ConvertTo-SecureString ([string]$c.motdepasse)))).Password
  $tcp = New-Object Net.Sockets.TcpClient('imap.gmx.net', 993)
  try {
    $ssl = New-Object Net.Security.SslStream($tcp.GetStream(), $false)
    $ssl.AuthenticateAsClient('imap.gmx.net')
    $ssl.ReadTimeout = 30000
    $lec = New-Object IO.StreamReader($ssl, [Text.Encoding]::UTF8)
    $ecr = New-Object IO.StreamWriter($ssl, (New-Object Text.UTF8Encoding($false))); $ecr.NewLine = "`r`n"; $ecr.AutoFlush = $true
    $null = $lec.ReadLine()
    function Cmd($tag, $txt) {
      $ecr.WriteLine($tag + ' ' + $txt)
      $sb = New-Object Text.StringBuilder
      while ($true) { $l = $lec.ReadLine(); if ($null -eq $l) { break }; $null = $sb.AppendLine($l); if ($l.StartsWith($tag + ' ')) { break } }
      return $sb.ToString()
    }
    $q = { param($x) '"' + ($x -replace '\\', '\\' -replace '"', '\"') + '"' }
    $r = Cmd 'A1' ('LOGIN ' + (& $q ([string]$c.expediteur)) + ' ' + (& $q $mdp))
    if ($r -notmatch 'A1 OK') { throw 'GMX refuse la connexion IMAP' }
    # Tous les dossiers : boite de reception + les boites ramassees par le Ramasseur GMX (resarocade, sasurocade...),
    # sauf envoyes, corbeille, spam, brouillons
    $lst = Cmd 'A2' 'LIST "" "*"'
    $dossiers = @()
    foreach ($l in ($lst -split "`n")) {
      if ($l -match '^\* LIST \(([^)]*)\) "[^"]*" (.+)$') {
        $att = $Matches[1]; $nom = $Matches[2].Trim()
        if ($att -match '\\(Sent|Trash|Junk|Drafts|Noselect)') { continue }
        if ($nom -match '(?i)gesendet|envoy|papierkorb|corbeille|spam|entw|brouillon|outbox|sortie|unbekannt') { continue }
        $dossiers += , $nom
      }
    }
    if ($dossiers.Count -eq 0) { $dossiers = @('INBOX') }
    $depuis = (Get-Date).AddDays(-2).ToString('dd-MMM-yyyy', [Globalization.CultureInfo]::InvariantCulture)
    $n = 10; $resume = @()
    foreach ($d in $dossiers) {
      $n++; $r = Cmd ('B' + $n) ('EXAMINE ' + $d)
      if ($r -notmatch ('B' + $n + ' OK')) { continue }
      $n++; $r = Cmd ('B' + $n) ('SEARCH SINCE ' + $depuis)
      $ids = @(); foreach ($l in ($r -split "`n")) { if ($l -match '^\* SEARCH(.*)') { $ids = @($Matches[1].Trim() -split '\s+' | Where-Object { $_ }) } }
      if ($ids.Count -eq 0) { continue }
      $ids = @($ids | Select-Object -Last 150)
      $n++; $brut = Cmd ('B' + $n) ('FETCH ' + ($ids -join ',') + ' (BODY.PEEK[HEADER.FIELDS (SUBJECT FROM DATE MESSAGE-ID TO)])')
      $nomLisible = $d.Trim('"')
      $corps = @{ boite = ([string]$c.expediteur + ' / ' + $nomLisible); brut = $brut } | ConvertTo-Json -Compress
      $null = Serveur-Post '/api/pont/gmx' $utf8.GetBytes($corps)
      $resume += ($nomLisible + ' ' + ([regex]::Matches($brut, '(?m)^\* \d+ FETCH')).Count)
    }
    Log ('GMX ' + $c.expediteur + ' : ' + $dossiers.Count + ' dossiers lus ; e-mails des 2 derniers jours = ' + ($resume -join ', '))
    $null = Cmd 'A5' 'LOGOUT'
  } finally { $tcp.Close() }
}

# Recherche ponctuelle dans GMX (lecture seule) : si data\gmx-chercher.txt existe (un mot par ligne, ex. gadda),
# copie les e-mails trouves (recus ET envoyes, tous dossiers) dans data\gmx-resultat.txt puis efface la demande.
# Le mot de passe reste sur cet ordinateur ; rien n'est modifie dans la boite.
function Gmx-Chercher() {
  $dem = Join-Path $data 'gmx-chercher.txt'
  # 20/12/2026 : le Coeur peut aussi demander une recherche (app/recherches/gmx.json) ; le resultat lui est renvoye.
  $script:gmxIdCoeur = ''
  if (-not (Test-Path $dem)) {
    try {
      $o = Serveur-Get '/api/pont/gmx-chercher' | ConvertFrom-Json
      if ($o.id -and @($o.mots).Count -gt 0) {
        [IO.File]::WriteAllLines($dem, [string[]]@($o.mots), (New-Object Text.UTF8Encoding($false)))
        $script:gmxIdCoeur = [string]$o.id
        Log ('Recherche GMX demandee par le Coeur : ' + $o.id)
      }
    } catch { Log ('ERREUR demande de recherche GMX : ' + $_.Exception.Message) }
  }
  if (-not (Test-Path $dem)) { return }
  $mots = @(Get-Content $dem -Encoding UTF8 | ForEach-Object { $_.Trim() } | Where-Object { $_ -match '^[\w@.\-]{3,60}$' })
  Remove-Item $dem -Force
  if ($mots.Count -eq 0) { return }
  $boites = @()
  $f = Join-Path $data 'envoi-gmail.json'
  if (Test-Path $f) { $c = Get-Content $f -Raw -Encoding UTF8 | ConvertFrom-Json; if ($c.motdepasse -and ([string]$c.expediteur -match 'gmx')) { $boites += , $c } }
  $f2 = Join-Path $data 'gmx-boites.json'
  if (Test-Path $f2) { $j = Get-Content $f2 -Raw -Encoding UTF8 | ConvertFrom-Json; foreach ($b in @($j)) { if ($b.expediteur -and $b.motdepasse) { $boites += , $b } } }
  $sortie = Join-Path $data 'gmx-resultat.txt'
  $sw = New-Object IO.StreamWriter($sortie, $false, (New-Object Text.UTF8Encoding($false)))
  try {
    $sw.WriteLine('RECHERCHE ' + ($mots -join ',') + ' le ' + (Get-Date).ToString('dd/MM/yyyy HH:mm'))
    foreach ($c in $boites) {
      try {
        $mdp = (New-Object Net.NetworkCredential('', (ConvertTo-SecureString ([string]$c.motdepasse)))).Password
        $tcp = New-Object Net.Sockets.TcpClient('imap.gmx.net', 993)
        try {
          $ssl = New-Object Net.Security.SslStream($tcp.GetStream(), $false)
          $ssl.AuthenticateAsClient('imap.gmx.net'); $ssl.ReadTimeout = 60000
          $lec = New-Object IO.StreamReader($ssl, [Text.Encoding]::UTF8)
          $ecr = New-Object IO.StreamWriter($ssl, (New-Object Text.UTF8Encoding($false))); $ecr.NewLine = "`r`n"; $ecr.AutoFlush = $true
          $null = $lec.ReadLine()
          function Cmd2($tag, $txt) {
            $ecr.WriteLine($tag + ' ' + $txt)
            $sb = New-Object Text.StringBuilder
            while ($true) { $l = $lec.ReadLine(); if ($null -eq $l) { break }; $null = $sb.AppendLine($l); if ($l.StartsWith($tag + ' ')) { break } }
            return $sb.ToString()
          }
          $q = { param($x) '"' + ($x -replace '\\', '\\' -replace '"', '\"') + '"' }
          $r = Cmd2 'C1' ('LOGIN ' + (& $q ([string]$c.expediteur)) + ' ' + (& $q $mdp))
          if ($r -notmatch 'C1 OK') { $sw.WriteLine('### BOITE ' + $c.expediteur + ' : connexion refusee'); continue }
          $lst = Cmd2 'C2' 'LIST "" "*"'
          $dossiers = @()
          foreach ($l in ($lst -split "`n")) {
            if ($l -match '^\* LIST \(([^)]*)\) "[^"]*" (.+)$') {
              $att = $Matches[1]; $nom = $Matches[2].Trim()
              if ($att -match '\\(Trash|Junk|Noselect)') { continue }
              if ($nom -match '(?i)papierkorb|corbeille|spam') { continue }
              $dossiers += , $nom
            }
          }
          $n = 10
          foreach ($d in $dossiers) {
            if ($sw.BaseStream.Length -gt 30000000) { $sw.WriteLine('### LIMITE 30 Mo atteinte'); break }
            $n++; $r = Cmd2 ('D' + $n) ('EXAMINE ' + $d)
            if ($r -notmatch ('D' + $n + ' OK')) { continue }
            $ids = @()
            foreach ($m in $mots) {
              $n++; $r = Cmd2 ('D' + $n) ('SEARCH TEXT ' + (& $q $m))
              foreach ($l in ($r -split "`n")) { if ($l -match '^\* SEARCH(.*)') { $ids += @($Matches[1].Trim() -split '\s+' | Where-Object { $_ }) } }
            }
            $ids = @($ids | Sort-Object { [int]$_ } -Unique | Select-Object -Last 25)
            $sw.WriteLine('### BOITE ' + $c.expediteur + ' / ' + $d.Trim('"') + ' : ' + $ids.Count + ' e-mail(s)')
            foreach ($id in $ids) {
              $n++; $brut = Cmd2 ('D' + $n) ('FETCH ' + $id + ' (BODY.PEEK[]<0.400000>)')
              $sw.WriteLine('=== MAIL ' + $id + ' DOSSIER ' + $d.Trim('"'))
              $sw.WriteLine($brut)
            }
          }
          $null = Cmd2 'C9' 'LOGOUT'
        } finally { $tcp.Close() }
      } catch { $sw.WriteLine('### ERREUR ' + $c.expediteur + ' : ' + $_.Exception.Message) }
    }
    $sw.WriteLine('FIN')
  } finally { $sw.Close() }
  Log ('Recherche GMX faite (' + ($mots -join ',') + ') -> data\gmx-resultat.txt')
  if ($script:gmxIdCoeur) {
    try {
      $txt = [IO.File]::ReadAllText($sortie, [Text.Encoding]::UTF8)
      $corps = @{ id = $script:gmxIdCoeur; texte = $txt } | ConvertTo-Json -Compress
      $w = New-Object GmxClient; $w.Encoding = [Text.Encoding]::UTF8; $w.Headers.Add('X-Cle-Pont', $cle); $w.Headers.Add('Content-Type', 'application/json')
      $rep = $utf8.GetString($w.UploadData($SERVEUR + '/api/pont/gmx-chercher', 'POST', $utf8.GetBytes($corps)))
      Log ('Resultat de la recherche GMX envoye au Coeur (' + $txt.Length + ' car.) : ' + $rep)
    } catch {
      $err = $_.Exception.Message; Log ('ERREUR envoi resultat GMX : ' + $err)
      try { $null = Serveur-Post '/api/pont/gmx-chercher' $utf8.GetBytes((@{ id = $script:gmxIdCoeur; erreur = ('envoi : ' + $err) } | ConvertTo-Json -Compress)) } catch {}
    }
    $script:gmxIdCoeur = ''
  }
}

# 21/12/2026 : fichier de l'ordinateur demande par Claude (app/recherches/fichier.json) -> envoye au Coeur, qui le transmet a Ivo par e-mail.
function Fichier-Envoyer() {
  $o = Serveur-Get '/api/pont/fichier' | ConvertFrom-Json
  if (-not $o.id -or -not $o.chemin) { return }
  $id = [string]$o.id; $rel = [string]$o.chemin
  try {
    if ($rel -match '\.\.' -or $rel -notmatch '\.(xlsx|xls|csv|pdf|docx|txt)$') { throw 'chemin refuse' }
    $f = Join-Path $env:USERPROFILE $rel
    if (-not (Test-Path -LiteralPath $f)) {
      $alt = Get-ChildItem -LiteralPath (Split-Path $f) -Filter ('*' + [IO.Path]::GetExtension($f)) -ErrorAction SilentlyContinue | Sort-Object LastWriteTime -Descending | Select-Object -First 1
      if ($alt) { $f = $alt.FullName; Log ('Fichier demande absent, le plus recent du dossier est pris : ' + $alt.Name) } else { throw ('introuvable : ' + $rel) }
    }
    $b = [IO.File]::ReadAllBytes($f)
    if ($b.Length -gt 30000000) { throw 'fichier trop gros' }
    $corps = @{ id = $id; contenu = [Convert]::ToBase64String($b) } | ConvertTo-Json -Compress
    $w = New-Object GmxClient; $w.Encoding = [Text.Encoding]::UTF8; $w.Headers.Add('X-Cle-Pont', $cle); $w.Headers.Add('Content-Type', 'application/json')
    $rep = $utf8.GetString($w.UploadData($SERVEUR + '/api/pont/fichier', 'POST', $utf8.GetBytes($corps)))
    Log ('Fichier envoye au Coeur (' + $b.Length + ' octets) : ' + $rep)
  } catch {
    $err = $_.Exception.Message; Log ('ERREUR envoi fichier : ' + $err)
    try { $null = Serveur-Post '/api/pont/fichier' $utf8.GetBytes((@{ id = $id; erreur = $err } | ConvertTo-Json -Compress)) } catch {}
  }
}

# Copie de factures PDF telechargees par Chrome (Telechargements) dans data\factures-societes, pour pouvoir les envoyer.
# Demande : data\copier-pdf.txt (un nom de fichier par ligne, seulement des .pdf du dossier Telechargements).
function Copier-Pdf() {
  $dem = Join-Path $data 'copier-pdf.txt'
  if (-not (Test-Path $dem)) { return }
  $noms = @(Get-Content $dem -Encoding UTF8 | ForEach-Object { $_.Trim() } | Where-Object { $_ -match '^[\w\-. ()]+\.pdf$' })
  Remove-Item $dem -Force
  $src = Join-Path $env:USERPROFILE 'Downloads'
  $dst = Join-Path $data 'factures-societes'
  if (-not (Test-Path $dst)) { New-Item -ItemType Directory -Path $dst | Out-Null }
  foreach ($n in $noms) {
    $f = Join-Path $src $n
    if (Test-Path $f) { Copy-Item $f (Join-Path $dst $n) -Force; Log ('PDF copie dans data\factures-societes : ' + $n) }
    else { Log ('PDF introuvable dans Telechargements : ' + $n) }
  }
}

# Diagnostic Lock Manager (lecture seule) : si data\diag-lm.txt existe -> resultat dans data\diag-lm-resultat.txt
$script:codesEnvoye = ''
function Codes-Rapport() {
  # Envoie au serveur l'etat des codes des chambres (sans les chiffres des codes) + l'etat du robot des codes
  $f = Join-Path $data 'codes-chambres.json'
  $c = @{ fait_le = ''; periode = ''; paquets_imprimes = $null; chambres = @() }
  if (Test-Path $f) {
    $j = [IO.File]::ReadAllText($f, $utf8) | ConvertFrom-Json
    $c = @{ fait_le = [string]$j.fait_le; periode = [string]$j.periode; paquets_imprimes = $j.paquets_imprimes; chambres = @($j.chambres | ForEach-Object { @{ chambre = [string]$_.chambre; etat = [string]$_.etat } }) }
  }
  $re = ''; try { $re = ([IO.File]::ReadAllText((Join-Path $data 'codes-robot-dernier.txt'))).Trim() } catch {}
  $jr = @(); try { $jr = @(Get-Content (Join-Path $data 'codes-robot.log') -Tail 8 -Encoding UTF8 | ForEach-Object { ($_ -replace 'code=\d+', 'code=****') }) } catch {}
  $rv = ''; try { $rv = [string]((Select-String -Path (Join-Path $root 'codes-robot.ps1') -Pattern "^\`$VERSION = '([^']+)'" | Select-Object -First 1).Matches[0].Groups[1].Value) } catch {}
  $c.robot_etat = $re; $c.robot_journal = $jr; $c.robot_version = $rv; $c.pont_version = $VERSION
  $corps = $c | ConvertTo-Json -Depth 4 -Compress
  if ($corps -eq $script:codesEnvoye) { return }
  $null = Serveur-Post '/api/pont/codes' $utf8.GetBytes($corps)
  $script:codesEnvoye = $corps
  Log ('Codes chambres envoyes au serveur (' + [string]$j.fait_le + ')')
}

# Ordres du Coeur au robot des codes (11/12/2026) : le serveur dit 'fais les codes' -> data\codes-robot-maintenant.txt
function Codes-Ordre() {
  $o = (Serveur-Get '/api/pont/codes-ordre') | ConvertFrom-Json
  if (-not $o -or -not $o.id) { return }
  $dem = Join-Path $data 'codes-robot-maintenant.txt'
  if (-not (Test-Path $dem)) { [IO.File]::WriteAllText($dem, [string]$o.ordre, $utf8) }
  $null = Serveur-Post '/api/pont/codes-ordre' $utf8.GetBytes((@{ id = [string]$o.id } | ConvertTo-Json -Compress))
  Log ('Ordre du Coeur pour le robot des codes : "' + [string]$o.ordre + '" (' + [string]$o.id + ')')
}

# Codes lus dans Lock Manager par le robot (24/12/2026, 'LIRE') : envoyes au Coeur pour les SMS, puis effaces de l'ordinateur
function Codes-Lus() {
  $f = Join-Path $data 'codes-lus.json'
  if (-not (Test-Path $f)) { return }
  $null = Serveur-Post '/api/pont/codes-lus' ([IO.File]::ReadAllBytes($f))
  Remove-Item $f -Force
  Log 'Codes lus dans Lock Manager envoyes au Coeur'
}

function Diag-LM() {
  $dem = Join-Path $data 'diag-lm.txt'
  if (-not (Test-Path $dem)) { return }
  Remove-Item $dem -Force
  $o = New-Object Collections.Generic.List[string]
  $o.Add('DIAG ' + (Get-Date).ToString('dd/MM/yyyy HH:mm:ss') + ' utilisateur=' + $env:USERNAME)
  try { Get-Process | Where-Object { $_.ProcessName -match 'lock|sag|tgc' } | ForEach-Object { $o.Add('PROCESS ' + $_.ProcessName + ' id=' + $_.Id + ' debut=' + $(try { $_.StartTime } catch { '?' })) } } catch { $o.Add('ERR process ' + $_.Exception.Message) }
  $dir = 'C:\Users\Public\Documents\Schulte-Schlagbaum AG\LockManager61\DATA'
  $o.Add('DOSSIER existe=' + (Test-Path $dir))
  try { Get-ChildItem $dir -Force | ForEach-Object { $o.Add('FICHIER ' + $_.Name + ' taille=' + $_.Length + ' modif=' + $_.LastWriteTime + ' attr=' + $_.Attributes) } } catch { $o.Add('ERR liste ' + $_.Exception.Message) }
  $f = Join-Path $dir 'LM6.sil'
  $o.Add('LM6.sil existe=' + (Test-Path $f))
  try { $s = [IO.File]::Open($f, 'Open', 'Read', 'ReadWrite'); $o.Add('LM6.sil lecture OK, taille=' + $s.Length); $s.Close() } catch { $o.Add('LM6.sil lecture ERREUR : ' + $_.Exception.Message) }
  try { $s = [IO.File]::Open($f, 'Open', 'ReadWrite', 'ReadWrite'); $o.Add('LM6.sil ecriture OK'); $s.Close() } catch { $o.Add('LM6.sil ecriture ERREUR : ' + $_.Exception.Message) }
  try { $o.Add('ACL ' + ((Get-Acl $f).Access | ForEach-Object { $_.IdentityReference.ToString() + ':' + $_.FileSystemRights + ':' + $_.AccessControlType }) -join ' | ') } catch { $o.Add('ERR acl ' + $_.Exception.Message) }
  try { Get-ChildItem 'C:\Users\Public\Documents\Schulte-Schlagbaum AG' -Recurse -Filter '*.sil' -Force -ErrorAction SilentlyContinue | ForEach-Object { $o.Add('SIL ' + $_.FullName + ' taille=' + $_.Length + ' modif=' + $_.LastWriteTime) } } catch {}
  try { $w = Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Winlogon' -ErrorAction Stop; $o.Add('AUTOLOGON AutoAdminLogon=' + $w.AutoAdminLogon + ' DefaultUserName=' + $w.DefaultUserName + ' mdp_enregistre=' + [bool]$w.DefaultPassword) } catch { $o.Add('ERR autologon ' + $_.Exception.Message) }
  try { $o.Add('DEMARRAGE_WINDOWS ' + (Get-CimInstance Win32_OperatingSystem).LastBootUpTime) } catch {}
  [IO.File]::WriteAllLines((Join-Path $data 'diag-lm-resultat.txt'), $o, (New-Object Text.UTF8Encoding($false)))
  Log 'Diagnostic Lock Manager fait -> data\diag-lm-resultat.txt'
}

# Nuits prises en charge (115 / Departement / Prefecture) qu'Amenitiz ne permet plus d'enregistrer (dates passees) :
# le Coeur les garde (page 115 et Departement) et le pont les met sur NOTRE page Accueil, comme reservations manuelles,
# pour que la facturation les trouve (regle d'Ivo 12/12/2026 : la facturation se fait sur notre page, pas sur Amenitiz).
function Extras-Page() {
  $rep = Serveur-Get '/api/pont/pec' | ConvertFrom-Json
  $ex = @(); foreach ($y in @($rep.nuits_a_facturer_en_plus)) { if ($y) { $ex += $y } }
  if ($ex.Count -eq 0) { return }
  $f = Join-Path $data 'reservations-manuelles.json'
  $arr = @(); if (Test-Path $f) { $lu = Get-Content $f -Raw -Encoding UTF8 | ConvertFrom-Json; foreach ($m in @($lu)) { if ($m) { $arr += $m } } }
  $lib = @{ 'CD' = 'Conseil D' + [char]0xE9 + 'partemental // FACTURE SANDRA Conseil D' + [char]0xE9 + 'partemental'; '115' = '115 // FACTURE SANDRA 115'; 'PREF' = 'Pr' + [char]0xE9 + 'fecture' }
  $ajout = 0
  foreach ($x in $ex) {
    $id = 'C' + ((Sha ($utf8.GetBytes([string]$x.org + '|' + [string]$x.nom + '|' + [string]$x.du + '|' + [string]$x.au))).Substring(0, 8))
    if (@($arr | Where-Object { [string]$_.id -eq $id }).Count -gt 0) { continue }
    $note = ([string]$x.chambre + ' OK // ' + $lib[[string]$x.org] + $(if ($x.pension) { ' // pension compl' + [char]0xE8 + 'te' } else { '' }) + ' // nuit ajout' + [char]0xE9 + 'e par le Coeur (pas dans Amenitiz)')
    $arr += [pscustomobject]([ordered]@{ id = $id; nom = [string]$x.nom; prenom = ''; entreprise = ''; tel = ''; email = ''; personnes = '1'
      chambre = [string]$x.chambre; arrivee = [string]$x.du; depart = [string]$x.au; total = 0; regle = 0; note = $note
      creeLe = (Get-Date).ToString('yyyy-MM-dd HH:mm'); annulee = $false })
    $ajout++
  }
  if ($ajout -gt 0) {
    if (Test-Path $f) { Copy-Item $f ($f + '.sauvegarde') -Force }
    [IO.File]::WriteAllText($f, (ConvertTo-Json -InputObject @($arr) -Depth 4), $utf8)
    Log ([string]$ajout + ' nuit(s) ajoutee(s) par le Coeur sur la page Accueil (reservations manuelles)')
  }
}

# Factures 115 faites par le Coeur (15/12/2026) : le Coeur prepare un seul PDF + le texte de l'e-mail ;
# ici on depose le PDF dans data\factures-115 et le fichier data\envois\<nom>.envoi (envoye par accueil.ps1, boite GMX),
# puis on renvoie le resultat au Coeur. Jamais deux fois le meme envoi.
function Envois-Serveur() {
  $jobs = @((Serveur-Get '/api/pont/envois' | ConvertFrom-Json) | ForEach-Object { $_ })
  if ($jobs.Count -eq 0) { return }
  $ed = Join-Path $data 'envois'; $fd = Join-Path $data 'factures-115'
  foreach ($d in @($ed, $fd)) { if (-not (Test-Path $d)) { New-Item -ItemType Directory -Path $d | Out-Null } }
  foreach ($j in $jobs) {
    if ($null -eq $j -or ([string]$j.nom) -notmatch '^[\w\-]+$') { continue }
    $nom = [string]$j.nom
    $fenv = Join-Path $ed ($nom + '.envoi'); $res = Join-Path $ed ($nom + '.resultat.txt')
    if ([string]$j.etat -eq 'envoye_coeur') {
      # 26/12/2026 : deja envoye par le Coeur pendant que cet ordinateur etait eteint -> preuve rangee ici, jamais renvoye
      $okd = Join-Path $ed 'envoyes'; if (-not (Test-Path $okd)) { New-Item -ItemType Directory -Path $okd | Out-Null }
      [IO.File]::WriteAllText((Join-Path $okd ((Get-Date).ToString('yyyy-MM-dd_HHmmss') + '_' + $nom + '.envoi')), [string]$j.envoi_texte, $utf8)
      [IO.File]::WriteAllText($res, [string]$j.resultat, $utf8)
      $null = Serveur-Post '/api/pont/envois-etat' $utf8.GetBytes((@{ nom = $nom; etat = 'marque' } | ConvertTo-Json -Compress))
      Log ('Envoi ' + $nom + ' : deja envoye par le Coeur, preuve rangee'); continue
    }
    $dejaEnvoye = @(Get-ChildItem -Path (Join-Path $ed 'envoyes') -Filter ('*_' + $nom + '.envoi') -File -ErrorAction SilentlyContinue).Count -gt 0
    if ([string]$j.etat -eq 'a_deposer') {
      if ($dejaEnvoye -or (Test-Path $fenv) -or (Test-Path $res)) {
        $null = Serveur-Post '/api/pont/envois-etat' $utf8.GetBytes((@{ nom = $nom; etat = 'DEJA : un envoi du meme nom existe deja a Pamiers' } | ConvertTo-Json -Compress))
        Log ('Envoi ' + $nom + ' : deja fait a Pamiers, pas de doublon'); continue
      }
      $w = Client; $pdf = $w.DownloadData($SERVEUR + '/api/pont/envoi-pdf?nom=' + $nom)
      if ((Sha $pdf) -ne [string]$j.sha) { Log ('ERREUR envoi ' + $nom + ' : PDF abime au telechargement, nouvel essai plus tard'); continue }
      $pn = [string]$j.pdf_nom
      if ($pn -notmatch '^[\w\-. ]+\.pdf$') { Log ('ERREUR envoi ' + $nom + ' : nom de PDF refuse'); continue }
      [IO.File]::WriteAllBytes((Join-Path $fd $pn), $pdf)
      # destinataires recopies du dernier envoi 115 parti (ils ne sont pas dans le depot public)
      $e = [string]$j.envoi_texte | ConvertFrom-Json
      if (@($e.a).Count -eq 0) {
        $prec = Get-ChildItem -Path (Join-Path $ed 'envoyes') -Filter '*_factures-115-*.envoi' -File -ErrorAction SilentlyContinue | Sort-Object LastWriteTime -Descending | Select-Object -First 1
        if (-not $prec) { Log ('ERREUR envoi ' + $nom + ' : aucun envoi 115 precedent pour recopier les destinataires'); continue }
        $p = [IO.File]::ReadAllText($prec.FullName, $utf8) | ConvertFrom-Json
        if (@($p.a).Count -eq 0) { Log ('ERREUR envoi ' + $nom + ' : destinataires introuvables'); continue }
        $e.a = @($p.a); $e.cc = @($p.cc)
      }
      [IO.File]::WriteAllText($fenv, (ConvertTo-Json -InputObject $e -Depth 5), $utf8)
      $null = Serveur-Post '/api/pont/envois-etat' $utf8.GetBytes((@{ nom = $nom; etat = 'depose' } | ConvertTo-Json -Compress))
      Log ('Envoi ' + $nom + ' depose (' + $pn + ')')
    } elseif ([string]$j.etat -eq 'depose') {
      if (Test-Path $res) {
        $t = ([IO.File]::ReadAllText($res, $utf8)).Trim()
        if ($t.StartsWith('EN ATTENTE')) { continue }
        $null = Serveur-Post '/api/pont/envois-etat' $utf8.GetBytes((@{ nom = $nom; etat = $t } | ConvertTo-Json -Compress))
        Log ('Envoi ' + $nom + ' : ' + $t)
      }
    }
  }
}

# ---------- Imprimante Rocade (19/12/2026) ----------
# Le Coeur recoit par e-mail (objet "IMPRIMANTE ROCADE") des PDF a imprimer (impressions.py).
# Ici : on les telecharge, on verifie l'empreinte, on les imprime sur la Brother MFC-L2730DW, et on rend le resultat.
# Jamais deux fois le meme document (fichier .fait). Brother eteinte / hors ligne : on reessaie plus tard.
function Pont-Brother {
  try { Add-Type -AssemblyName System.Drawing } catch {}
  foreach ($p in [System.Drawing.Printing.PrinterSettings]::InstalledPrinters) {
    $n = ($p -replace '[^A-Za-z0-9]', '').ToLower()
    if ($n.Contains('mfcl2730dw') -and $n -notmatch 'fax|phone|tele') { return $p }
  }
  return $null
}
function Pont-LecteurPdf {
  foreach ($k in @('HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\Acrobat.exe', 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\AcroRd32.exe', 'HKLM:\SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\App Paths\AcroRd32.exe', 'HKLM:\SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\App Paths\Acrobat.exe')) {
    try { $v = (Get-ItemProperty -Path $k -ErrorAction Stop).'(default)'; if ($v -and (Test-Path $v)) { return $v } } catch {}
  }
  foreach ($p in @("$env:ProgramFiles\Adobe\Acrobat DC\Acrobat\Acrobat.exe", "${env:ProgramFiles(x86)}\Adobe\Acrobat Reader DC\Reader\AcroRd32.exe", "$env:ProgramFiles\Adobe\Acrobat Reader DC\Reader\AcroRd32.exe")) { if ($p -and (Test-Path $p)) { return $p } }
  return $null
}
function Impression-Etat($id, $etat) {
  $null = Serveur-Post '/api/pont/impression-etat' $utf8.GetBytes((@{ id = $id; etat = $etat } | ConvertTo-Json -Compress))
}
function Impressions() {
  $jobs = @((Serveur-Get '/api/pont/impressions' | ConvertFrom-Json) | ForEach-Object { $_ })
  if ($jobs.Count -eq 0) { return }
  # Sans session Windows ouverte, Adobe n'imprime pas : on attend au lieu de dire 'imprime' a tort
  if ($env:COEUR_FOND -eq '1') { foreach ($j in $jobs) { if ($j) { Impression-Etat ([string]$j.id) 'ATTENTE : Windows est ferme a Pamiers (il faut ouvrir la session)' } }; return }
  $dir = Join-Path $data 'impressions'
  if (-not (Test-Path $dir)) { New-Item -ItemType Directory -Path $dir | Out-Null }
  $pn = Pont-Brother
  if (-not $pn) { foreach ($j in $jobs) { if ($j) { Impression-Etat ([string]$j.id) 'ATTENTE : imprimante Brother introuvable sur l''ordinateur' } }; return }
  try {
    $wp = @(Get-CimInstance Win32_Printer -ErrorAction Stop | Where-Object { $_.Name -eq $pn })
    if ($wp.Count -gt 0 -and $wp[0].WorkOffline) { foreach ($j in $jobs) { if ($j) { Impression-Etat ([string]$j.id) 'ATTENTE : Brother hors ligne (eteinte ou debranchee)' } }; return }
  } catch {}
  $rd = Pont-LecteurPdf
  foreach ($j in $jobs) {
    if ($null -eq $j) { continue }
    $id = [string]$j.id
    if ($id -notmatch '^[\w\-]+$') { continue }
    $fait = Join-Path $dir ($id + '.fait')
    if (Test-Path $fait) { Impression-Etat $id 'IMPRIME (deja fait avant)'; continue }
    try {
      $b = (Client).DownloadData($SERVEUR + '/api/pont/impression-pdf?id=' + $id)
      if ((Sha $b) -ne [string]$j.sha) { Log ('ERREUR impression ' + $id + ' : PDF abime au telechargement, nouvel essai plus tard'); continue }
      $nom = ([string]$j.nom) -replace '[^\w\-. ()]', '_'
      if ($nom -notmatch '\.pdf$') { $nom = $nom + '.pdf' }
      $f = Join-Path $dir ($id + '_' + $nom)
      [IO.File]::WriteAllBytes($f, $b)
      $copies = [int]$j.copies; if ($copies -lt 1) { $copies = 1 }; if ($copies -gt 5) { $copies = 5 }
      for ($c = 1; $c -le $copies; $c++) {
        if ($rd) { Start-Process -FilePath $rd -ArgumentList @('/n', '/t', ('"' + $f + '"'), ('"' + $pn + '"')) -WindowStyle Minimized }
        else { Start-Process -FilePath $f -Verb PrintTo -ArgumentList ('"' + $pn + '"') -WindowStyle Minimized }
        Start-Sleep -Seconds 8
      }
      Set-Content -Path $fait -Value (Get-Date).ToString('yyyy-MM-dd HH:mm:ss') -Encoding UTF8
      Log ('Imprime sur la Brother : ' + $nom + ' (' + $copies + ' fois)')
      Impression-Etat $id ('IMPRIME sur ' + $pn)
    } catch {
      Log ('ERREUR impression ' + $id + ' : ' + $_.Exception.Message)
      try { Impression-Etat $id ('ERREUR : ' + $_.Exception.Message) } catch {}
    }
  }
  # Menage : PDF imprimes gardes 7 jours sur l'ordinateur
  Get-ChildItem -Path $dir -File -ErrorAction SilentlyContinue | Where-Object { $_.LastWriteTime -lt (Get-Date).AddDays(-7) } | Remove-Item -Force -ErrorAction SilentlyContinue
}

Log ('Pont demarre (version ' + $VERSION + ')')
$tour = 0; $erreurs = 0
$moi = $MyInvocation.MyCommand.Path; $maDate = (Get-Item $moi).LastWriteTime
while ($true) {
  try {
    Commandes
    if ($tour % 6 -eq 0) {
      $ok = Menu-Local-OK
      if (-not $ok) { Reparer-Menu-Local; $ok = Menu-Local-OK }
      if ($ok) { Carte }
      Etat $ok
    }
    if ($tour % 60 -eq 3 -and $env:COEUR_FOND -ne '1') { try { Arrivees } catch { Log ('ERREUR arrivees : ' + $_.Exception.Message) } }
    if ($tour % 1440 -eq 9) { try { Gmx } catch { Log ('ERREUR GMX : ' + $_.Exception.Message) } }
    if ($tour % 120 -eq 5) { try { Gmx-Compte } catch { Log ('ERREUR compte GMX : ' + $_.Exception.Message) } }
    if ($tour % 6 -eq 2) { try { Gmx-Chercher } catch { Log ('ERREUR recherche GMX : ' + $_.Exception.Message) } }
    if ($tour % 6 -eq 3) { try { Fichier-Envoyer } catch { Log ('ERREUR fichier demande : ' + $_.Exception.Message) } }
    if ($tour % 6 -eq 4) { try { Copier-Pdf } catch { Log ('ERREUR copie PDF : ' + $_.Exception.Message) } }
    if ($tour % 720 -eq 6) { $script:codesEnvoye = '' }   # nouvelles au Coeur au moins une fois par heure
    if ($tour % 10 -eq 7) { try { Codes-Rapport } catch { Log ('ERREUR codes chambres : ' + $_.Exception.Message) } }
    if ($tour % 12 -eq 1) { try { Codes-Ordre } catch { Log ('ERREUR ordre robot des codes : ' + $_.Exception.Message) } }
    if ($tour % 6 -eq 1) { try { Codes-Lus } catch { Log ('ERREUR codes lus : ' + $_.Exception.Message) } }
    if ($tour % 6 -eq 5) { try { Diag-LM } catch { Log ('ERREUR diagnostic LM : ' + $_.Exception.Message) } }
    if ($tour % 120 -eq 11) { try { Extras-Page } catch { Log ('ERREUR nuits en plus : ' + $_.Exception.Message) } }
    if ($tour % 6 -eq 3) { try { Impressions } catch { Log ('ERREUR imprimante Rocade : ' + $_.Exception.Message) } }
    if ($tour % 12 -eq 8) { try { Envois-Serveur } catch { Log ('ERREUR envois du Coeur : ' + $_.Exception.Message) } }
    if ($erreurs -gt 0) { Log 'Serveur de nouveau joignable.' }
    $erreurs = 0
  } catch {
    $erreurs++
    if ($erreurs -eq 1 -or $erreurs % 60 -eq 0) { Log ('ERREUR : ' + $_.Exception.Message) }
  }
  $tour++
  Start-Sleep -Seconds 5
  # Nouvelle version installee : on s'arrete, le gardien relance la nouvelle dans les 30 secondes
  try { if ((Get-Item $moi).LastWriteTime -ne $maDate) { Log 'Nouvelle version du pont : redemarrage'; $mutex.ReleaseMutex(); exit 0 } } catch {}
}
