# Robot des codes des chambres - Hôtel La Rocade (Lock Manager 6.1)
# Lancé par le gardien (accueil-gardien.ps1) chaque LUNDI et VENDREDI à partir de 9 h (28/12/2026 : tout imprimé avant 10 h), ou à la demande
# (fichier data\codes-robot-maintenant.txt : vide = toutes les chambres ; "139 142" = seulement ces chambres ;
#  "LIRE 142 147" = LECTURE SEULE des codes de ces chambres, meme faits a la main (24/12/2026), pour les SMS du Coeur ;
#  "ESSAI 100" = essai sur la chambre 100, du jour au lendemain, sans impression).
# Il crée les codes dans Lock Manager (fenêtre Temporary Guest Code, JAMAIS agrandie), vérifie chaque chambre
# et les dates avant de valider, imprime les feuilles, envoie les codes par e-mail à Ivo et écrit
# data\codes-chambres.json (lu par le pont -> alerte du serveur).
# Ne tape jamais de mot de passe, n'annule jamais un code, ne touche jamais aux bungalows.
$ErrorActionPreference = 'Stop'
$VERSION = '2026-12-28c'
$root = 'C:\CommandeQR'
$data = Join-Path $root 'data'
$logFile = Join-Path $data 'codes-robot.log'
$etatFile = Join-Path $data 'codes-robot-dernier.txt'
$imgDir = Join-Path $data 'codes-images'
$utf8 = New-Object Text.UTF8Encoding($false)
$LM_EXE = 'C:\Program Files (x86)\Schulte-Schlagbaum AG\Lock Manager 6.1\LockManager6.exe'

function Log($m) {
  try {
    if ((Test-Path $logFile) -and (Get-Item $logFile).Length -gt 2MB) { Move-Item $logFile ($logFile + '.ancien') -Force }
    Add-Content -Path $logFile -Value ("{0:yyyy-MM-dd HH:mm:ss} {1}" -f (Get-Date), $m) -Encoding UTF8
  } catch {}
}

$mutex = New-Object System.Threading.Mutex($false, 'Local\CodesRobotRocade')
if (-not $mutex.WaitOne(0)) { exit 0 }

Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing
Add-Type @"
using System;
using System.Text;
using System.Collections.Generic;
using System.Runtime.InteropServices;
public class W32 {
  [DllImport("user32.dll")] public static extern bool SetProcessDPIAware();
  [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr h);
  [DllImport("user32.dll")] public static extern IntPtr GetForegroundWindow();
  [DllImport("user32.dll")] public static extern bool BringWindowToTop(IntPtr h);
  [DllImport("user32.dll")] public static extern bool AttachThreadInput(uint a, uint b, bool f);
  [DllImport("kernel32.dll")] public static extern uint GetCurrentThreadId();
  [DllImport("user32.dll")] public static extern uint GetWindowThreadProcessId(IntPtr h, IntPtr p);
  public static bool Forcer(IntPtr h) {
    IntPtr fg = GetForegroundWindow();
    uint t1 = GetWindowThreadProcessId(fg, IntPtr.Zero), t2 = GetCurrentThreadId(), t3 = GetWindowThreadProcessId(h, IntPtr.Zero);
    AttachThreadInput(t2, t1, true); AttachThreadInput(t3, t1, true);
    BringWindowToTop(h); SetForegroundWindow(h);
    AttachThreadInput(t2, t1, false); AttachThreadInput(t3, t1, false);
    return GetForegroundWindow() == h;
  }
  [DllImport("user32.dll")] public static extern bool ShowWindow(IntPtr h, int c);
  [DllImport("user32.dll")] public static extern bool IsIconic(IntPtr h);
  [DllImport("user32.dll")] public static extern bool IsZoomed(IntPtr h);
  [DllImport("user32.dll")] public static extern bool IsWindowVisible(IntPtr h);
  [DllImport("user32.dll")] public static extern bool SetCursorPos(int x, int y);
  [DllImport("user32.dll")] public static extern void mouse_event(uint f, int dx, int dy, uint d, IntPtr e);
  [DllImport("user32.dll")] public static extern void keybd_event(byte vk, byte sc, uint f, IntPtr e);
  [DllImport("user32.dll")] public static extern bool PostMessage(IntPtr h, uint m, IntPtr w, IntPtr l);
  [DllImport("user32.dll")] public static extern int GetSystemMetrics(int i);
  [StructLayout(LayoutKind.Sequential)] public struct LASTINPUTINFO { public uint cbSize; public uint dwTime; }
  [DllImport("user32.dll")] public static extern bool GetLastInputInfo(ref LASTINPUTINFO l);
  public static int SecondesSansSouris() { LASTINPUTINFO l = new LASTINPUTINFO(); l.cbSize = 8; if (!GetLastInputInfo(ref l)) return 0; return (int)((uint)(unchecked((uint)Environment.TickCount) - l.dwTime) / 1000); }

  [DllImport("user32.dll", CharSet=CharSet.Unicode)] public static extern int SendMessage(IntPtr h, uint m, int w, StringBuilder l);
  [DllImport("user32.dll", CharSet=CharSet.Unicode)] public static extern int GetWindowText(IntPtr h, StringBuilder s, int n);
  [DllImport("user32.dll", CharSet=CharSet.Unicode)] public static extern int GetClassName(IntPtr h, StringBuilder s, int n);
  [DllImport("user32.dll")] public static extern uint GetWindowThreadProcessId(IntPtr h, out uint pid);
  [StructLayout(LayoutKind.Sequential)] public struct RECT { public int Left, Top, Right, Bottom; }
  [DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr h, out RECT r);
  [DllImport("dwmapi.dll")] public static extern int DwmGetWindowAttribute(IntPtr h, int a, out RECT r, int size);
  public static RECT Visible(IntPtr h) { RECT r; if (DwmGetWindowAttribute(h, 9, out r, Marshal.SizeOf(typeof(RECT))) != 0) GetWindowRect(h, out r); return r; }
  public delegate bool EnumProc(IntPtr h, IntPtr p);
  [DllImport("user32.dll")] public static extern bool EnumWindows(EnumProc f, IntPtr p);
  [DllImport("user32.dll")] public static extern bool EnumChildWindows(IntPtr parent, EnumProc f, IntPtr p);
  public static string Title(IntPtr h) { var s = new StringBuilder(512); GetWindowText(h, s, 512); return s.ToString(); }
  public static string Cls(IntPtr h) { var s = new StringBuilder(256); GetClassName(h, s, 256); return s.ToString(); }
  public static string Text(IntPtr h) { var s = new StringBuilder(1024); SendMessage(h, 0x000D, 1024, s); return s.ToString(); }
  public static List<IntPtr> TopWindows() { var l = new List<IntPtr>(); EnumWindows((h, p) => { if (IsWindowVisible(h)) l.Add(h); return true; }, IntPtr.Zero); return l; }
  public static List<IntPtr> Children(IntPtr parent) { var l = new List<IntPtr>(); EnumChildWindows(parent, (h, p) => { l.Add(h); return true; }, IntPtr.Zero); return l; }
  public static uint Pid(IntPtr h) { uint p; GetWindowThreadProcessId(h, out p); return p; }
}
"@
[void][W32]::SetProcessDPIAware()
# ---------- Lecture EXACTE des chiffres (24/12/2026) ----------
# Lock Manager dessine toujours chaque chiffre avec les memes points : on compare la forme exacte (empreinte), jamais d'a-peu-pres.
Add-Type @"
using System;
using System.Text;
using System.Collections.Generic;
using System.Security.Cryptography;
public class Formes {
  static bool Sombre(int c) { return ((c >> 16) & 255) + ((c >> 8) & 255) + (c & 255) < 384; }
  public static string[] Lire(int[] px, int w, int x0, int x1, int y0, int y1, int hautMin) {
    List<string> res = new List<string>(); int debut = -1;
    for (int x = x0; x <= x1; x++) {
      bool noir = false;
      if (x < x1) for (int y = y0; y < y1 && !noir; y++) noir = Sombre(px[y * w + x]);
      if (noir && debut < 0) debut = x;
      if (!noir && debut >= 0) {
        int haut = -1, bas = -1;
        for (int y = y0; y < y1; y++) for (int i = debut; i < x; i++) if (Sombre(px[y * w + i])) { if (haut < 0) haut = y; bas = y; }
        if (bas - haut + 1 >= hautMin) {
          StringBuilder sb = new StringBuilder();
          for (int y = haut; y <= bas; y++) { if (y > haut) sb.Append('|'); for (int i = debut; i < x; i++) sb.Append(Sombre(px[y * w + i]) ? '1' : '0'); }
          byte[] h = MD5.Create().ComputeHash(Encoding.ASCII.GetBytes(sb.ToString()));
          res.Add(BitConverter.ToString(h).Replace("-", "").ToLowerInvariant().Substring(0, 12));
        }
        debut = -1;
      }
    }
    return res.ToArray();
  }
}
"@
$FORMES_CODE = @{ '264fe7c659e1' = '0'; 'ee19ac11dc64' = '1'; '92c919763207' = '2'; 'f10c58cf7eaa' = '3'; '1a3da0f62bc4' = '4'; '7262d9b644a8' = '5'; 'a4c44ed702a1' = '6'; 'b023e51c7570' = '7'; 'bb63dc5bb878' = '8'; 'e7bb7316e225' = '9' }
$FORMES_NUM = @{ 'c62c901ced77' = '0'; 'f7ee97cb73a8' = '1'; 'f383d6041e9b' = '2'; '3f84fd006c6d' = '3'; 'bfb96ae2d01f' = '4'; 'd57f42f9668d' = '5'; '9ee0c31235a5' = '6'; 'ef07f997d75f' = '7'; '239330a97512' = '8'; 'dbe0299509c3' = '9' }
$FORMES_LISTE = @{ 'c4ca4238a0b9' = '.'; '585fda37305e' = '0'; '4ab46668f8ad' = '1'; '84be7ed50093' = '2'; 'cdf3984d8d40' = '3'; '55b953d04bbd' = '4'; 'c9716f4c687a' = '5'; '1d7dd6be95c3' = '6'; '77b8c8236c88' = '7'; 'cf3eda15c150' = '8'; 'a0aa705d9111' = '9'; '72161e0b14d1' = ':' }
function Traduire($formes, $table, [int]$n) {
  # Exactement n chiffres, tous reconnus, sinon rien
  if (@($formes).Count -ne $n) { return '' }
  $t = ''; foreach ($f in @($formes)) { if (-not $table.ContainsKey($f)) { return '' }; $t += $table[$f] }
  return $t
}

# ---------- Outils ----------
$script:S = 1.0   # échelle : pixels réels / pixels de la capture de référence (1456 de large)
function Init-Echelle { $script:S = [W32]::GetSystemMetrics(0) / 1456.0; Log ('Ecran ' + [W32]::GetSystemMetrics(0) + 'x' + [W32]::GetSystemMetrics(1) + ' echelle ' + [Math]::Round($script:S, 4)) }
function P([double]$v) { return [int][Math]::Round($v * $script:S) }
function Rect($h) { return [W32]::Visible($h) }   # bords visibles (sans la marge invisible de Windows 10)
function Pause([int]$ms) { Start-Sleep -Milliseconds $ms }
function Move-To([int]$x, [int]$y) { [void][W32]::SetCursorPos($x, $y); Pause 60 }
$script:lmIds = @()
function Garde {
  # Avant chaque clic ou touche : la fenêtre active doit être Lock Manager, sinon on la remet ; si impossible on arrête tout de suite
  $script:lmIds = @(Get-Process -Name LockManager6 -ErrorAction SilentlyContinue | ForEach-Object { [uint32]$_.Id })
  $fg = [W32]::GetForegroundWindow()
  if ($script:lmIds -contains [W32]::Pid($fg)) { return }
  Log ('Une autre fenetre est passee devant : "' + [W32]::Title($fg) + '" -> on remet Lock Manager')
  $cible = $script:tgc; $dlg = @(Fenetres-LM | Where-Object { $_.titre -like '*servation invit*' }) | Select-Object -First 1; if ($dlg) { $cible = $dlg.h }
  if ($cible -eq [IntPtr]::Zero -or -not (Premier-Plan $cible)) { throw 'Lock Manager n''est plus au premier plan (quelqu''un utilise l''ordinateur ?) : arret par securite' }
  Pause 500
}
function Clic([int]$x, [int]$y) { Garde; Move-To $x $y; [W32]::mouse_event(2, 0, 0, 0, [IntPtr]::Zero); Pause 60; [W32]::mouse_event(4, 0, 0, 0, [IntPtr]::Zero); Pause 250 }
function DoubleClic([int]$x, [int]$y) { Garde; Move-To $x $y; for ($i = 0; $i -lt 2; $i++) { [W32]::mouse_event(2, 0, 0, 0, [IntPtr]::Zero); Pause 40; [W32]::mouse_event(4, 0, 0, 0, [IntPtr]::Zero); Pause 60 }; Pause 250 }
function ClicDroit([int]$x, [int]$y) { Garde; Move-To $x $y; [W32]::mouse_event(8, 0, 0, 0, [IntPtr]::Zero); Pause 60; [W32]::mouse_event(16, 0, 0, 0, [IntPtr]::Zero); Pause 300 }
function Glisser([int]$x1, [int]$x2, [int]$y) {
  Garde; Move-To $x1 $y; Pause 150
  [W32]::mouse_event(2, 0, 0, 0, [IntPtr]::Zero); Pause 150
  for ($k = 1; $k -le 6; $k++) { Move-To ([int]($x1 + ($x2 - $x1) * $k / 6)) $y; Pause 90 }
  Pause 150; [W32]::mouse_event(4, 0, 0, 0, [IntPtr]::Zero); Pause 600
}
function Touches($t) { Garde; [System.Windows.Forms.SendKeys]::SendWait($t); Pause 200 }
function Premier-Plan($h) {
  for ($i = 1; $i -le 6; $i++) {
    if ([W32]::IsIconic($h)) { [void][W32]::ShowWindow($h, 9); Pause 800 }
    [W32]::keybd_event(0x12, 0, 0, [IntPtr]::Zero); [W32]::keybd_event(0x12, 0, 2, [IntPtr]::Zero)   # Alt : autorise SetForegroundWindow
    [void][W32]::SetForegroundWindow($h); Pause 500
    if ([W32]::GetForegroundWindow() -eq $h) { return $true }
    if ([W32]::Forcer($h)) { Pause 300; return $true }
    if ($i -eq 3) { [void][W32]::ShowWindow($h, 6); Pause 800; [void][W32]::ShowWindow($h, 9); Pause 1200 }   # réduire puis rouvrir
    Start-Sleep -Seconds 2
  }
  $fg = [W32]::GetForegroundWindow(); Log ('Premier plan impossible ; fenetre active = "' + [W32]::Title($fg) + '" (' + [W32]::Cls($fg) + ')' + $(if (Get-Process -Name LogonUI -ErrorAction SilentlyContinue) { ' ; ecran verrouille' } else { '' }))
  return $false
}
function Fenetres-LM {
  $ids = @(Get-Process -Name LockManager6 -ErrorAction SilentlyContinue | ForEach-Object { [uint32]$_.Id })
  $l = @()
  foreach ($h in [W32]::TopWindows()) { if ($ids -contains [W32]::Pid($h)) { $l += [pscustomobject]@{ h = $h; titre = [W32]::Title($h); classe = [W32]::Cls($h) } } }
  return $l
}
function Trouver([string]$motif, [int]$attente = 8000) {
  $fin = (Get-Date).AddMilliseconds($attente)
  do {
    $f = @(Fenetres-LM | Where-Object { $_.titre -like $motif }) | Select-Object -First 1
    if ($f) { return $f.h }
    Pause 300
  } while ((Get-Date) -lt $fin)
  return [IntPtr]::Zero
}
function Capture([int]$x, [int]$y, [int]$w, [int]$h) {
  $b = New-Object Drawing.Bitmap($w, $h)
  $g = [Drawing.Graphics]::FromImage($b); $g.CopyFromScreen($x, $y, 0, 0, (New-Object Drawing.Size($w, $h))); $g.Dispose()
  return $b
}
function Pixels-Sombres([int]$cx, [int]$cy, [int]$rx, [int]$ry) {
  # Compte les traces d'un code dans la case : texte noir, bord rouge, ou texte blanc sur case bleue (case sélectionnée)
  $b = Capture ($cx - $rx) ($cy - $ry) (2 * $rx + 1) (2 * $ry + 1); $n = 0; $bleu = 0; $blancs = 0
  for ($i = 0; $i -lt $b.Width; $i++) { for ($j = 0; $j -lt $b.Height; $j++) {
    $c = $b.GetPixel($i, $j)
    if (($c.R + $c.G + $c.B) -lt 300 -and $c.B -lt 150) { $n++ }
    elseif ($c.R -gt 180 -and $c.G -lt 110 -and $c.B -lt 110) { $n++ }
    elseif ($c.B -gt 170 -and $c.R -lt 90) { $bleu++ }
    elseif (($c.R + $c.G + $c.B) -gt 690) { $blancs++ }
  } }
  $aire = $b.Width * $b.Height; $b.Dispose()
  if ($bleu -gt ($aire / 3) -and $blancs -ge 4) { $n += $blancs }
  return $n
}
function Est-Jaune([int]$x, [int]$y) { $b = Capture $x $y 1 1; $c = $b.GetPixel(0, 0); $b.Dispose(); $script:dernierJaune = ('' + $c.R + ',' + $c.G + ',' + $c.B); return ($c.R -gt 230 -and $c.G -gt 230 -and ($c.R - $c.B) -ge 12) }   # jaune pâle de la fiche du code

# ---------- Lecture du texte à l'écran (OCR intégré à Windows) ----------
$script:ocrOk = $false
try {
  Add-Type -AssemblyName System.Runtime.WindowsRuntime
  $script:asTaskG = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object { $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' })[0]
  [void][Windows.Storage.StorageFile,Windows.Storage,ContentType=WindowsRuntime]
  [void][Windows.Media.Ocr.OcrEngine,Windows.Foundation,ContentType=WindowsRuntime]
  [void][Windows.Graphics.Imaging.BitmapDecoder,Windows.Graphics,ContentType=WindowsRuntime]
  $script:ocrOk = $true
} catch { Log ('OCR indisponible : ' + $_.Exception.Message) }
function Attendre-WinRT($op, [Type]$t) { $task = $script:asTaskG.MakeGenericMethod($t).Invoke($null, @($op)); [void]$task.Wait(-1); return $task.Result }
function Lire-Image([Drawing.Bitmap]$bmp) {
  if (-not $script:ocrOk) { return '' }
  try {
    $big = New-Object Drawing.Bitmap(($bmp.Width * 3), ($bmp.Height * 3))
    $g = [Drawing.Graphics]::FromImage($big); $g.InterpolationMode = 'HighQualityBicubic'; $g.DrawImage($bmp, 0, 0, $big.Width, $big.Height); $g.Dispose()
    $f = Join-Path $env:TEMP ('ocr-' + [guid]::NewGuid().ToString('N') + '.png'); $big.Save($f, [Drawing.Imaging.ImageFormat]::Png); $big.Dispose()
    $sf = Attendre-WinRT ([Windows.Storage.StorageFile]::GetFileFromPathAsync($f)) ([Windows.Storage.StorageFile])
    $st = Attendre-WinRT ($sf.OpenAsync([Windows.Storage.FileAccessMode]::Read)) ([Windows.Storage.Streams.IRandomAccessStream])
    $dec = Attendre-WinRT ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($st)) ([Windows.Graphics.Imaging.BitmapDecoder])
    $sb = Attendre-WinRT ($dec.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap])
    $eng = [Windows.Media.Ocr.OcrEngine]::TryCreateFromUserProfileLanguages()
    $res = Attendre-WinRT ($eng.RecognizeAsync($sb)) ([Windows.Media.Ocr.OcrResult])
    $st.Dispose(); Remove-Item $f -Force -ErrorAction SilentlyContinue
    return [string]$res.Text
  } catch { Log ('OCR erreur : ' + $_.Exception.Message); return '' }
}
$script:zoomOcr = 3
function Lire-Lignes([Drawing.Bitmap]$bmp, [switch]$Mots) {
  # Renvoie les lignes lues avec leur position verticale (en pixels de l'image d'origine)
  $out = @()
  if (-not $script:ocrOk) { return $out }
  try {
    $big = New-Object Drawing.Bitmap(($bmp.Width * $script:zoomOcr), ($bmp.Height * $script:zoomOcr))
    $g = [Drawing.Graphics]::FromImage($big); $g.InterpolationMode = 'HighQualityBicubic'; $g.DrawImage($bmp, 0, 0, $big.Width, $big.Height); $g.Dispose()
    $f = Join-Path $env:TEMP ('ocr-' + [guid]::NewGuid().ToString('N') + '.png'); $big.Save($f, [Drawing.Imaging.ImageFormat]::Png); $big.Dispose()
    $sf = Attendre-WinRT ([Windows.Storage.StorageFile]::GetFileFromPathAsync($f)) ([Windows.Storage.StorageFile])
    $st = Attendre-WinRT ($sf.OpenAsync([Windows.Storage.FileAccessMode]::Read)) ([Windows.Storage.Streams.IRandomAccessStream])
    $dec = Attendre-WinRT ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($st)) ([Windows.Graphics.Imaging.BitmapDecoder])
    $sb = Attendre-WinRT ($dec.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap])
    $eng = [Windows.Media.Ocr.OcrEngine]::TryCreateFromUserProfileLanguages()
    $res = Attendre-WinRT ($eng.RecognizeAsync($sb)) ([Windows.Media.Ocr.OcrResult])
    foreach ($l in @($res.Lines)) {
      $mm = @($l.Words); if (-not $mm.Count) { continue }
      if ($Mots) {
        foreach ($w in $mm) { $br = $w.BoundingRect; $out += [pscustomobject]@{ texte = [string]$w.Text; y = [int](([double]$br.Y + [double]$br.Height / 2.0) / $script:zoomOcr) } }
      } else {
        $br = $mm[0].BoundingRect; $yy = [double]$br.Y; $hh = [double]$br.Height
        $out += [pscustomobject]@{ texte = [string]$l.Text; y = [int](($yy + $hh / 2.0) / $script:zoomOcr) }
      }
    }
    $st.Dispose(); Remove-Item $f -Force -ErrorAction SilentlyContinue
  } catch { Log ('OCR lignes erreur : ' + $_.Exception.Message) }
  return $out
}
function Lire-Fiche {
  # Fiche jaune ouverte -> numero de chambre et code, lus par la forme exacte des chiffres ('' si un seul doute)
  $b = Capture (TX 130) (TY 65) (P 390) (P 250)
  try {
    $w = $b.Width; $h = $b.Height; $px = New-Object 'int[]' ($w * $h)
    $d = $b.LockBits((New-Object Drawing.Rectangle(0, 0, $w, $h)), [Drawing.Imaging.ImageLockMode]::ReadOnly, [Drawing.Imaging.PixelFormat]::Format32bppRgb)
    [Runtime.InteropServices.Marshal]::Copy($d.Scan0, $px, 0, $px.Length); $b.UnlockBits($d)
    $k = $script:S / 1.3187
    $f = { param($x0, $x1, $y0, $y1) return [Formes]::Lire($px, $w, [int]($x0 * $k), [Math]::Min($w, [int]($x1 * $k)), [int]($y0 * $k), [Math]::Min($h, [int]($y1 * $k)), [int](14 * $k)) }
    return @{ code = (Traduire (& $f 316 452 192 232) $FORMES_CODE 4); chambre = (Traduire (& $f 415 478 36 72) $FORMES_NUM 3) }
  } finally { $b.Dispose() }
}
function Chiffres([string]$t) { return (($t.ToCharArray() | Where-Object { $_ -match '[0-9]' }) -join '') }

# ---------- Positions (mesurées sur la capture de référence 1456 px, fenêtre TGC en 405,205) ----------
$TGC_X = 405; $TGC_Y = 205
$OFF_OK = @(615, 47); $OFF_CHAMBRE = @(613, 86); $OFF_HAUT = @(184, 87); $OFF_BAS = @(182, 360)
$OFF_LIGNE0 = 143; $PAS_LIGNE = 19
$OFF_AUJ_X = 315.0; $LARG_JOUR = 54.5        # centre de la colonne d'aujourd'hui (3e colonne) dans la fenêtre TGC
$OFF_IMPRIMER = @(168, 247); $OFF_FERMER_JAUNE = @(465, 265); $OFF_JAUNE_TEST = @(155, 195)
$DLG_X = 500; $DLG_Y = 167
$OFF_PRENOM = @(327, 191); $OFF_NOM = @(327, 216); $OFF_CHECKIN = @(334, 418); $OFF_ANNULER = @(416, 418)
# Ordre des lignes dans la fenêtre TGC (une « page » = 10 lignes ; la dernière page commence à la ligne 29)
$LIGNES = @('139','140','141','142','143','144','145','146','147','148','149','150','151','153','154','155','156','157','101','102','103','104','SANDRA','CB1','CB2','CB3','CB4','161','162','163','164','165','166','167','100','101BAS','105','106')
$CHAMBRES = @('139','140','141','142','143','144','145','146','147','148','149','150','151','153','154','155','156','157','101','102','103','104','105','106')

$script:tgc = [IntPtr]::Zero; $script:RectTGC = $null
function TX([double]$o) { return $script:RectTGC.Left + (P $o) }
function TY([double]$o) { return $script:RectTGC.Top + (P $o) }

function Fermer-Genants {
  foreach ($f in @(Fenetres-LM | Where-Object { $_.classe -eq '#32770' })) {
    Log ('Message Lock Manager ferme : ' + $f.titre)
    if (Premier-Plan $f.h) { Touches '{ENTER}' }
  }
  foreach ($h in [W32]::TopWindows()) {
    $t = [W32]::Title($h)
    if ($t -eq 'Sécurité Windows' -or $t -eq 'Sécurité') {
      $p = Get-Process -Id ([W32]::Pid($h)) -ErrorAction SilentlyContinue
      if ($p -and $p.ProcessName -match 'credentialuibroker') { Log 'Petite fenetre Securite Windows fermee (rien tape)'; [void][W32]::PostMessage($h, 0x10, [IntPtr]::Zero, [IntPtr]::Zero); Pause 800 }
    }
  }
}

function Ouvrir-TGC {
  # Départ propre : TGC fermée avec Ok puis rouverte, jamais agrandie
  if (-not (Get-Process -Name LockManager6 -ErrorAction SilentlyContinue)) {
    Log 'Lock Manager fermé : ouverture'; Start-Process -FilePath $LM_EXE; Start-Sleep -Seconds 20
  }
  Fermer-Genants
  $main = Trouver 'Lock Manager 6' 20000
  if ($main -eq [IntPtr]::Zero) { throw 'Fenêtre Lock Manager introuvable (connexion demandée ?)' }
  if (-not (Premier-Plan $main)) { throw "Impossible de mettre Lock Manager au premier plan (écran verrouillé ?)" }
  if (-not [W32]::IsZoomed($main)) { [void][W32]::ShowWindow($main, 3); Pause 1500 }
  $t = Trouver 'TGC*' 500
  if ($t -ne [IntPtr]::Zero) {
    [void](Premier-Plan $t); $script:RectTGC = Rect $t; Clic (TX $OFF_OK[0]) (TY $OFF_OK[1]); Start-Sleep -Seconds 3
  }
  [void](Premier-Plan $main)
  $mr = Rect $main
  Clic ([int]($mr.Left + 8 + (P 242))) ([int]($mr.Top + 8 + (P 60)))   # bouton « Temporary Guest Code »
  $script:tgc = Trouver 'TGC*' 20000
  if ($script:tgc -eq [IntPtr]::Zero) {
    Fermer-Genants; Clic ([int]($mr.Left + 8 + (P 242))) ([int]($mr.Top + 8 + (P 60)))
    $script:tgc = Trouver 'TGC*' 20000
    if ($script:tgc -eq [IntPtr]::Zero) { throw 'La fenêtre Temporary Guest Code ne s''ouvre pas' }
  }
  Start-Sleep -Seconds 8
  if ([W32]::IsZoomed($script:tgc)) { [void][W32]::ShowWindow($script:tgc, 9); Start-Sleep -Seconds 2 }   # jamais agrandie (plantage)
  [void](Premier-Plan $script:tgc)
  $script:RectTGC = Rect $script:tgc
  try { if (-not (Test-Path $imgDir)) { New-Item -ItemType Directory -Path $imgDir | Out-Null }; $im = Capture 0 0 ([W32]::GetSystemMetrics(0)) ([W32]::GetSystemMetrics(1)); $im.Save((Join-Path $imgDir 'ecran-ouverture.png'), [Drawing.Imaging.ImageFormat]::Png); $im.Dispose() } catch {}
  Log ('TGC ouverte en ' + $script:RectTGC.Left + ',' + $script:RectTGC.Top + ' taille ' + ($script:RectTGC.Right - $script:RectTGC.Left) + 'x' + ($script:RectTGC.Bottom - $script:RectTGC.Top))
}

function Taille-Normale {
  if ([W32]::IsZoomed($script:tgc)) { Log 'Fenetre TGC agrandie : remise en taille normale'; [void][W32]::ShowWindow($script:tgc, 9); Start-Sleep -Seconds 2; $script:RectTGC = Rect $script:tgc }
}
$script:page = -1
function Aller-Page([int]$k) {
  if ($script:page -eq $k) { return }
  for ($i = 0; $i -lt 5; $i++) { Clic (TX $OFF_HAUT[0]) (TY $OFF_HAUT[1]); Pause 700 }
  for ($i = 0; $i -lt $k; $i++) { Clic (TX $OFF_BAS[0]) (TY $OFF_BAS[1]); Pause 1200 }
  $script:page = $k
}
function Chercher-Ligne([string]$chambre) {
  # Lit la colonne des numéros de chambre à l'écran et renvoie le y (écran) de la ligne de cette chambre, ou -1
  $x0 = TX 103; $y0 = TY 131; $h = P 410
  $b = Capture $x0 $y0 (P 76) $h; $lignes = Lire-Lignes $b; $b.Dispose()
  foreach ($l in $lignes) {
    $t = ($l.texte -replace '\s+', ' ').Trim()
    if ($t -match ('(^|\D)' + $chambre + '$') -and $t -notmatch 'Code') {
      $y = $y0 + $l.y
      # on se cale au centre exact de la ligne (lignes de 19 px à partir de 143)
      $rel = (($y - $script:RectTGC.Top) / $script:S - $OFF_LIGNE0) / $PAS_LIGNE
      return (TY ($OFF_LIGNE0 + $PAS_LIGNE * [Math]::Round($rel)))
    }
  }
  return -1
}
function Position-Ligne([string]$cle) {
  $idx = [array]::IndexOf($LIGNES, $cle)
  if ($idx -lt 0) { throw ('Ligne inconnue ' + $cle) }
  $chambre = $cle -replace 'BAS', ''
  $k = [Math]::Min(3, [int][Math]::Floor($idx / 10))
  $essais = @($k) + @(0, 1, 2, 3 | Where-Object { $_ -ne $k })
  foreach ($kk in $essais) {
    Aller-Page $kk
    $y = Chercher-Ligne $chambre
    if ($y -ge 0) {
      # 101 existe deux fois : celle sous la 157 est sur la page 1, celle du bas sur la dernière page
      if ($cle -eq '101' -and $kk -ne 1) { continue }
      if ($cle -eq '101BAS' -and $kk -ne 3) { continue }
      return $y
    }
  }
  throw ('Ligne de la chambre ' + $chambre + ' introuvable a l''ecran')
}
function Code-Deja-Valable([int]$y, [int]$n, [switch]$Final) {
  # Case de la moitié gauche du jour de fin : « ==== » noir s'il y a déjà un code
  $x = TX ($OFF_AUJ_X + $LARG_JOUR * $n - 13.6)
  try { $im = Capture ($x - (P 60)) ($y - (P 30)) (P 120) (P 60); $im.Save((Join-Path $imgDir ('case-' + $y + '.png')), [Drawing.Imaging.ImageFormat]::Png); $im.Dispose() } catch {}
  $nb = Pixels-Sombres $x $y (P 9) (P 5)
  Log ('  controle case fin (x=' + $x + ', y=' + $y + ') pixels sombres=' + $nb)
  # 28/12/2026 (chambre 101 oubliee) : « ==== » = 31 a 38 pixels ; beaucoup plus = case seulement surlignee en bleu par Lock Manager.
  # Dans ce cas on continue : la petite fenetre verte (SECURITE 1) dit s'il y a vraiment deja un code.
  if ($nb -gt 80) { Log '  case surlignee (pas un code) : on verifie avec la petite fenetre'; return [bool]$Final }
  return ($nb -ge 4)
}

function Fermer-Popup { Clic (TX 40) (TY 250); Pause 900 }   # un seul clic dans la zone noire « Filtre » (jamais Echap : Echap cache la grille ; jamais 2 clics sur la barre de titre : ça agrandit)
function Lire-Champ([int]$x, [int]$y, [int]$w, [int]$h) {
  # Lit un petit champ gris (texte gris sur fond gris) : on le passe en noir et blanc avant de le lire
  $b = Capture $x $y $w $h
  for ($i = 0; $i -lt $b.Width; $i++) { for ($j = 0; $j -lt $b.Height; $j++) { $c = $b.GetPixel($i, $j); if (($c.R + $c.G + $c.B) -lt 480) { $b.SetPixel($i, $j, [Drawing.Color]::Black) } else { $b.SetPixel($i, $j, [Drawing.Color]::White) } } }
  $t = Lire-Image $b; $b.Dispose(); return (($t -replace '\s+', ' ').Trim())
}
function Lire-Dialogue($d) {
  $txt = @(); foreach ($c in [W32]::Children($d)) { $t = [W32]::Text($c); if ($t) { $txt += $t.Trim() } }
  return $txt
}

function Creer-Code([string]$cle, [string]$chambre, [int]$n, [int]$copies, [DateTime]$debut) {
  Taille-Normale
  if (-not (Test-Path $imgDir)) { New-Item -ItemType Directory -Path $imgDir | Out-Null }
  $y = Position-Ligne $cle
  if ($chambre -ne '105' -and $chambre -ne '106' -and (Code-Deja-Valable $y $n)) { return @{ etat = 'code long deja en place' } }
  $attFin = $debut.AddDays($n).ToString('dd/MM/yyyy'); $attDeb = $debut.ToString('dd/MM/yyyy')
  for ($essai = 1; $essai -le 2; $essai++) {
    if (-not (Premier-Plan $script:tgc)) { throw 'Lock Manager pas au premier plan' }
    Clic (TX $OFF_CHAMBRE[0]) (TY $OFF_CHAMBRE[1]); Touches '^a'; Touches ($chambre -replace 'BAS', ''); Touches '{TAB}'; Pause 1500
    $y2 = Chercher-Ligne ($chambre -replace 'BAS', '')
    if ($y2 -lt 0) { $script:page = -1; $y2 = Position-Ligne $cle }
    if ($y2 -ne $y) { Log ($chambre + ' : ligne retrouvee a y=' + $y2 + ' (avant ' + $y + ')'); $y = $y2 }
    $x1 = TX ($OFF_AUJ_X + 13.6); $x2 = TX ($OFF_AUJ_X + $LARG_JOUR * $n - 13.6)
    Glisser $x1 $x2 $y
    $xm = [int](($x1 + $x2) / 2)
    ClicDroit $xm $y; Pause 1800
    # SÉCURITÉ 1 : la petite fenêtre verte ne doit montrer AUCUNE réservation existante (sinon on ne touche à rien)
    $b = Capture ($xm - (P 35)) ($y + (P 25)) (P 175) (P 28); $pop = Lire-Image $b; $b.Save((Join-Path $imgDir ('popup-' + $chambre + '.png')), [Drawing.Imaging.ImageFormat]::Png); $b.Dispose()
    if ($pop -match '\d{1,2}\s*[.,]\s*\d{1,2}') { Log ($chambre + ' : reservation deja presente (' + ($pop -replace '\s+', ' ') + ') -> on ne touche a rien'); Fermer-Popup; return @{ etat = 'code long deja en place' } }
    DoubleClic ($xm + (P 60)) ($y + (P 43)); Pause 1500
    # SÉCURITÉ 2 : le menu doit proposer « nouveau client dans <chambre> », sinon on ne clique pas
    $mx = $xm + (P 60); $my = $y + (P 43)
    $b = Capture $mx ($my + (P 12)) (P 320) (P 22); $menu = Lire-Image $b; $b.Save((Join-Path $imgDir ('menu-' + $chambre + '.png')), [Drawing.Imaging.ImageFormat]::Png); $b.Dispose()
    $menuC = $menu -replace '\s+', ' '
    if ($menuC -notmatch 'nouveau' -or $menuC -notmatch ('(^|\D)' + $chambre + '(\D|$)')) {
      Log ($chambre + ' : menu inattendu "' + $menuC + '" (essai ' + $essai + ') -> Echap, rien clique')
      Fermer-Popup; Start-Sleep -Seconds 2; continue
    }
    Clic ($mx + (P 140)) ($my + (P 23))
    $d = Trouver '*servation invit*' 12000
    if ($d -eq [IntPtr]::Zero) { Log ($chambre + ' : formulaire pas ouvert (essai ' + $essai + ') fenetres=' + ((Fenetres-LM | ForEach-Object { $_.titre + '/' + $_.classe }) -join ' | ')); Start-Sleep -Seconds 2; continue }
    [void](Premier-Plan $d); Start-Sleep -Seconds 2
    $dr = Rect $d
    $textes = Lire-Dialogue $d
    $ok = [bool](@($textes | Where-Object { $_ -match ('(^|\D)' + $chambre + '(\D|$)') -and $_ -notmatch '/' }).Count)
    $okDates = (($textes -join ' ') -like ('*' + $attDeb + '*')) -and (($textes -join ' ') -like ('*' + $attFin + '*'))
    if (-not $ok) {
      $des = Lire-Champ ($dr.Left + (P 230)) ($dr.Top + (P 37)) (P 108) (P 17)
      $ok = ($des -match ('(^|\D)' + $chambre + '$'))
      Log ($chambre + ' : designation lue a l''ecran = "' + $des + '"')
    }
    if (-not $ok -or -not $okDates) {
      # Secours : lecture de l'écran
      $b = Capture ($dr.Left + (P 60)) ($dr.Top + (P 30)) (P 385) (P 66); $o = Lire-Image $b; $b.Dispose()
      if (-not $ok) { $ok = ($o -match ('(^|\D)' + ($chambre -replace 'BAS', '') + '(\D|$)')) }
      if (-not $okDates) { $oc = $o -replace '\s', ''; $okDates = ($oc -like ('*' + $attDeb + '*')) -and ($oc -like ('*' + $attFin + '*')) }
      Log ($chambre + ' : lecture ecran du formulaire = ' + ($o -replace '\s+', ' '))
    }
    if (-not $ok -or -not $okDates) {
      Log ($chambre + ' : formulaire FAUX (chambre ' + $ok + ', dates ' + $okDates + ') textes=' + ($textes -join '|') + ' -> Annuler')
      Clic ($dr.Left + (P $OFF_ANNULER[0])) ($dr.Top + (P $OFF_ANNULER[1])); Start-Sleep -Seconds 2
      continue
    }
    Clic ($dr.Left + (P $OFF_PRENOM[0])) ($dr.Top + (P $OFF_PRENOM[1])); Touches 'Client'
    Clic ($dr.Left + (P $OFF_NOM[0])) ($dr.Top + (P $OFF_NOM[1])); Touches 'Client'
    Clic ($dr.Left + (P $OFF_CHECKIN[0])) ($dr.Top + (P $OFF_CHECKIN[1])); Start-Sleep -Seconds 6
    Taille-Normale
    $jx = TX $OFF_JAUNE_TEST[0]; $jy = TY $OFF_JAUNE_TEST[1]
    $jaune = $false; for ($w = 0; $w -lt 10 -and -not $jaune; $w++) { $jaune = Est-Jaune $jx $jy; if (-not $jaune) { Pause 800 } }
    if (-not $jaune) {
      Log ($chambre + ' : fenetre jaune du code pas vue apres Check-IN (couleur ' + $script:dernierJaune + ')')
      $encore = Trouver '*servation invit*' 500
      if ($encore -ne [IntPtr]::Zero) { Clic ($dr.Left + (P $OFF_ANNULER[0])) ($dr.Top + (P $OFF_ANNULER[1])); Start-Sleep -Seconds 2; continue }
      return @{ etat = 'a verifier (fenetre du code pas vue)' }
    }
    # Lecture du code (4 cases) et du numéro de chambre, image gardée
    $code = ''
    try {
      if (-not (Test-Path $imgDir)) { New-Item -ItemType Directory -Path $imgDir | Out-Null }
      $full = Capture (TX 130) (TY 65) (P 390) (P 250)
      $full.Save((Join-Path $imgDir ((Get-Date).ToString('yyyyMMdd-HHmm') + '-' + $chambre + '.png')), [Drawing.Imaging.ImageFormat]::Png); $full.Dispose()
      $cases = New-Object Drawing.Bitmap((P 140), (P 34)); $g = [Drawing.Graphics]::FromImage($cases); $g.Clear([Drawing.Color]::White)
      $bx = @(370, 395, 421, 447)
      for ($i = 0; $i -lt 4; $i++) { $c = Capture (TX ($bx[$i] + 3)) (TY 210) (P 16) (P 28); $g.DrawImage($c, (P (8 + 33 * $i)), (P 3)); $c.Dispose() }
      $g.Dispose(); $code = Chiffres (Lire-Image $cases); $cases.Dispose()
      $nb = Capture (TX 435) (TY 92) (P 55) (P 26); $num = Chiffres (Lire-Image $nb); $nb.Dispose()
      if ($num -and $num -ne ($chambre -replace 'BAS', '')) { Log ($chambre + ' : ATTENTION la fenetre jaune affiche la chambre ' + $num) }
    } catch { Log ($chambre + ' : lecture du code impossible : ' + $_.Exception.Message) }
    try { $fx = Lire-Fiche; if ($fx.code -and $fx.chambre -eq ($chambre -replace 'BAS', '')) { $code = $fx.code } } catch { Log ($chambre + ' : lecture exacte impossible : ' + $_.Exception.Message) }
    if ($code.Length -ne 4) { Log ($chambre + ' : code lu = "' + $code + '" (pas 4 chiffres, voir la feuille imprimee)'); $code = '' }
    for ($c = 1; $c -le $copies; $c++) { Clic (TX $OFF_IMPRIMER[0]) (TY $OFF_IMPRIMER[1]); Start-Sleep -Seconds 4 }
    Clic (TX $OFF_FERMER_JAUNE[0]) (TY $OFF_FERMER_JAUNE[1]); Start-Sleep -Seconds 2
    Log ($chambre + ' : code cree (' + $attDeb + ' -> ' + $attFin + ' 12:00), imprime ' + $copies + ' fois')
    return @{ etat = 'fait'; code = $code }
  }
  return @{ etat = 'PAS FAIT (formulaire faux 2 fois)' }
}

# ---------- Impression en PAQUETS (vendredi / samedi / dimanche, ou lundi ... jeudi) ----------
# Liste « Check-INFO » triée par « Réservé » (plus récents en haut) : clic droit sur la colonne Nom -> fiche jaune -> imprimer.
$OFF_SELECTION = @(239, 45); $OFF_CHECKINFO = @(94, 45); $OFF_TRI_RESERVE = @(445, 135); $OFF_LISTE_FLECHE_BAS = @(580, 362); $OFF_LISTE_FLECHE_HAUT = @(580, 135)
$OFF_LISTE_X0 = 15; $OFF_LISTE_Y0 = 145; $OFF_LISTE_L = 570; $OFF_LISTE_H = 218; $OFF_NOM_X = 125
function Ouvrir-Liste {
  Clic (TX $OFF_SELECTION[0]) (TY $OFF_SELECTION[1]); Start-Sleep -Seconds 2
  Clic (TX $OFF_CHECKINFO[0]) (TY $OFF_CHECKINFO[1]); Start-Sleep -Seconds 4
  for ($t = 0; $t -lt 3; $t++) {
    $l = Lire-Liste
    $jourTxt = (Get-Date).ToString('dd.MM.')
    if ($l.Count -and ($l[0].reserve -like ($jourTxt + '*'))) { return $true }
    Clic (TX $OFF_TRI_RESERVE[0]) (TY $OFF_TRI_RESERVE[1]); Start-Sleep -Seconds 2
  }
  return $false
}
function Lire-Liste {
  # Lignes visibles : chambre + date/heure de réservation + y écran (on lit les 2 colonnes séparément, puis on les apparie par hauteur)
  Move-To (TX 300) (TY 11); Pause 400   # souris hors de la liste (sinon une bulle d'aide cache la 1re ligne)
  $y0 = TY $OFF_LISTE_Y0; $h = P $OFF_LISTE_H
  $bc = Capture (TX 322) $y0 (P 68) $h; $colCh = @(Lire-Lignes $bc -Mots | Where-Object { $_.texte -match '^\d{3}$' }); $bc.Dispose()
  $br = Capture (TX 421) $y0 (P 86) $h; try { $br.Save((Join-Path $imgDir 'liste-reserve.png'), [Drawing.Imaging.ImageFormat]::Png) } catch {}; $colRes = Lire-Lignes $br; $br.Dispose()
  $script:listeBrute = (@($colCh | Select-Object -First 3 | ForEach-Object { $_.texte }) -join ' | ') + ' // ' + (@($colRes | Select-Object -First 3 | ForEach-Object { $_.texte }) -join ' | ')
  $out = @()
  foreach ($c in $colCh) {
    if ($c.texte -notmatch '(\d{3})\s*$') { continue }
    $num = $Matches[1]
    $r = @($colRes | Sort-Object { [Math]::Abs($_.y - $c.y) }) | Select-Object -First 1
    if (-not $r -or [Math]::Abs($r.y - $c.y) -gt (P 8)) { continue }
    $t = ($r.texte -replace '\s+', ' ')
    # la date est parfois mal lue (« 11.129026 ») : on garde le jour et le mois du début, et l'heure de la fin
    if ($t -match '^\s*(\d{2})[.,]?(\d{2}).*?(\d{1,2})[:.](\d{2})\s*$') {
      $out += [pscustomobject]@{ chambre = $num; reserve = ($Matches[1] + '.' + $Matches[2] + '. ' + $Matches[3] + ':' + $Matches[4]); y = $y0 + $c.y }
    }
  }
  return @($out | Sort-Object y)
}
function Imprimer-Paquets([string[]]$chambres, [int]$paquets) {
  # 28/12/2026 : liste lue au point pres (Lire-Liste-Essais) et parcourue une seule fois par paquet, de haut en bas ;
  # une feuille manquee est refaite une 2e fois. Avant : lecture approximative, beaucoup de feuilles manquaient (14/12).
  $pasImprimees = @{}
  if (-not $chambres.Count -or $paquets -lt 1) { return $pasImprimees }
  Clic (TX $OFF_SELECTION[0]) (TY $OFF_SELECTION[1]); Start-Sleep -Seconds 2
  Clic (TX $OFF_CHECKINFO[0]) (TY $OFF_CHECKINFO[1]); Start-Sleep -Seconds 4
  $auj = (Get-Date).Date
  $limite = (TY ($OFF_LISTE_Y0 + $OFF_LISTE_H)) - (P 45)   # les 2 dernieres lignes ne reagissent pas au clic droit
  for ($pq = 1; $pq -le $paquets; $pq++) {
    Log ('Impression du paquet ' + $pq + '/' + $paquets)
    $reste = New-Object System.Collections.ArrayList; foreach ($c in $chambres) { [void]$reste.Add([string]$c) }
    for ($tour = 1; $tour -le 2 -and $reste.Count; $tour++) {
      $tri = $false; try { $tri = Trier-Recents } catch { Log ('Liste : ' + $_.Exception.Message) }
      if (-not $tri) { Log ('Liste Check-INFO : tri par date impossible (tour ' + $tour + ')'); continue }
      $vues = @{}   # une fiche qui ne s'ouvre pas ne bloque pas les autres
      $defil = 0
      while ($defil -le 30 -and $reste.Count) {
        $vis = @(Lire-Liste-Essais | Where-Object { $_ })
        if (-not $vis.Count) { Log 'Liste : une ligne n''est pas lisible'; break }
        $ligne = @($vis | Where-Object { $_.chambre -and $reste.Contains([string]$_.chambre) -and -not $vues.ContainsKey([string]$_.chambre) -and $_.reserve.Date -eq $auj -and $_.y -lt $limite }) | Select-Object -First 1
        if ($ligne) {
          $ch = [string]$ligne.chambre; $vues[$ch] = 1
          ClicDroit (TX $OFF_NOM_X) $ligne.y; Start-Sleep -Seconds 3
          $jaune = $false; for ($w = 0; $w -lt 6 -and -not $jaune; $w++) { $jaune = Est-Jaune (TX $OFF_JAUNE_TEST[0]) (TY $OFF_JAUNE_TEST[1]); if (-not $jaune) { Pause 600 } }
          if (-not $jaune) { Log ($ch + ' : fiche jaune pas ouverte depuis la liste'); continue }
          $num = [string](Lire-Fiche).chambre
          if (-not $num) { $nb = Capture (TX 435) (TY 92) (P 55) (P 26); $num = Chiffres (Lire-Image $nb); $nb.Dispose() }
          if ($num -and $num -ne $ch) { Log ($ch + ' : la fiche ouverte est celle de ' + $num + ' -> pas imprimee') }
          else { Clic (TX $OFF_IMPRIMER[0]) (TY $OFF_IMPRIMER[1]); Start-Sleep -Seconds 4; $reste.Remove($ch) }
          Clic (TX $OFF_FERMER_JAUNE[0]) (TY $OFF_FERMER_JAUNE[1]); Start-Sleep -Seconds 2
          continue
        }
        if ($vis[-1].reserve.Date -lt $auj -and -not @($vis | Where-Object { $_.reserve.Date -eq $auj -and $_.y -ge $limite }).Count) { break }   # plus de codes d'aujourd'hui plus bas
        for ($k = 0; $k -lt 3; $k++) { Clic (TX $OFF_LISTE_FLECHE_BAS[0]) (TY $OFF_LISTE_FLECHE_BAS[1]) }
        Pause 500; $defil++
      }
    }
    foreach ($ch in $reste) { $pasImprimees[$ch] = 1 + [int]$pasImprimees[$ch]; Log ($ch + ' : PAS imprimee dans le paquet ' + $pq) }
    Start-Sleep -Seconds 12   # petit temps entre deux paquets
  }
  return $pasImprimees
}
function Ouvrir-Liste-Haut {
  # Revenir en haut : cliquer deux fois l'en-tête « Réservé » (le tri reste du plus récent au plus ancien)
  Clic (TX $OFF_TRI_RESERVE[0]) (TY $OFF_TRI_RESERVE[1]); Pause 1500
  Clic (TX $OFF_TRI_RESERVE[0]) (TY $OFF_TRI_RESERVE[1]); Pause 1500
  $l = @(Lire-Liste); $jourTxt = (Get-Date).ToString('dd.MM.')
  if ($l.Count -and $l[0].reserve -like ($jourTxt + '*')) { return $true }
  Clic (TX $OFF_TRI_RESERVE[0]) (TY $OFF_TRI_RESERVE[1]); Pause 1500
  return $true
}

# ---------- LIRE les codes deja faits, meme a la main (Ivo, 24/12/2026) : LECTURE SEULE ----------
function Fin-Du-Code([string]$ch) {
  # Planning : jours restants du code valable aujourd'hui (1 = finit demain midi ... 5 ; 5 = au moins 5 jours). Fin = « ==> », suite = « ==== ».
  $y = Position-Ligne $ch
  if ((Pixels-Sombres (TX ($OFF_AUJ_X + 13.6)) $y (P 9) (P 5)) -lt 4) { throw 'pas de code en ce moment' }
  for ($d = 1; $d -le 5; $d++) {
    $x = TX ($OFF_AUJ_X + $LARG_JOUR * $d - 13.6)
    if ((Pixels-Sombres $x $y (P 9) (P 5)) -lt 4) { throw 'fin du code pas claire sur le planning' }
    if ((Pixels-Sombres (TX ($OFF_AUJ_X + $LARG_JOUR * $d - 4.35)) $y 2 (P 5)) -lt 4) { return $d }
  }
  return 5
}
function Date-Liste([string]$t, [switch]$Heure) {
  # « 22.12.202611 » ou « 24.12.202612:32 » (lus au point pres) -> date ; $null si la lecture n'est pas parfaite
  if ($t -match '^(\d{2})\.(\d{2})\.(20\d{2})(\d{2}):(\d{2})$' -and $Heure) { try { return (New-Object DateTime([int]$Matches[3], [int]$Matches[2], [int]$Matches[1], [int]$Matches[4], [int]$Matches[5], 0)) } catch {} }
  elseif ($t -match '^(\d{2})\.(\d{2})\.(20\d{2})' -and -not $Heure) { try { return (New-Object DateTime([int]$Matches[3], [int]$Matches[2], [int]$Matches[1])) } catch {} }
  return $null
}
function Analyser-Liste([int[]]$px, [int]$w, [int]$h) {
  # Image de la fenetre TGC -> lignes de la liste Check-INFO. $null si une seule ligne n'est pas lue parfaitement (jamais un ancien code par erreur).
  $k = $script:S / 1.3187; $out = @()
  $lire = { param($x0, $x1, $y) $t = ''; foreach ($g in [Formes]::Lire($px, $w, [int]($x0 * $k), [int]($x1 * $k), $y - [int](9 * $k), $y + [int](9 * $k), 1)) { if ($FORMES_LISTE.ContainsKey($g)) { $t += $FORMES_LISTE[$g] } else { $t += '?' } }; return $t }
  for ($n = 0; $n -lt 11; $n++) {
    $y = [int]((205 + 26 * $n) * $k); if ($y + 10 * $k -ge $h) { break }
    $c = & $lire 431 510 $y; if (-not $c) { break }   # plus de lignes
    $num = ''; if ($c -match '^1\d\d$') { $num = $c } elseif ($c.StartsWith('1')) { return $null }   # sinon : bungalow, SANDRA, CB...
    $res = Date-Liste (& $lire 558 667 $y) -Heure; $deb = Date-Liste (& $lire 669 757 $y)
    if (-not $res -or -not $deb) { return $null }
    $out += [pscustomobject]@{ chambre = $num; reserve = $res; debut = $deb; y = $y }
  }
  if ($out.Count -lt 3) { return $null }
  return $out
}
function Lire-Liste-Essais {
  # Souris hors de la liste ; la bulle d'aide peut cacher une ligne une dizaine de secondes : on reessaie
  Move-To (TX 300) (TY 11)
  for ($e = 0; $e -lt 14; $e++) {
    Pause $(if ($e) { 1000 } else { 350 })
    $w = $script:RectTGC.Right - $script:RectTGC.Left; $h = $script:RectTGC.Bottom - $script:RectTGC.Top
    $b = Capture $script:RectTGC.Left $script:RectTGC.Top $w $h
    $px = New-Object 'int[]' ($w * $h)
    $d = $b.LockBits((New-Object Drawing.Rectangle(0, 0, $w, $h)), [Drawing.Imaging.ImageLockMode]::ReadOnly, [Drawing.Imaging.PixelFormat]::Format32bppRgb)
    [Runtime.InteropServices.Marshal]::Copy($d.Scan0, $px, 0, $px.Length); $b.UnlockBits($d); $b.Dispose()
    $l = Analyser-Liste $px $w $h
    if ($l) { foreach ($x in $l) { $x.y = $x.y + $script:RectTGC.Top }; return $l }
  }
  return $null
}
function Haut-De-Liste {
  # 28/12/2026 : apres un tri, Lock Manager laisse la liste a l'endroit de la derniere fiche ouverte : on remonte jusqu'en haut
  $avant = ''
  for ($i = 0; $i -lt 40; $i++) {
    $v = @(Lire-Liste-Essais | Where-Object { $_ }); if (-not $v.Count) { throw 'liste des codes : une ligne n''est pas lisible' }
    $ici = [string]$v[0].chambre + ' ' + $v[0].reserve.ToString('yyyyMMddHHmm') + ' ' + [string]$v[-1].chambre + ' ' + $v[-1].reserve.ToString('yyyyMMddHHmm')
    if ($ici -eq $avant) { return }
    $avant = $ici
    for ($k = 0; $k -lt 8; $k++) { Clic (TX $OFF_LISTE_FLECHE_HAUT[0]) (TY $OFF_LISTE_FLECHE_HAUT[1]) }
    Pause 500
  }
}
function Trier-Recents {
  # Clique l'en-tete « Reserve » jusqu'a avoir les codes les plus recents en haut
  for ($t = 0; $t -lt 4; $t++) {
    Clic (TX $OFF_TRI_RESERVE[0]) (TY $OFF_TRI_RESERVE[1]); Start-Sleep -Seconds 2
    $dates = @(Lire-Liste-Essais | Where-Object { $_ } | ForEach-Object { $_.reserve })
    if (-not $dates.Count) { throw 'liste des codes : une ligne n''est pas lisible' }
    if ($dates.Count -ge 3 -and $dates[0] -gt $dates[-1]) { Haut-De-Liste; return $true }
  }
  return $false
}
function Code-De-La-Liste([string]$ch) {
  if (-not (Trier-Recents)) { throw 'liste des codes : tri par date impossible' }
  $limite = (TY ($OFF_LISTE_Y0 + $OFF_LISTE_H)) - (P 45)
  for ($defil = 0; $defil -le 70; $defil++) {
    $vis = @(Lire-Liste-Essais); if (-not $vis.Count -or -not $vis[0]) { throw 'liste des codes : une ligne n''est pas lisible' }
    foreach ($l in @($vis | Where-Object { $_.chambre -eq $ch })) {
      if ($l.debut -gt (Get-Date).Date) { continue }   # code prevu pour plus tard
      if ($l.y -ge $limite) { break }                   # trop bas pour le clic droit : on descend encore
      ClicDroit (TX $OFF_NOM_X) $l.y; Start-Sleep -Seconds 2; Move-To (TX 300) (TY 11)
      # la bulle d'aide peut cacher les chiffres une dizaine de secondes : on attend une lecture exacte, 2 fois la meme
      $avant = ''
      for ($w = 0; $w -lt 16; $w++) {
        Start-Sleep -Seconds 1; $f = Lire-Fiche
        if ($f.code -and $f.chambre -and $f.code -eq $avant) { break }
        $avant = $f.code
      }
      Clic (TX $OFF_FERMER_JAUNE[0]) (TY $OFF_FERMER_JAUNE[1]); Start-Sleep -Seconds 1
      if (-not $f.code -or $f.code -ne $avant) { throw 'chiffres du code pas reconnus' }
      if ($f.chambre -ne $ch) { throw 'la fiche ouverte n''est pas celle de cette chambre' }
      return $f.code
    }
    for ($k = 0; $k -lt 3; $k++) { Clic (TX $OFF_LISTE_FLECHE_BAS[0]) (TY $OFF_LISTE_FLECHE_BAS[1]) }
    Pause 500
  }
  throw 'code pas trouve dans la liste'
}
function Lire-Codes([string[]]$chs) {
  $lus = @(); $err = @(); $reduite = $false; $main = [IntPtr]::Zero
  try {
    # On ne derange pas quelqu'un qui travaille sur l'ordinateur : 45 s sans souris ni clavier (on attend 8 min au plus)
    $lim = (Get-Date).AddMinutes(8); while ([W32]::SecondesSansSouris() -lt 45) { if ((Get-Date) -gt $lim) { throw 'quelqu''un utilise l''ordinateur' }; Start-Sleep -Seconds 5 }
    Init-Echelle
    $main = Trouver 'Lock Manager 6' 500; if ($main -ne [IntPtr]::Zero) { $reduite = [W32]::IsIconic($main) }
    Ouvrir-TGC
    $fins = @{}
    foreach ($ch in $chs) { try { $fins[$ch] = Fin-Du-Code $ch } catch { $err += ($ch + ' : ' + $_.Exception.Message) } }
    if ($fins.Count) {
      Clic (TX $OFF_SELECTION[0]) (TY $OFF_SELECTION[1]); Start-Sleep -Seconds 2
      Clic (TX $OFF_CHECKINFO[0]) (TY $OFF_CHECKINFO[1]); Start-Sleep -Seconds 4
      foreach ($ch in @($fins.Keys)) {
        try { $c = Code-De-La-Liste $ch; $lus += [ordered]@{ chambre = $ch; code = $c; jusqu = (Get-Date).Date.AddDays($fins[$ch]).ToString('yyyy-MM-dd') } }
        catch {
          $err += ($ch + ' : ' + $_.Exception.Message)
          try { $im = Capture $script:RectTGC.Left $script:RectTGC.Top ($script:RectTGC.Right - $script:RectTGC.Left) ($script:RectTGC.Bottom - $script:RectTGC.Top); $im.Save((Join-Path $imgDir ('lire-' + $ch + '.png')), [Drawing.Imaging.ImageFormat]::Png); $im.Dispose() } catch {}
        }
      }
      Clic (TX $OFF_SELECTION[0]) (TY $OFF_SELECTION[1]); Start-Sleep -Seconds 2
    }
    Clic (TX $OFF_OK[0]) (TY $OFF_OK[1])
    if ($reduite) { [void][W32]::ShowWindow($main, 6) }
  } catch { $err += ('general : ' + $_.Exception.Message) }
  # Resultat lu par le pont, envoye au Coeur puis efface (jamais les chiffres dans le journal)
  $j = [ordered]@{ quand = (Get-Date).ToString('yyyy-MM-dd HH:mm:ss'); demandes = @($chs); codes = @($lus); erreurs = @($err) }
  $tmp = Join-Path $data 'codes-lus.tmp'; [IO.File]::WriteAllText($tmp, ($j | ConvertTo-Json -Depth 4), $utf8); Move-Item $tmp (Join-Path $data 'codes-lus.json') -Force
  Log ('==== LIRE termine : ' + @($lus).Count + ' code(s) lu(s) sur ' + $chs.Count + $(if ($err.Count) { ' ; ' + ($err -join ' ; ') } else { '' }))
}

function Envoyer-Mail($objet, $texte) {
  try {
    $ed = Join-Path $data 'envois'; if (-not (Test-Path $ed)) { New-Item -ItemType Directory -Path $ed | Out-Null }
    $m = [ordered]@{ a = @('pic09100@gmail.com'); cc = @(); objet = $objet; texte = $texte; pieces = @() }
    [IO.File]::WriteAllText((Join-Path $ed ('codes-chambres-' + (Get-Date).ToString('yyyyMMdd-HHmmss') + '.envoi')), ($m | ConvertTo-Json), $utf8)
  } catch { Log ('ERREUR e-mail : ' + $_.Exception.Message) }
}
function Ecrire-Etat($statut, $essai) { [IO.File]::WriteAllText($etatFile, ((Get-Date).ToString('yyyy-MM-dd HH:mm') + ' ' + $statut + ' ' + $essai), $utf8) }

# ---------- Programme ----------
$jour = (Get-Date).Date
$essaiNum = 1
try { $ancien = ([IO.File]::ReadAllText($etatFile)).Trim().Split(' '); if ($ancien[0] -eq $jour.ToString('yyyy-MM-dd')) { $essaiNum = [int]$ancien[3] + 1 } } catch {}
$demande = $null; $demFile = Join-Path $data 'codes-robot-maintenant.txt'
if (Test-Path $demFile) { $demande = ([IO.File]::ReadAllText($demFile)).Trim(); Remove-Item $demFile -Force }
if ($demande -match '^LIRE') {
  $aLire = @($demande -split '[\s,;]+' | Where-Object { $CHAMBRES -contains $_ } | Select-Object -Unique)
  Log ('==== Robot des codes : lecture seule (version ' + $VERSION + ') des chambres ' + ($aLire -join ' '))
  if ($aLire.Count) { Lire-Codes $aLire }
  $mutex.ReleaseMutex(); exit 0
}
$essaiMode = ($demande -match '^(ESSAI|IMPRIMER)')
$imprMode = ($demande -match '^IMPRIMER')
if (-not $essaiMode) { Ecrire-Etat 'ENCOURS' $essaiNum }
Log ('==== Robot des codes demarre (version ' + $VERSION + ', essai ' + $essaiNum + ', demande="' + $demande + '")')

# Nombre de nuits : du vendredi au lundi midi, ou du lundi (ou autre jour) au vendredi midi
$dow = [int]$jour.DayOfWeek   # 0 dimanche ... 5 vendredi
if ($dow -ge 5 -or $dow -eq 0) { $n = (8 - $dow) % 7; if ($n -eq 0) { $n = 1 } } else { $n = 5 - $dow }
$copies = $n
$liste = $CHAMBRES
if ($imprMode) { $liste = @($demande -replace '^IMPRIMER', '' -split '[\s,;]+' | Where-Object { $_ -match '^\d{3}$' }); $copies = 2; if ($demande -match '\bx([1-5])\b') { $copies = [int]$Matches[1] } }   # « IMPRIMER 149 151 x3 » = 3 feuilles de chaque
elseif ($essaiMode) { $liste = @($demande -replace '^ESSAI', '' -split '[\s,;]+' | Where-Object { @('161','162','163','164','165','166','167','100') -contains $_ }); if (-not $liste.Count) { $liste = @('161') }; $copies = 1 }
elseif ($demande) { $liste = @($demande -split '[\s,;]+' | Where-Object { $CHAMBRES -contains $_ }) }

$progFile = Join-Path $data 'codes-robot-progres.txt'
$progres = @(); if (Test-Path $progFile) { $progres = @(Get-Content $progFile -Encoding UTF8 | Where-Object { $_ }) }
$resultats = [ordered]@{}
$erreur = ''
try {
  Init-Echelle
  Ouvrir-TGC
  foreach ($ch in $liste) {
    if ($imprMode) { $resultats[$ch] = @{ etat = 'fait'; code = '' }; continue }
    $cle = $ch
    $deja = @($progres | Where-Object { $_.StartsWith($jour.ToString('yyyy-MM-dd') + ' ' + $ch + ' ') }) | Select-Object -First 1
    if ($deja -and -not $essaiMode) { $resultats[$ch] = @{ etat = 'fait'; code = ([string]$deja.Split(' ')[2]) }; Log ($ch + ' : deja fait aujourd''hui (essai precedent)'); continue }
    try { $resCh = Creer-Code $cle $ch $n 0 $jour } catch { $resCh = @{ etat = ('PAS FAIT : ' + $_.Exception.Message) }; Log ($ch + ' : ERREUR ' + $_.Exception.Message) }
    $resultats[$ch] = $resCh
    if ($resCh.etat -eq 'fait' -and -not $essaiMode) { try { Add-Content -Path $progFile -Value ($jour.ToString('yyyy-MM-dd') + ' ' + $ch + ' ' + [string]$resCh.code + ' ') -Encoding UTF8 } catch {} }
    # Lock Manager a peut-être planté : on repart proprement
    if (-not (Get-Process -Name LockManager6 -ErrorAction SilentlyContinue) -or (Trouver 'TGC*' 300) -eq [IntPtr]::Zero) { Log 'TGC disparue : redemarrage propre'; $script:page = -1; Ouvrir-TGC }
  }
  # Contrôle final : chaque chambre faite doit avoir une barre jusqu'au jour de fin
  foreach ($ch in @($resultats.Keys)) {
    if ($imprMode) { break }
    if ($resultats[$ch].etat -eq 'fait' -and $ch -ne '105' -and $ch -ne '106') {
      $y = Position-Ligne $ch
      if (-not (Code-Deja-Valable $y $n -Final)) { $resultats[$ch].etat = 'a verifier (barre pas vue)'; Log ($ch + ' : barre du code pas vue au controle final') }
    }
  }
  # Impression en paquets : chaque paquet contient une feuille de chaque chambre faite aujourd'hui
  $impFile = Join-Path $data 'codes-robot-imprime.txt'
  $dejaImp = @(); if (Test-Path $impFile) { $dejaImp = @(Get-Content $impFile -Encoding UTF8 | Where-Object { $_.StartsWith($jour.ToString('yyyy-MM-dd') + ' ') } | ForEach-Object { $_.Split(' ')[1] }) }
  $aImprimer = @($resultats.Keys | Where-Object { $resultats[$_].etat -like 'fait*' -and ($imprMode -or $essaiMode -or $dejaImp -notcontains $_) })
  if ($aImprimer.Count -and $copies -gt 0) {
    $script:pasImp = Imprimer-Paquets $aImprimer $copies
    foreach ($ch in $aImprimer) {
      if (-not $script:pasImp.ContainsKey($ch)) { if (-not $essaiMode) { Add-Content -Path $impFile -Value ($jour.ToString('yyyy-MM-dd') + ' ' + $ch) -Encoding UTF8 } }
      else { Log ($ch + ' : ' + $script:pasImp[$ch] + ' feuille(s) pas imprimee(s)') }
    }
  }
  try { [void](Premier-Plan $script:tgc); Clic (TX $OFF_OK[0]) (TY $OFF_OK[1]) } catch {}
} catch { $erreur = $_.Exception.Message; Log ('ERREUR GENERALE : ' + $erreur) }
if (-not $script:pasImp) { $script:pasImp = @{} }

$fin = $jour.AddDays($n)
$periode = ($jour.ToString('dddd dd/MM/yyyy', [Globalization.CultureInfo]'fr-FR') + ' 11:00 -> ' + $fin.ToString('dddd dd/MM/yyyy', [Globalization.CultureInfo]'fr-FR') + ' 12:00')
$faits = @($resultats.Keys | Where-Object { $resultats[$_].etat -eq 'fait' })
$manque = @($liste | Where-Object { -not $resultats.Contains($_) -or ($resultats[$_].etat -notlike 'fait*' -and $resultats[$_].etat -notlike 'code long*') })
$CRLF = [char]13 + [char]10

if ($essaiMode) {
  Log ('ESSAI termine : ' + (($resultats.Keys | ForEach-Object { $_ + '=' + $resultats[$_].etat + ' code=' + $resultats[$_].code }) -join ', ') + $(if ($erreur) { ' ERREUR ' + $erreur } else { '' }))
  $mutex.ReleaseMutex(); exit 0
}

# Fichier lu par le pont (sans les chiffres) -> alerte du serveur
$cj = [ordered]@{ fait_le = (Get-Date).ToString('yyyy-MM-dd HH:mm'); par = ('Robot des codes (ordinateur de La Rocade), version ' + $VERSION); periode = $periode; paquets_imprimes = $copies; chambres = @($resultats.Keys | ForEach-Object { [ordered]@{ chambre = $_; etat = [string]$resultats[$_].etat } }) }
if ($manque.Count -eq 0 -and -not $erreur) { [IO.File]::WriteAllText((Join-Path $data 'codes-chambres.json'), ($cj | ConvertTo-Json -Depth 4), $utf8) }

$lignesMail = @(); foreach ($ch in $faits) { $c = [string]$resultats[$ch].code; $lignesMail += ($ch + ' : ' + $(if ($c) { $c } else { 'voir la feuille' })) }
$longs = @($resultats.Keys | Where-Object { $resultats[$_].etat -like 'code long*' })
if ($manque.Count -eq 0 -and -not $erreur) {
  Ecrire-Etat 'OK' $essaiNum
  $txt = ('Bonjour Ivo,' + $CRLF + $CRLF + 'Les codes des chambres sont faits et imprimés en ' + $copies + ' paquets (un paquet par jour, chaque chambre une fois par paquet).' + $(if ($script:pasImp.Count) { $CRLF + '⚠️ Feuilles pas imprimées (à refaire à la main, les codes sont ci-dessous) : ' + (($script:pasImp.Keys | ForEach-Object { $_ + ' x' + $script:pasImp[$_] }) -join ', ') } else { '' }) + $CRLF + 'Période : ' + $periode + $CRLF + $CRLF + ($lignesMail -join $CRLF) + $CRLF + $CRLF + $(if ($longs.Count) { 'Codes longs gardés (pas touchés) : ' + ($longs -join ', ') + $CRLF + $CRLF } else { '' }) + 'Message automatique du robot des codes (ordinateur de La Rocade).')
  Envoyer-Mail ('✅ Codes des chambres faits - ' + $jour.ToString('dd/MM')) $txt
  Log ('==== Termine OK : ' + $faits.Count + ' codes faits')
} else {
  Ecrire-Etat 'ECHEC' $essaiNum
  $raison = $(if ($erreur) { $erreur } else { 'certaines chambres n''ont pas pu être faites' })
  $quoi = $(if ($essaiNum -lt 3) { 'Le robot réessaiera tout seul dans 20 minutes.' } else { 'Le robot a essayé 3 fois. Il faut faire ces codes à la main dans Lock Manager, ou me le demander.' })
  if ($erreur -like '*premier plan*') { $quoi = 'L''écran de l''ordinateur de La Rocade est peut-être verrouillé : déverrouillez-le. ' + $quoi }
  $txt = ('Bonjour Ivo,' + $CRLF + $CRLF + '⚠️ Codes des chambres pas tous faits : ' + $raison + '.' + $CRLF + 'Chambres manquantes : ' + $(if ($manque.Count) { $manque -join ', ' } else { 'toutes' }) + $CRLF + $CRLF + $(if ($lignesMail.Count) { 'Déjà faits et imprimés :' + $CRLF + ($lignesMail -join $CRLF) + $CRLF + $CRLF } else { '' }) + $quoi + $CRLF + $CRLF + 'Message automatique du robot des codes (ordinateur de La Rocade).')
  Envoyer-Mail ('⚠️ Codes des chambres PAS FAITS - ' + $jour.ToString('dd/MM')) $txt
  Log ('==== Termine avec ECHEC : ' + $raison + ' ; manquent ' + ($manque -join ' '))
}
$mutex.ReleaseMutex()
