#!/system/bin/sh
# Explicit opt-in, no writes to the head unit. Use a dedicated USB.
for root in /storage/usb0 /storage/usb1; do
  [ -f "$root/OBSERVE-30MIN.txt" ] || continue
  [ -f "$root/nav-pair.txt" ] && [ -f "$root/NavProbe.jar" ] || continue
  [ ! -L "$root/NavProbe.jar" ] && [ ! -L "$root/nav-pair.txt" ] || exit 1
  [ ! -e "$root/OBSERVE-started.txt" ] || exit 1
  mv "$root/OBSERVE-30MIN.txt" "$root/OBSERVE-started.txt" || exit 1
  CLASSPATH="$root/NavProbe.jar" /system/bin/app_process /system/bin NavProbe "$root/nav-pair.txt" </dev/null >/dev/null 2>&1 &
  exit 0
done
exit 0
