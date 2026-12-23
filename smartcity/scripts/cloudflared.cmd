@echo off
rem Lance cloudflared meme si le PATH du terminal n'a pas encore ete mis a jour apres l'installation.
set "CF=cloudflared"
where cloudflared >nul 2>nul && goto lancer
set "CF=%ProgramFiles(x86)%\cloudflared\cloudflared.exe"
if exist "%CF%" goto lancer
set "CF=%ProgramFiles%\cloudflared\cloudflared.exe"
if exist "%CF%" goto lancer
echo cloudflared introuvable. Installez-le : winget install --id Cloudflare.cloudflared -e --source winget
exit /b 1
:lancer
"%CF%" %*
