@echo off
title Projet 2027 - Le Coeur toujours actif
rem Une seule fois. Windows demande "Oui", puis le mot de passe Windows de l'hotel.
powershell -NoProfile -ExecutionPolicy Bypass -Command "Start-Process powershell -Verb RunAs -ArgumentList '-NoProfile -ExecutionPolicy Bypass -File C:\CommandeQR\installer-fond.ps1 -Compte %USERNAME%'"
