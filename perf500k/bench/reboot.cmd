@echo off
echo Scheduling a reboot in 120 seconds. To cancel: shutdown /a
shutdown /r /t 120 /c "GPU driver recovery for the PolyStrata-500k work; the deploy is restarted after boot"
echo SCHEDULED
