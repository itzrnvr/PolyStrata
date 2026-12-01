@echo off
echo disable > D:\perf500k\rst5.txt 2>&1
pnputil /disable-device "PCI\VEN_10DE&DEV_24A0&SUBSYS_8A44103C&REV_A1\4&36b81a6e&0&0009" >> D:\perf500k\rst5.txt 2>&1
echo enable >> D:\perf500k\rst5.txt 2>&1
timeout /t 5 /nobreak >nul
pnputil /enable-device "PCI\VEN_10DE&DEV_24A0&SUBSYS_8A44103C&REV_A1\4&36b81a6e&0&0009" >> D:\perf500k\rst5.txt 2>&1
echo done >> D:\perf500k\rst5.txt
