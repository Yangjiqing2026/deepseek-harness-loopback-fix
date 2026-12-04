@echo off
rem Reset Windows loopback / WFP state (run as Administrator)
netsh advfirewall set allprofiles state off
timeout /t 1 >nul
netsh advfirewall set allprofiles state on
echo Done. Firewall is ON again.
pause
