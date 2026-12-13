@echo off
title Projet 2027 - Brancher cet ordinateur au Coeur
rem Installe sur cet ordinateur tout ce qu'il faut pour etre un "bras" du Coeur (Projet 2027) :
rem  - le gardien (repare tout seul, recoit les mises a jour du Coeur toutes les 10 minutes)
rem  - la page Accueil (si elle n'est pas deja la)
rem  - le controle qui envoie l'etat de cet ordinateur au Coeur toutes les 5 minutes
rem Rien n'est efface. Les fichiers deja presents sont gardes. Aucun mot de passe.
setlocal
set "ICI=C:\CommandeQR"
set "COEUR=https://200-234-73-222.sslip.io/bras/f/"
set "ERREUR="
echo.
echo  ==========================================================
echo     PROJET 2027 : brancher cet ordinateur au Coeur
echo     Installation en cours (2 minutes). Ne fermez pas.
echo  ==========================================================
echo.
if not exist "%ICI%" mkdir "%ICI%"
if not exist "%ICI%\data" mkdir "%ICI%\data"
if not exist "%ICI%\web" mkdir "%ICI%\web"

call :prendre accueil-gardien.ps1 "%ICI%\accueil-gardien.ps1"
call :prendre accueil.ps1 "%ICI%\accueil.ps1"
call :prendre accueil.html "%ICI%\web\accueil.html"
call :prendre accueil-rapport.ps1 "%ICI%\accueil-rapport.ps1"
if defined ERREUR (
  echo.
  echo  Telechargement impossible : internet coupe ou antivirus.
  echo  Ecrivez a Claude : "bras pas installe".
  pause
  exit /b 1
)

rem Les ordinateurs de La Metairie affichent La Metairie par defaut
if /I not "%COMPUTERNAME%"=="DESKTOP-K6P91AR" if not exist "%ICI%\data\hotel-defaut.txt" (
  > "%ICI%\data\hotel-defaut.txt" echo metairie
)

rem Lanceurs caches (aucune fenetre noire)
> "%ICI%\gardien.vbs" echo CreateObject("WScript.Shell").Run "powershell -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File ""%ICI%\accueil-gardien.ps1""", 0, False
> "%ICI%\accueil-rapport.vbs" echo CreateObject("WScript.Shell").Run "powershell -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File ""%ICI%\accueil-rapport.ps1""", 0, False

rem Taches automatiques : le gardien est relance toutes les 5 minutes s'il a ete ferme (il ne tourne jamais en double)
schtasks /Create /TN "Projet 2027 - Gardien" /TR "wscript.exe \"%ICI%\gardien.vbs\"" /SC MINUTE /MO 5 /F >nul
if errorlevel 1 set "ERREUR=1"
schtasks /Create /TN "Projet 2027 - Controle Accueil" /TR "wscript.exe \"%ICI%\accueil-rapport.vbs\"" /SC MINUTE /MO 5 /F >nul
if errorlevel 1 set "ERREUR=1"
if defined ERREUR (
  echo  La tache automatique n'a pas pu etre creee.
  echo  Ecrivez a Claude : "bras pas installe".
  pause
  exit /b 1
)

echo  Demarrage du gardien...
wscript.exe "%ICI%\gardien.vbs"
echo  Premier rapport au Coeur en cours...
powershell -NoProfile -ExecutionPolicy Bypass -File "%ICI%\accueil-rapport.ps1"
> "%ICI%\data\bras-installe.txt" echo %DATE% %TIME% %COMPUTERNAME%
echo.
echo  C'est termine. Cet ordinateur est branche au Coeur.
echo  Il se controle et se met a jour tout seul.
echo  Vous pouvez fermer cette fenetre.
echo.
pause
exit /b 0

:prendre
if exist "%~2" (
  echo  Deja present : %~1
  exit /b 0
)
echo  Telechargement : %~1
powershell -NoProfile -ExecutionPolicy Bypass -Command "[Net.ServicePointManager]::SecurityProtocol='Tls12'; Invoke-WebRequest -UseBasicParsing '%COEUR%%~1' -OutFile '%~2'"
if not exist "%~2" set "ERREUR=1"
exit /b 0
