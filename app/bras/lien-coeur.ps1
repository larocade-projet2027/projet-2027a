# Projet 2027 - Lien direct entre les pages Accueil des ordinateurs, par le Coeur (24/12/2026, demande d'Ivo : 5 secondes).
# Chaque seconde : si un commentaire ou une reservation manuelle a change ici -> envoye au Coeur ; s'il y a du nouveau
# au Coeur -> depose dans data\lien-recu.json, repris par accueil.ps1 (seul programme qui ecrit les fichiers de la page).
# Programme a part : si internet coupe, la page ne se fige pas. Lance par le gardien, ou par coeur-fond si la session est fermee.
$ErrorActionPreference = 'Stop'
$VERSION = '2026-12-25a'
$SERVEUR = 'https://200-234-73-222.sslip.io'
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$data = Join-Path $root 'data'
$logFile = Join-Path $data 'lien-coeur.log'
$recu = Join-Path $data 'lien-recu.json'
$pc = ([string]$env:COMPUTERNAME).ToUpper()
$utf8 = New-Object Text.UTF8Encoding($false)
$moi = $MyInvocation.MyCommand.Path; $maDate = (Get-Item $moi).LastWriteTime
function Log($m) {
  try {
    if ((Test-Path $logFile) -and (Get-Item $logFile).Length -gt 1MB) { Move-Item $logFile ($logFile + '.ancien') -Force }
    Add-Content -Path $logFile -Value ('{0:yyyy-MM-dd HH:mm:ss} {1}' -f (Get-Date), $m) -Encoding UTF8
  } catch {}
}
$mutex = New-Object System.Threading.Mutex($false, 'Local\Projet2027Lien')
try { if (-not $mutex.WaitOne(0)) { exit 0 } } catch [System.Threading.AbandonedMutexException] {}
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

$syncDebut = [DateTime]'2026-12-24T09:30:00'
$fichiers = @{
  rocade   = @{ com = 'accueil-commentaires.json'; man = 'reservations-manuelles.json'; maitre = 'DESKTOP-K6P91AR' }
  metairie = @{ com = 'accueil-commentaires-metairie.json'; man = 'reservations-manuelles-metairie.json'; maitre = 'HOTELMETAIRIE' }
}
# Cle de cet ordinateur : celle du pont (Pamiers) ou de l'imprimante (La Metairie) ; deja connues du Coeur
function Entetes {
  $h = @{ 'X-Poste' = $pc }
  $p = Join-Path $root 'pont-cle.txt'; $i = Join-Path $data 'imprimante-cle.txt'
  if ($pc -eq 'DESKTOP-K6P91AR' -and (Test-Path $p)) { $h['X-Cle-Pont'] = ([IO.File]::ReadAllText($p)).Trim() }
  elseif (Test-Path $i) { $h['X-Cle'] = ([IO.File]::ReadAllText($i)).Trim() }
  else { return $null }
  return $h
}
# Ordinateur jamais inscrit : il cree sa cle (la meme que pour l'imprimante) et s'inscrit une fois aupres du Coeur
function Inscrire {
  if ($pc -eq 'DESKTOP-K6P91AR') { return }
  $i = Join-Path $data 'imprimante-cle.txt'
  if (-not (Test-Path $i)) {
    $o = New-Object byte[] 32; ([Security.Cryptography.RandomNumberGenerator]::Create()).GetBytes($o)
    [IO.File]::WriteAllText($i, (($o | ForEach-Object { $_.ToString('x2') }) -join ''), $utf8)
  }
  try {
    $w = New-Object Net.WebClient; $w.Headers.Add('X-Poste', $pc); $w.Headers.Add('X-Cle', ([IO.File]::ReadAllText($i)).Trim()); $w.Headers.Add('Content-Type', 'application/json')
    Log ('Inscription aupres du Coeur : ' + $utf8.GetString($w.UploadData($SERVEUR + '/api/imprimante/inscription', 'POST', $utf8.GetBytes('{}'))))
  } catch { Log ('ERREUR inscription : ' + $_.Exception.Message) }
}
function Date-De($v) {
  if ([string]$v.m -match '^\d{18}$') { return (New-Object DateTime([long]$v.m)) }
  $d = [DateTime]::MinValue
  [void][DateTime]::TryParseExact([string]$v.d, 'dd/MM/yyyy HH:mm', [Globalization.CultureInfo]::InvariantCulture, [Globalization.DateTimeStyles]::None, [ref]$d)
  return $d
}
function Signature {
  $s = ''
  foreach ($k in $fichiers.Keys) { foreach ($t in @('com', 'man')) { $f = Join-Path $data $fichiers[$k][$t]; if (Test-Path $f) { $i = Get-Item $f; $s += ('{0}{1}:{2}:{3};' -f $k, $t, $i.LastWriteTimeUtc.Ticks, $i.Length) } } }
  return $s
}
# Contenu a envoyer. Avant le 24/12 09:30, seuls les commentaires de l'ordinateur de l'hotel lui-meme comptent.
function Contenu {
  $locaux = @(); $fl = Join-Path $data 'lien-locaux.txt'; if (Test-Path $fl) { $locaux = @(Get-Content $fl -Encoding UTF8) }
  $jour = (Get-Date).AddDays(-1).ToString('yyyy-MM-dd')
  $r = @{}
  foreach ($k in $fichiers.Keys) {
    $com = @{}; $man = @()
    $f = Join-Path $data $fichiers[$k].com
    if (Test-Path $f) {
      $j = [IO.File]::ReadAllText($f, $utf8) | ConvertFrom-Json
      foreach ($p in $j.PSObject.Properties) {
        if ($locaux -contains ($k + ':' + $p.Name)) { continue }
        if ($pc -ne $fichiers[$k].maitre -and (Date-De $p.Value) -lt $syncDebut) { continue }
        $com[$p.Name] = $p.Value
      }
    }
    $f = Join-Path $data $fichiers[$k].man
    if (Test-Path $f) {
      $j = [IO.File]::ReadAllText($f, $utf8) | ConvertFrom-Json
      foreach ($m in @($j)) { if ($m -and [string]$m.depart -ge $jour -and $locaux -notcontains ($k + ':' + [string]$m.id)) { $man += $m } }
    }
    $r[$k] = @{ com = $com; man = @($man) }
  }
  return $r
}
Log ('Lien demarre (version ' + $VERSION + ')')
Inscrire
$v = 0; $envoye = ''; $err = 0
while ($true) {
  $attente = 1
  try {
    $h = Entetes
    if (-not $h) { $attente = 60; throw 'cle de cet ordinateur absente' }
    # accueil.ps1 doit avoir donne ses numeros a lui aux anciennes reservations manuelles (une fois)
    if (-not (Test-Path (Join-Path $data 'lien-pret.txt'))) { $attente = 5; throw 'la page Accueil n''est pas encore prete' }
    $sig = Signature
    $corps = @{ v = $v }
    if ($sig -ne $envoye) { $corps.hotels = Contenu }
    $req = [Net.HttpWebRequest]::Create($SERVEUR + '/api/page/echange')
    $req.Method = 'POST'; $req.ContentType = 'application/json; charset=utf-8'; $req.Timeout = 15000; $req.ReadWriteTimeout = 15000
    foreach ($n in $h.Keys) { $req.Headers.Add($n, $h[$n]) }
    $b = $utf8.GetBytes((ConvertTo-Json -InputObject $corps -Depth 6 -Compress))
    $s = $req.GetRequestStream(); $s.Write($b, 0, $b.Length); $s.Close()
    $rep = $req.GetResponse()
    try { $txt = (New-Object IO.StreamReader($rep.GetResponseStream(), [Text.Encoding]::UTF8)).ReadToEnd() } finally { $rep.Close() }
    $o = $txt | ConvertFrom-Json
    $envoye = $sig
    if ($o.hotels) {
      [IO.File]::WriteAllText($recu + '.tmp', $txt, $utf8)
      Move-Item ($recu + '.tmp') $recu -Force
    }
    $v = [long]$o.v
    if ($err -ge 5) { Log 'Coeur de nouveau joignable.' }
    $err = 0
  } catch {
    $err++
    if ($err -eq 5 -or $err % 600 -eq 0) { Log ('ERREUR : ' + $_.Exception.Message) }
    # 25/12/2026 : le Coeur ne reconnait plus la cle (403) : on se reinscrit (toutes les 10 min au plus)
    if ([string]$_.Exception.Message -match '403' -and ((-not $script:reinscrit) -or ((Get-Date) - $script:reinscrit).TotalMinutes -ge 10)) { $script:reinscrit = Get-Date; Inscrire }
    if ($err -ge 5 -and $attente -lt 10) { $attente = 10 }
  }
  Start-Sleep -Seconds $attente
  try { if ((Get-Item $moi).LastWriteTime -ne $maDate) { Log 'Nouvelle version : redemarrage'; exit 0 } } catch {}
}
