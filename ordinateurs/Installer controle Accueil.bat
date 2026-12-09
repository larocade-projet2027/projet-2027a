@echo off
title Projet 2027 - Controle de la page Accueil
set "ICI=C:\CommandeQR"
set "PS1=%ICI%\accueil-rapport.ps1"
set "VBS=%ICI%\accueil-rapport.vbs"
echo.
echo  ==========================================================
echo     PROJET 2027 : controle de la page Accueil
echo     Installation en cours (1 minute). Ne fermez pas.
echo  ==========================================================
echo.
if not exist "%ICI%\accueil.ps1" (
  echo  La page Accueil n'est pas installee sur cet ordinateur.
  echo  Ecrivez a Claude : "page Accueil absente".
  pause
  exit /b 1
)
powershell -NoProfile -ExecutionPolicy Bypass -Command "[Net.ServicePointManager]::SecurityProtocol='Tls12'; Invoke-WebRequest -UseBasicParsing 'https://raw.githubusercontent.com/larocade-projet2027/projet-2027a/main/ordinateurs/accueil-rapport.ps1' -OutFile '%PS1%'"
if not exist "%PS1%" (
  echo  Telechargement impossible : internet coupe ou antivirus.
  echo  Ecrivez a Claude : "controle Accueil pas installe".
  pause
  exit /b 1
)
> "%VBS%" echo CreateObject("WScript.Shell").Run "powershell -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File ""%PS1%""", 0, False
schtasks /Create /TN "Projet 2027 - Controle Accueil" /TR "wscript.exe \"%VBS%\"" /SC MINUTE /MO 5 /F >nul
if errorlevel 1 (
  echo  La tache automatique n'a pas pu etre creee.
  echo  Ecrivez a Claude : "controle Accueil pas installe".
  pause
  exit /b 1
)
echo  Premier controle en cours...
powershell -NoProfile -ExecutionPolicy Bypass -File "%PS1%"
echo.
echo  C'est termine. Le controle tourne maintenant tout seul
echo  toutes les 5 minutes. Vous pouvez fermer cette fenetre
echo  et ecrire a Claude : "termine".
echo.
pause
