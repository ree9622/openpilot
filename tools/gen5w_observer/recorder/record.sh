#!/system/bin/sh
umask 077
for root in /storage/usb0 /storage/usb1; do
  [ -f "$root/K5Record/enable.txt" ] && [ ! -L "$root/K5Record" ] || continue
  /system/bin/dalvikvm -cp /data/nemesis/apps/c2nav.record/NavProbe.jar RecordProbe "$root/K5Record" 1800 </dev/null >/dev/null 2>&1 &
  exit 0
done
exit 1
