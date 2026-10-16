# MyJarvisPal - README

Note: Picovoice model files (`*.ppn` and `*.rhn`) are excluded from the submission
because they are large proprietary assets. The code references their expected
paths under `MyJarvisPal/API_Models/`. To run wake-word or speech-intent
functionality, place the appropriate model files in these directories.
Aduio Files are excluded as well as with them the tarbal exceeded sumbition limits.

Setup Instructions: 
Setup intructions: 

 Terminal 1: 
cd ~/ensc351/work/MyJarvisPal
sudo pkill -f music_player_integrated
sudo rm -f /tmp/jarvis_display
sudo ./music_player_integrated

Terminal 2: 
ssh debian@192.168.7.2
source ~/porcupine_env/bin/activate
cd ~/ensc351/work/MyJarvisPal
python3 main.py

WIFI after reboot

sudo ip route add default via 192.168.7.1 dev usb0

State as of May 12: 