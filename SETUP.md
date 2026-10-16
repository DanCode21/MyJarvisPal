## Board access
- Host: 192.168.7.2 (USB gadget), user: debian
- Password: see local notes (NOTES.local.md)
- Preferred: SSH key auth via `ssh-copy-id`

## Make two terminals easily distinguishable: 
ON THE BOARD
echo 'PS1="\[\e[1;31m\]BEAGLE\[\e[0m\]:\w\$ "' >> ~/.bashrc

# Board Access:
Host 192.168.7.2 over the USB-C gadget link, user debian
Board takes .2, VM takes .1 on that link
Password: see NOTES.local.md (gitignored)
Set up key auth so the password stops mattering:
    ON THE VM
    ssh-copy-id -i ~/.ssh/id_ed25519.pub debian@192.168.7.2
## If SSH will not connect:
# ON THE VM
ssh -o PubkeyAuthentication=no -o PreferredAuthentications=password \
    debian@192.168.7.2

## Serial console (works when the network does not)
ON THE VM
    sudo screen /dev/ttyACM0 115200        # exit: Ctrl+A then K

If usb0 does not come up on its own
ON THE BOARD (over serial)
    sudo ip addr flush dev usb0
    sudo ip addr add 192.168.7.2/30 dev usb0
    sudo ip link set usb0 up


# Build workflow (NFS)
The VM exports ~/ensc351; the board mounts it at /mnt/nfs/ensc351 via /etc/fstab, so it remounts on boot. Edit on the VM, compile on the board, no copying.

VM /etc/exports:
/home/dva20/ensc351 192.168.7.2(rw,sync,no_subtree_check,no_root_squash)
no_root_squash is what lets sudo builds on the board write back to the share. Without it root maps to nobody and writes fail.

# ON THE BOARD - check / restore the mount
        mount | grep nfs
        sudo mount -a
        ls /mnt/nfs/ensc351/work/MyJarvisPal

# Board internet
## NAT through the VM

    ON THE VM
        cat ~/internetToTarget.sh
        sudo iptables --table nat --append POSTROUTING --out-interface ens160 -j MASQUERADE
        sudo iptables --append FORWARD --in-interface enx1cba8ca2ed6a -j ACCEPT
        echo 1 | sudo tee /proc/sys/net/ipv4/ip_forward

ens160 is the VM's outbound interface. Verify with ip route | grep default before running; if the VM  moved networks, this name may be stale.
enx1cba8ca2ed6a encodes the gadget MAC 1c:ba:8c:a2:ed:6a, which matches usb0: HOST MAC ... in the board's dmesg. Predictable naming, so stable.
The script appends rules without deduplicating. Repeated runs stack them.

ON THE VM
    sudo ~/internetToTarget.sh
ON THE BOARD (the script only does the VM side)
    sudo ip route add default via 192.168.7.1
    printf 'nameserver 1.1.1.1\nnameserver 8.8.8.8\n' | sudo tee /etc/resolv.conf
    ping -c 2 8.8.8.8
    ping -c 2 google.com

## Alternative: board WiFi
ON THE BOARD
    nmcli device status
    nmcli radio wifi on
    nmcli device connect wlan0
    ip route | grep default
(Simpler when the saved connection still exists, and gives a real dual-stack route.)

## SPI and the display

Required boot configuration

SPI is not enabled by default. /boot/firmware/extlinux/extlinux.conf needs, under the default microSD label:
append ... bone_capemgr.enable_partno=BB-SPIDEV1
fdtoverlays /overlays/k3-am67a-beagley-ai-spidev0.dtbo

Verify after boot:
ON THE BOARD
ls -l /dev/spidev*     # expect spidev0.0 and spidev0.1
gpiodetect

Shoudl get: 
gpiochip0 [4201000.gpio] (24 lines)
gpiochip1 [600000.gpio]  (87 lines)
gpiochip2 [601000.gpio]  (73 lines)


## Display wiring (ST7789, 320x240 landscape)
### Hardcoded in hal/src/st7789_driver.c:

Signal	Where
SPI	    /dev/spidev0.0, 40 MHz, mode 0
DC	    gpiochip1 line 33
RST	    gpiochip2 line 8
BLK	    tied to 3V3 - always on, tells you nothing about init
Uses libgpiod v2 (gpiod_chip_open, request/config API). v1 code will not compile against it.

## Audio

There is no onboard sound card (platform sound: deferred probe pending in dmesg). All audio is USB.

Role	        ALSA short name     USB ID	        Device
Microphone	    Device	            3769:b021	    MillSO USB lavalier
Playback	    Audio	            0020:0b21	    AB13X USB headphone/mic adapter 

Card indices are not stable - they change with port and plug order. Address by name:
arecord -D plughw:CARD=Device,DEV=0 ...
aplay   -D plughw:CARD=Audio,DEV=0 ...

Both adapters are fixed at 48000 Hz, 2 channels, S16_LE. Single values, not ranges. The wake word engine needs 16 kHz mono, so conversion is mandatory.
Use plughw: (ALSA's conversion layer), not hw: (raw device). hw: rejects 16 kHz outright. 48000 / 16000 = 3 exactly, so this is clean integer decimation.
dmesg shows cannot get freq at ep 0x83 for both devices. Harmless - the driver could not query supported rates from cheap UAC1 hardware.

### Verify Audio: 
ON THE BOARD
    arecord -l && aplay -l
    arecord -D hw:0,0 --dump-hw-params -d 1 /dev/null    # real capabilities
    amixer -c 0                                          # check capture not muted

    arecord -D plughw:CARD=Device,DEV=0 -f S16_LE -r 16000 -c 1 -V mono -d 10 /tmp/t.wav
    aplay   -D plughw:CARD=Audio,DEV=0 /tmp/t.wav

### Wake word (openWakeWord)

Picovoice moved to enterprise-only accounts and no longer issues AccessKeys to individuals so the project's old key could not be renewed, and activation also requires a network call to *.picovoice.net.

Rhino (intent inference) is being replaced separately by STT plus an LLM

# Version Constraints: 
 ON THE BOARD
source ~/porcupine_env/bin/activate
pip install openwakeword
On Python 3.13 aarch64 this resolves to openwakeword 0.4.0, because newer releases require tflite-runtime, which publishes no wheel for that combination. 0.4.0 differs from the current docs

Behaviour differences from Porcupine
Frame size is 1280 samples (80 ms), not Porcupine's 512. The main loop iterates ~12.5x/sec instead of ~31x/sec.
openWakeWord scores every frame independently, so one spoken phrase can cross the threshold several frames running. COOLDOWN_SEC in Voice/wakeword.py suppresses repeats to match Porcupine's once-per-utterance behaviour. Do not remove it without understanding this.
THRESHOLD defaults to 0.5. Tune it per mic and room.

Testing: 
ON THE BOARD
    source ~/porcupine_env/bin/activate
    cd /mnt/nfs/ensc351/work/MyJarvisPal

load the model only - no microphone involved
    python3 -c "from Voice import wakeword; print(wakeword.engine.sample_rate, wakeword.engine.frame_length)"
expect: 16000 1280

live confidence meter
    python3 tools/wakeword_test.py


## Building and running

ON THE BOARD

    cd /mnt/nfs/ensc351/work/MyJarvisPal

 display-only smoke test (no IPC, no Python)

    gcc -o music_player_display_only app/src/music_player_display_only.c \
        hal/src/st7789_hal.c hal/src/st7789_driver.c \
        -Ihal/include -lgpiod
    sudo ./music_player_display_only


the real display controller:

gcc -o music_player_integrated app/src/music_player_integrated.c \
    hal/src/st7789_hal.c hal/src/st7789_driver.c \
    -Ihal/include -lgpiod -lpthread
sudo ./music_player_integrated


## IPC protocol
The Python process sends state to the C display controller over a named pipe at /tmp/jarvis_display. Newline-terminated ASCII, colon-delimited, one-way.
IDLE
LISTENING
PROCESSING
PAUSE
RESUME
STOP
PLAY:<song>:<artist>:<duration_seconds>

Test by hand with the controller running:
ON THE BOARD, second session
    ls -l /tmp/jarvis_display                   # want prw-rw-rw-
    echo "LISTENING" > /tmp/jarvis_display
    echo "PLAY:Test Song:Music:180" > /tmp/jarvis_display
    echo "IDLE" > /tmp/jarvis_display

Delete the pipe before retesting permission changes - mkfifo returns EEXIST on an existing path and the chmod never runs:
    sudo rm -f /tmp/jarvis_display