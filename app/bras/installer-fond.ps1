# Projet 2027 - installation du "Coeur en fond" (24/12/2026). Lance par l'icone du Bureau, une seule fois.
# 1. Cree la tache Windows qui travaille meme sans session ouverte (droits normaux).
# 2. Si Ivo dit Oui : Windows s'ouvre tout seul au demarrage (necessaire pour Amenitiz, VosFactures et Lock Manager).
# Le mot de passe est tape dans la fenetre de Windows, garde chiffre par Windows ; jamais ecrit dans un fichier ni envoye.
param([string]$Compte = $env:USERNAME)
$ErrorActionPreference = 'Stop'
$root = 'C:\CommandeQR'
$TACHE = 'Projet 2027 - Coeur en fond'
Add-Type -AssemblyName System.Windows.Forms
function Dire([string]$t, [string]$b = 'OK', [string]$i = 'Information') { return [string][System.Windows.Forms.MessageBox]::Show($t, 'Le Coeur toujours actif', $b, $i) }
Add-Type -TypeDefinition @"
using System;
using System.Runtime.InteropServices;
public static class CoeurLsa {
  [StructLayout(LayoutKind.Sequential)] struct US { public ushort Length; public ushort Max; public IntPtr Buffer; }
  [StructLayout(LayoutKind.Sequential)] struct OA { public int Length; public IntPtr Root; public IntPtr Name; public uint Attr; public IntPtr Sd; public IntPtr Qos; }
  [DllImport("advapi32.dll")] static extern uint LsaOpenPolicy(IntPtr sys, ref OA oa, uint access, out IntPtr h);
  [DllImport("advapi32.dll")] static extern uint LsaStorePrivateData(IntPtr h, ref US key, ref US val);
  [DllImport("advapi32.dll")] static extern int LsaNtStatusToWinError(uint s);
  [DllImport("advapi32.dll")] static extern uint LsaClose(IntPtr h);
  [DllImport("advapi32.dll", SetLastError=true, CharSet=CharSet.Unicode)] static extern bool LogonUser(string u, string d, string p, int type, int prov, out IntPtr t);
  [DllImport("kernel32.dll")] static extern bool CloseHandle(IntPtr h);
  static US S(string s) { US u = new US(); u.Buffer = Marshal.StringToHGlobalUni(s); u.Length = (ushort)(s.Length * 2); u.Max = (ushort)(s.Length * 2 + 2); return u; }
  public static bool Verifier(string u, string p) { IntPtr t; if (!LogonUser(u, ".", p, 2, 0, out t)) return false; CloseHandle(t); return true; }
  public static int Garder(string cle, string val) {
    OA oa = new OA(); oa.Length = Marshal.SizeOf(typeof(OA)); IntPtr h;
    uint r = LsaOpenPolicy(IntPtr.Zero, ref oa, 0x20, out h); if (r != 0) return LsaNtStatusToWinError(r);
    US k = S(cle), v = S(val);
    try { return LsaNtStatusToWinError(LsaStorePrivateData(h, ref k, ref v)); }
    finally { Marshal.ZeroFreeGlobalAllocUnicode(v.Buffer); Marshal.FreeHGlobal(k.Buffer); LsaClose(h); }
  }
}
"@
try {
  if (-not (Test-Path (Join-Path $root 'coeur-fond.ps1'))) { throw 'le programme n''est pas encore arrive sur cet ordinateur. Reessayez dans 15 minutes.' }
  $mdp = $null
  for ($n = 1; $n -le 3 -and -not $mdp; $n++) {
    $c = Get-Credential -UserName $Compte -Message ('Tapez le mot de passe Windows (pas le code PIN). Essai ' + $n + ' sur 3.')
    if (-not $c) { $null = Dire 'Rien n''a ete change.'; exit 1 }
    $p = $c.GetNetworkCredential().Password
    if ($p -and [CoeurLsa]::Verifier($Compte, $p)) { $mdp = $p } else { $null = Dire 'Ce mot de passe ne marche pas.' 'OK' 'Warning' }
  }
  if (-not $mdp) { throw 'mot de passe refuse 3 fois.' }

  $act = New-ScheduledTaskAction -Execute 'powershell.exe' -Argument ('-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File "' + (Join-Path $root 'coeur-fond.ps1') + '"')
  $t1 = New-ScheduledTaskTrigger -AtStartup
  $t2 = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(1) -RepetitionInterval (New-TimeSpan -Minutes 5) -RepetitionDuration (New-TimeSpan -Days 3650)
  $reg = New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew -ExecutionTimeLimit ([TimeSpan]::Zero) -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable
  $null = Register-ScheduledTask -TaskName $TACHE -Action $act -Trigger @($t1, $t2) -Settings $reg -User ($env:COMPUTERNAME + '\' + $Compte) -Password $mdp -RunLevel Limited -Force
  Start-ScheduledTask -TaskName $TACHE
  Start-Sleep -Seconds 8
  $etat = [string](Get-ScheduledTask -TaskName $TACHE).State
  if ($etat -ne 'Running') { throw ('la tache est creee mais ne demarre pas (' + $etat + ').') }
  Set-Content -Path (Join-Path $root 'data\coeur-fond-installe.txt') -Value (Get-Date).ToString('yyyy-MM-dd HH:mm') -Encoding ASCII

  $auto = 'L''ouverture automatique de Windows n''a pas ete changee.'
  $q = "Le Coeur travaille maintenant derriere, meme si Windows est ferme.`n`nVoulez-vous aussi que Windows s'ouvre tout seul au demarrage ?`nC'est necessaire pour les codes des chambres, Amenitiz et les factures.`n`nAttention : toute personne qui allume l'ordinateur entrera directement, avec vos e-mails et Amenitiz."
  if ((Dire $q 'YesNo' 'Question') -eq 'Yes') {
    $e = [CoeurLsa]::Garder('DefaultPassword', $mdp)
    if ($e -ne 0) { $auto = 'L''ouverture automatique de Windows n''a pas marche (erreur ' + $e + ').' }
    else {
      $k = 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Winlogon'
      Set-ItemProperty $k DefaultUserName $Compte; Set-ItemProperty $k DefaultDomainName $env:COMPUTERNAME
      Remove-ItemProperty $k DefaultPassword -ErrorAction SilentlyContinue
      Set-ItemProperty $k AutoAdminLogon '1'
      $auto = 'Windows s''ouvrira tout seul au prochain demarrage.'
    }
  }
  $mdp = $null
  $null = Dire ("C'est regle.`n`n" + $auto + "`n`nVous pouvez effacer l'icone du Bureau.")
} catch {
  $null = Dire ('Ca n''a pas marche : ' + $_.Exception.Message + "`n`nPrenez ce message en photo pour Claude.") 'OK' 'Error'
  exit 1
}
